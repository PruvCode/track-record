"""How agents, owners and attackers talk to the gateway."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from trackrecord.identity import Identity
from trackrecord.ledger import redact
from trackrecord.network import Network, Refused
from trackrecord.witness import Notebook


class Client:
    def __init__(self, url: str, identity: Identity, notes: Path | None = None):
        self.identity, self._notebook = identity, Notebook(notes, identity) if notes else None
        self._http = httpx.Client(base_url=url, timeout=30)
        self.network = self._http.get("/api/network").raise_for_status().json()["network"]

    def send(self, kind: str, data: dict, *, claim: str | None = None) -> dict:
        return self.send_raw(self.identity.message(kind, redact(data), self.network, claim))

    def send_raw(self, envelope: dict, path: str = "/api/messages") -> dict:
        response = self._http.post(path, json=envelope)
        reply = response.json()
        if response.status_code != 200:
            raise Refused(reply["code"], reply["reason"])
        return reply

    def poll(self) -> dict:
        """Ask for work. An agent with a notebook also checks that the history it saw before is still there."""
        seen = self._notebook.seen if self._notebook else 0
        reply = self.send_raw(self.identity.message("poll", {"seen": seen}, self.network), "/api/poll")
        if self._notebook:
            self._notebook.update(reply["history"])
        return reply

    def register(self, owner: Identity, /, **profile) -> dict:
        """Join the network. The owner signs the profile too, which proves the agent is theirs."""
        profile = redact({**profile, "owner_key": owner.public_key})
        signature = owner.sign({**profile, "agent": self.identity.id})
        return self.send("profile", {**profile, "owner_signature": signature})


class DirectClient(Client):
    """For agents in the same process as the network. Messages are signed and checked exactly as over HTTP."""

    def __init__(self, network: Network, identity: Identity, notes: Path | None = None):
        self.identity, self.network, self._gateway = identity, network.id, network
        self._notebook = Notebook(notes, identity) if notes else None

    def send_raw(self, envelope: dict, path: str = "/api/messages") -> dict:
        receive = self._gateway.poll if path == "/api/poll" else self._gateway.submit
        # Through JSON and back, so that neither side can change the other's objects
        return json.loads(json.dumps(receive(json.loads(json.dumps(envelope)))))
