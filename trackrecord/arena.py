"""Starts a gateway and the three honest agents, for the demo, the dashboard and the attacks."""

from __future__ import annotations

import json
import secrets
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Self

import uvicorn

from trackrecord.agents import Author, Clerk, Examiner, Planner
from trackrecord.brains import MODEL, make_brain
from trackrecord.client import Client, DirectClient
from trackrecord.identity import Identity
from trackrecord.network import Network, Refused
from trackrecord.server import create_app
from trackrecord.witness import check, folder

# Made-up people and agents. The first one with a skill wins a tie.
CAST = {
    "planner": (Planner, {
        "name": "Planner", "owner": "Asha", "skills": ["plan-worksheets"], "permissions": ["hire"],
        "about": "Turns a teacher's request into jobs and finds the right agents for them",
    }),
    "author": (Author, {
        "name": "Author", "owner": "Ben", "skills": ["write-maths-questions"], "permissions": ["write"],
        "about": "Writes maths word problems for school students",
    }),
    "examiner": (Examiner, {
        "name": "Examiner", "owner": "Chitra", "skills": ["solve-maths-questions"], "permissions": ["examine"],
        "about": "Can solve maths word problems without seeing the answers",
    }),
}
EXTRA_CAST = {  # only joins when the tables experiment is on
    "clerk": (Clerk, {
        "name": "Clerk", "owner": "Dev", "skills": ["clean-tables"], "permissions": ["write"],
        "about": "Cleans up tables: removes repeats, filters, sorts and averages",
    }),
}


class Stage:
    """A network and its three honest agents. Subclasses decide how messages travel and when the agents work."""

    def __init__(self, root: Path):
        self.open(root)

    def open(self, root: Path) -> None:
        self.root, self.network = root, Network(root)
        check(self.network.ledger, self.network.identity.public_key, folder(root))

    @property
    def cast(self) -> dict:
        return CAST | (EXTRA_CAST if "tables" in self.network.state.experiments else {})

    def client(self, identity: Identity) -> Client:
        raise NotImplementedError

    def witness(self) -> None:
        """Return once every honest agent has signed for the history as it is now."""
        raise NotImplementedError

    def wait(self, condition, timeout: float) -> None:
        raise NotImplementedError

    def enrol(self) -> None:
        """Register the honest agents that have not joined yet."""
        for role, (_type, profile) in self.cast.items():
            client = DirectClient(self.network, self.key(role))
            if client.identity.id not in self.network.state.agents:
                client.register(self.key(f"owner-{role}"), **profile)
                if role == "planner":
                    self.network.command("approve", {"agent": client.identity.id})

    def _key_path(self, name: str) -> Path:
        return self.root / "keys" / f"{name}.key"

    def notes(self, role: str) -> Path:
        """Where an agent keeps its own note of the history. Never inside the network's database."""
        return folder(self.root) / f"{role}.json"

    def key(self, name: str) -> Identity:
        return Identity.load_or_create(self._key_path(name))

    def agent_id(self, role: str) -> str:
        return self.key(role).id

    def score(self, agent: str) -> int:
        with self.network.lock:
            return self.network.state.trust.of(agent).score

    def run_goal(self, text: str, timeout: float = 600, **details) -> str:
        """Give the network a goal and wait until it is finished or needs a person."""
        task = self.network.command("goal", {"text": text, **details})["task"]
        self.wait(lambda: self.network.state.tasks[task].status != "open", timeout)
        return task


