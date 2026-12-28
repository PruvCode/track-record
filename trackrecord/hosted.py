"""The shared website, for hosts that keep nothing between requests (Vercel).

Every visitor gets a network of their own, so one visitor can't stop or fill
another's. The whole network, its TRACE database and its keys travel with each
request, encrypted so that the browser holding them can't read or edit them.
The server stores nothing.
"""

from __future__ import annotations

import asyncio
import io
import os
import secrets
import tempfile
import time
import zipfile
from pathlib import Path

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from trackrecord import attacks
from trackrecord.agents import MODEL_ATTEMPTS
from trackrecord.arena import CAST, Stage
from trackrecord.brains import RecordedBrain
from trackrecord.client import DirectClient
from trackrecord.identity import Identity
from trackrecord.network import Refused
from trackrecord.server import add_pages, create_app
from trackrecord.witness import folder

MAX_RECORDS = 1200  # about 2 MB sealed; the host accepts 4.5 MB
MAX_SECONDS = 40


class Room(Stage):
    """One visitor's network. The agents take turns here instead of running as separate processes."""

    def __init__(self, root: Path):
        super().__init__(root)
        self.enrol()
        self._agents = [kind(DirectClient(self.network, self.key(role), self.notes(role)), RecordedBrain())
                        for role, (kind, _profile) in CAST.items()]

    def client(self, identity: Identity) -> DirectClient:
        return DirectClient(self.network, identity)

    def witness(self) -> None:
        for agent in self._agents:
            agent.client.poll()

    def tick(self) -> None:
        """Let the agents work until something new happens, so that people can follow each step."""
        before = self.network.ledger.count
        for agent in self._agents * MODEL_ATTEMPTS:
            if self.network.ledger.count != before or not self.working():
                return
            try:
                agent.step()
            except Refused:
                continue  # normal, for example after a stop

    def working(self) -> bool:
        state = self.network.state
        return "network" not in state.stops and any(
            task.status == "open" and task.id not in state.stops for task in state.tasks.values())

    def wait(self, condition, timeout: float) -> None:
        deadline = time.monotonic() + min(timeout, MAX_SECONDS)
        while not condition():
            if time.monotonic() > deadline:
                raise TimeoutError("the agents did not finish in time")
            self.tick()
            time.sleep(0.01)


def _cipher() -> Fernet:
    return Fernet(os.environ["ROOM_KEY"])


def seal(root: Path) -> str:
    """Keys, notes, attack results and the TRACE database, packed and encrypted."""
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_LZMA) as archive:
        for path in (*sorted((root / "keys").glob("*.key")), *sorted(folder(root).glob("*.json")),
                     *sorted((root / "attacks").glob("*.json")),
                     root / ".agent-memory" / "memory.db"):
            archive.write(path, path.relative_to(root))
    return _cipher().encrypt(packed.getvalue()).decode()


def unseal(room: str, root: Path) -> None:
    with zipfile.ZipFile(io.BytesIO(_cipher().decrypt(room.encode()))) as archive:
        archive.extractall(root)


class Visit(BaseModel):
    """One dashboard request, together with the network it is for."""

    path: str
    body: dict | None = None
    room: str | None = None


async def forward(room: Room, visit: Visit) -> httpx.Response:
    """Hand the request to the same API that the local dashboard uses."""
    token = secrets.token_urlsafe(24)
    api = create_app(room.network, token, lambda name: attacks.run(name, room), RecordedBrain.label)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(api), base_url="http://room") as client:
        return await client.request("GET" if visit.body is None else "POST", visit.path, json=visit.body,
                                    headers={"X-Operator-Token": token})


app = FastAPI(title="Track Record", docs_url=None, redoc_url=None, openapi_url=None)
add_pages(app, hosted=True)


@app.post("/api/room")
def visit_room(visit: Visit) -> dict:
    if not visit.path.startswith("/api/"):
        raise HTTPException(404, "not found")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        if visit.room:
            try:
                unseal(visit.room, root)
            except InvalidToken as error:
                raise HTTPException(410, "this network can't be opened any more") from error
        room = Room(root)
        adds_work = visit.path.startswith("/api/attacks/") or (visit.body or {}).get("kind") == "goal"
        if adds_work and room.network.ledger.count > MAX_RECORDS:
            raise HTTPException(403, "The diary is full. Press Start over for a new network.")
        before = room.network.ledger.count if visit.room else 0
        if visit.path == "/api/state":
            room.tick()
        reply = asyncio.run(forward(room, visit))
        changed = room.network.ledger.count != before
        if changed:
            room.witness()
        return {"status": reply.status_code, "type": reply.headers.get("content-type", ""), "body": reply.text,
                "room": seal(root) if changed else None}
