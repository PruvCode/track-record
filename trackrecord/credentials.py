"""An agent's record as one signed file that can be read without this dashboard.

Exporting only reads. Checking only reads too: a file from elsewhere never gives an agent points or permissions here.
A valid signature proves which network made the file. It doesn't prove that the network is honest.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from trackrecord import evidence
from trackrecord.discovery import policy_of
from trackrecord.identity import Identity, id_for, now_iso, signature_ok
from trackrecord.ledger import Ledger
from trackrecord.state import State

SCHEMA = "trackrecord/credential/1"
VALID_DAYS = 30
FIELDS = {"schema", "issuer", "subject", "period", "policy", "claims", "evidence", "issued_at", "expires_at"}


def _claims(state: State, agent: str) -> dict:
    keep = ("reputation", "verified", "passed", "failed", "volume", "owners", "requesters", "disputes", "strength", "range", "cheating")

    def short(found: dict) -> dict:
        return {key: found[key] for key in keep}

    return {**short(evidence.assess(state, agent)),
            "skills": [{"skill": row["skill"], **short(row)} for row in evidence.skills(state, agent)],
            "method": "The range is a rule of thumb from weighted evidence, not a calibrated probability."}


def _evidence(records: list, state: State, agent: str) -> list[dict]:
    """Which records changed the score. Only their numbers and hashes, never what the work said."""
    hashes = {record.seq: record.hash for record in records}
    return [{"record": r["record"], "hash": hashes[r["record"]], "change": r["change"]}
            for r in state.trust.of(agent).receipts if r["change"]]


def export(ledger: Ledger, network: Identity, agent: str, *, now: str | None = None) -> dict:
    records, state = list(ledger.verified_records()), State()
    for record in records:
        state.apply(record)
    if agent not in state.agents:
        raise ValueError("there is no agent with that ID on this network")
    member, issued = state.agents[agent], now or now_iso()
    body = {
        "schema": SCHEMA, "issuer": {"id": network.id, "public_key": network.public_key},
        "subject": {"id": agent, "public_key": member.public_key, "name": member.name},
        "period": {"from": records[member.joined - 1].body["at"], "to": records[-1].body["at"], "records": len(records),
                   "head": ledger.head},
        "policy": {"counting": "owner-v2" if "owner-evidence" in state.experiments else "requester-v1",
                   "ranking": policy_of(state).name},
        "claims": _claims(state, agent), "evidence": _evidence(records, state, agent), "issued_at": issued,
        "expires_at": (datetime.fromisoformat(issued) + timedelta(days=VALID_DAYS)).isoformat(timespec="milliseconds"),
    }
    return {"credential": body, "signature": network.sign(body)}


def verify(document: object, *, known: set[str] = frozenset(), ledger: Ledger | None = None, now: datetime | None = None) -> dict:
    """Each question is answered on its own. ``known`` holds the network IDs you already recognise."""
    checks: list[dict] = []

    def note(name: str, result: str, why: str) -> bool:
        checks.append({"check": name, "result": result, "why": why})
        return result == "yes"

    def done() -> dict:
        return {"checks": checks, "valid": all(c["result"] == "yes" for c in checks[:2]) and len(checks) > 1,
                "grants": "Nothing. A file never adds points, permissions or trust to this network."}

    try:
        body, signature = document["credential"], document["signature"]
        issuer, period = body["issuer"], body["period"]
        shaped = (set(document) == {"credential", "signature"} and set(body) == FIELDS and body["schema"] == SCHEMA
                  and id_for(issuer["public_key"]) == issuer["id"] and id_for(body["subject"]["public_key"]) == body["subject"]["id"]
                  and type(period["records"]) is int and isinstance(body["claims"], dict)
                  and all(type(e["record"]) is int and isinstance(e["hash"], str) for e in body["evidence"]))
        issued, expires = (datetime.fromisoformat(body[key]) for key in ("issued_at", "expires_at"))
        shaped = shaped and issued < expires
    except (KeyError, TypeError, ValueError, AttributeError):
        shaped = False
    if not note("Is it a complete credential?", "yes" if shaped else "no",
                "Every field is there and the IDs match their keys" if shaped else "Something is missing or doesn't fit together"):
        return done()
    signed = signature_ok(issuer["public_key"], signature, body)
    note("Did the issuer sign exactly this?", "yes" if signed else "no",
         "The signature fits" if signed else "It was changed, or signed by someone else")
    if not signed:
        return done()
    recognised = issuer["id"] in known
    note("Do you recognise the issuer?", "yes" if recognised else "no",
         "You named this network" if recognised else "Anyone can start a network, so a signature alone says nothing about honesty")
    now = now or datetime.now(UTC)
    current = issued <= now <= expires
    note("Is it up to date?", "yes" if current else "no", f"Made on {issued:%d %B %Y}, and valid until {expires:%d %B %Y}")
    if ledger is None:
        note("Is the evidence here to look at?", "unknown", "Give the network's own folder to compare it with the history")
        return done()
    records = list(ledger.verified_records())[:period["records"]]
    hashes = {record.seq: record.hash for record in records}
    there = len(records) == period["records"] and hashes.get(period["records"]) == period["head"] and all(
        hashes.get(e["record"]) == e["hash"] for e in body["evidence"])
    note("Is the evidence here to look at?", "yes" if there else "no",
         f"All {len(body['evidence'])} records it names are in this history" if there else "This history doesn't hold the records it names")
    if there:
        state = State()
        for record in records:
            state.apply(record)
        agent = body["subject"]["id"]
        same = agent in state.agents and _claims(state, agent) == body["claims"] and _evidence(records, state, agent) == body["evidence"]
        note("Do the claims follow from the evidence?", "yes" if same else "no",
             "Working everything out again gives the same numbers" if same else "Working it out again gives other numbers")
        newer = ledger.count - period["records"]
        note("Has nothing happened since?", "no" if newer else "yes", f"{newer} records were added later" if newer else "It covers the whole history")
    return done()