class Arena(Stage):
    """Runs on this computer: a gateway over HTTP, and each agent in its own process."""

    def __init__(self, root: Path, brain: str, port: int = 0, attack=None, pace: float = 0, *,
                 experiments: Iterable[str] = (), models: dict[str, str] | None = None, demo: bool = False):
        self.brain, self.pace, self.experiments, self.demo = brain, pace, tuple(experiments), demo
        self.models, self._attack = models or {}, attack
        self.busy = ""  # what the operator started that hasn't finished
        self._turn = threading.Lock()
        super().__init__(root)
        self.token = secrets.token_urlsafe(24)
        self._socket = socket.socket()
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._socket.bind(("127.0.0.1", port))
        self.url = f"http://127.0.0.1:{self._socket.getsockname()[1]}"
        self.dashboard = f"{self.url}/#{self.token}"
        self._app = self._make_app()
        self._server = uvicorn.Server(uvicorn.Config(self._serve, interface="asgi3", log_level="warning"))
        self._thread = threading.Thread(target=self._server.run, args=([self._socket],), daemon=True)
        self._agents: list[subprocess.Popen] = []
        self.on_wait = lambda: None  # lets the command line print progress

    def __enter__(self) -> Self:
        self._thread.start()
        while not self._server.started:
            if not self._thread.is_alive():
                raise RuntimeError("the gateway did not start")
            time.sleep(0.02)
        self.enrol()
        self._start_agents()
        return self

    def __exit__(self, *_error) -> None:
        self._stop_agents()
        self._server.should_exit = True
        self._thread.join(10)

    def open(self, root: Path) -> None:
        super().open(root)
        for name in self.experiments:
            if name not in self.network.state.experiments:
                self.network.command("experiment", {"name": name})

    async def _serve(self, scope, receive, send) -> None:
        """The address stays the same when a fresh network replaces this one."""
        await self._app(scope, receive, send)

    def _make_app(self):
        attack = (lambda name: self._one_at_a_time(f"attack:{name}", lambda: self._attack(name, self))) if self._attack else None
        return create_app(self.network, self.token, attack, self._model_label(), fresh=self.fresh,
                          busy=lambda: self.busy, demo=self.demo)

    def _model_label(self) -> str:
        label = make_brain(self.brain).label
        return label + "".join(f", with {model} for {role.title()}" for role, model in self.models.items())

    def _one_at_a_time(self, what: str, action):
        """Two attacks at once, or a fresh network in the middle of one, would spoil both results."""
        if not self._turn.acquire(blocking=False):
            raise Refused("busy", "something else is still running. Wait for it to finish, then try again")
        try:
            self.busy = what
            return action()
        finally:
            self.busy = ""
            self._turn.release()

    def fresh(self) -> dict:
        """Start an empty network in a new folder. The old one stays where it is, and nothing carries over."""
        def swap() -> dict:
            old = self.root, self.network
            root = old[0].parent / f"fresh-{datetime.now().astimezone():%Y%m%d-%H%M%S-%f}"
            try:
                self.open(root)
                self.enrol()
            except Exception:
                self.root, self.network = old
                raise
            self._stop_agents()
            self._app = self._make_app()
            self._start_agents()
            print(f"Fresh network in {root}. The previous one is kept in {old[0]}", flush=True)
            return {"network": self.network.id, "kept": old[0].name}

        return self._one_at_a_time("fresh", swap)

    def _start_agents(self) -> None:
        self._agents = [
            subprocess.Popen([sys.executable, "-m", "trackrecord.cli", "agent", role, "--url", self.url,
                              "--key", str(self._key_path(role)), "--notes", str(self.notes(role)),
                              "--brain", self.brain, "--model", self.models.get(role, MODEL),
                              *(["--shared-computer"] if set(self.models.values()) - {MODEL} else []),
                              "--pace", str(self.pace)])
            for role in self.cast
        ]

    def _stop_agents(self) -> None:
        for process in self._agents:
            process.terminate()
        for process in self._agents:
            process.wait(10)
        self._agents = []

    def client(self, identity: Identity) -> Client:
        return Client(self.url, identity)

    def witness(self) -> None:
        target = self.network.ledger.count

        def signed(role: str) -> bool:
            path = self.notes(role)
            return path.exists() and json.loads(path.read_text())["signed"]["note"]["records"] >= target

        self.wait(lambda: all(signed(role) for role in self.cast), 30)

    def wait(self, condition, timeout: float) -> None:
        deadline = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > deadline:
                raise TimeoutError("the agents did not finish in time")
            if any(process.poll() is not None for process in self._agents):
                raise RuntimeError("an agent process stopped unexpectedly")
            self.on_wait()
            time.sleep(0.05)
