"""How agents, owners and attackers talk to the gateway."""

from __future__ import annotations

import httpx

from trackrecord.identity import Identity
from trackrecord.ledger import redact
from trackrecord.network import Refused


class Client:
    def __init__(self, url: str, identity: Identity):
        self.identity = identity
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
        return self.send_raw(self.identity.message("poll", {}, self.network), "/api/poll")

    def register(self, owner: Identity, /, **profile) -> dict:
        """Join the network. The owner signs the profile too, which proves the agent is theirs."""
        profile = redact({**profile, "owner_key": owner.public_key})
        signature = owner.sign({**profile, "agent": self.identity.id})
        return self.send("profile", {**profile, "owner_signature": signature})
