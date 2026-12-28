"""Agents as witnesses to the history.

A hash chain can't show that its own end was cut off, and whoever holds the
network's key can rebuild all of it. So each time an agent asks for work, the
network signs a note of how long the history is and its latest hash. The agent
signs the note too and keeps it, away from the database. If the history ever
disagrees with a note, it was changed. Neither side can make up a note alone.

The idea comes from Certificate Transparency (RFC 6962) and from
https://github.com/SeansGravy/agent-audit-chain, which measured that signed
hash chains miss this and that witnesses catch it.
"""

from __future__ import annotations

import json
from pathlib import Path

from trackrecord.identity import Identity, id_for, signature_ok
from trackrecord.ledger import START, BrokenLedger, Ledger


def folder(root: Path) -> Path:
    return root / "witness"


def statement(ledger: Ledger, network: Identity, seen: object) -> dict:
    """What the network tells an agent: the history now, and its hash back when the agent last looked."""
    note = {"network": network.id, "records": ledger.count, "hash": ledger.head}
    return {"note": note, "sig": network.sign(note), "earlier": ledger.hash_at(seen)}


class Notebook:
    """One agent's own copy of the latest note. It refuses any history that doesn't continue from it."""

    def __init__(self, path: Path, identity: Identity):
        self._path, self._identity = path, identity
        self._last = json.loads(path.read_text())["signed"]["note"] if path.exists() else {"records": 0, "hash": START}

    @property
    def seen(self) -> int:
        return self._last["records"]

    def update(self, history: dict) -> None:
        note = history["note"]
        if history["earlier"] != self._last["hash"] or note["records"] < self.seen:
            raise BrokenLedger(f"the history no longer matches what this agent saw at record {self.seen}")
        if note["hash"] == self._last["hash"]:
            return
        signed = {"note": note, "sig": history["sig"]}
        page = {"signed": signed, "by": self._identity.public_key, "witness": self._identity.sign(signed)}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        draft = self._path.with_suffix(".new")
        draft.write_text(json.dumps(page))
        draft.replace(self._path)  # never leaves a half-written note
        self._last = note


def check(ledger: Ledger, network_key: str, notes: Path) -> list[str]:
    """Read the saved history and compare it with every agent's note.

    Returns the agents that agree, or raises if one doesn't. The notes are read
    first, because agents may be signing newer ones while this runs.
    """
    pages = {path.stem: path.read_text() for path in sorted(notes.glob("*.json"))}
    hashes = [START, *(record.hash for record in ledger.verified_records())]
    agree = []
    for name, text in pages.items():
        try:
            page = json.loads(text)
            signed, note, witness = page["signed"], page["signed"]["note"], id_for(page["by"])
            genuine = (signature_ok(page["by"], page["witness"], signed) and signature_ok(network_key, signed["sig"], note)
                       and note["network"] == id_for(network_key))
            records, noted = note["records"], note["hash"]
        except (KeyError, TypeError, ValueError):
            genuine = False
        if not genuine:
            raise BrokenLedger(f"the note kept by {name} was changed")
        if records >= len(hashes):
            raise BrokenLedger(f"{name} signed for {records} records, but only {len(hashes) - 1} are left")
        if hashes[records] != noted:
            raise BrokenLedger(f"record {records} is not the one that {name} signed for")
        agree.append(witness)
    return agree
