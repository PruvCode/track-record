"""Explains scores, hiring choices, lessons and messages, using only the signed history.

Nothing here decides anything. The rules live in ``trust.py``, ``discovery.py``
and ``network.py``, and the dashboard shows what this file says instead of
working it out again.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from trackrecord.discovery import MATCH_SHARE, TRUST_SHARE
from trackrecord.ledger import Record
from trackrecord.trust import (
    CHEAT_WEIGHT,
    FAIL_WEIGHT,
    HIRING_SCORE,
    NO_SHOW_WEIGHT,
    PASS_WEIGHTS,
    Standing,
    score,
)

FIRST, SECOND = PASS_WEIGHTS
# The rule behind each reason that trust.py can give. Any other reason is proven cheating.
RULES = {
    "Approved by the operator as a requester": "Approval lets an agent's jobs count for others. It never changes the agent's own score.",
    "Passed the network's check": f"The first job that passes for a requester adds {FIRST:g} to good work, and the second adds {SECOND:g}.",
    "Passed, but the requester has the same owner": "Jobs between agents with the same owner never count.",
    "Passed, but the requester is not established": "Jobs only count when the requester was approved by a person or has a score of 75 or more.",
    "Passed, but repeat work for this requester no longer counts": "Only two jobs for the same requester count, so nobody can build a score with one friend.",
    "Passed, but every proven agent was away, so a second requester must agree":
        "A newcomer hired only because every proven agent was away earns nothing until a different trusted requester has also hired it.",
    "Passed, but repeat work for this owner no longer counts": "Only two jobs for the same owner count, however many agents that owner has.",
    "Passed, but every proven agent was away, so a second owner must agree":
        "A newcomer hired only because every proven agent was away earns nothing until a different owner's trusted agent has also hired it.",
    "Failed the network's check": f"Wrong work adds {FAIL_WEIGHT:g} to bad work, which outweighs two passes.",
    "Failed, but the requester is not established": "Jobs only count when the requester is trusted, so a stranger can't ruin a score either.",
    "Accepted a job and never delivered": f"Accepting a job and not delivering adds {NO_SHOW_WEIGHT:g} to bad work.",
    "Never delivered, but the requester is not established": "Jobs only count when the requester is trusted.",
    "Passed a trial job, which doesn't change the score": "A trial never changes a score. It only puts a newcomer ahead of other newcomers.",
    "Failed a trial job, which doesn't change the score": "A trial never changes a score, and each agent gets only one.",
}
CHEATING_RULE = f"Cheating that a signature proves adds {CHEAT_WEIGHT:g} to bad work."


def working(good: float, bad: float) -> str:
    return f"100 × (1 + {good:g}) ÷ (2 + {good:g} + {bad:g}) = {score(good, bad)}"


def start() -> dict:
    """Where every agent begins."""
    return {"score": score(0, 0), "good": 0, "bad": 0, "working": working(0, 0), "hireable": True}


def receipts(standing: Standing, name: Callable[[str], str]) -> list[dict]:
    """Every event that could have changed a score, with the sum before and after it."""
    explained, before = [], start()
    for receipt in standing.receipts:
        after = {"score": receipt["score"], "good": receipt["good"], "bad": receipt["bad"],
                 "working": working(receipt["good"], receipt["bad"]), "hireable": receipt["score"] >= HIRING_SCORE}
        explained.append({**receipt, **after, "before": before, "rule": RULES.get(receipt["reason"], CHEATING_RULE),
                          "requester": name(receipt["requester"]) if receipt["requester"] else ""})
        before = after
    return explained


def hiring(record: Record) -> dict:
    """How the agents compared in one search. The points come from the saved ranking itself."""
    ranked, skipped = record.data["ranked"], record.data["skipped"]
    candidates = []
    for place, entry in enumerate(ranked):
        trust, trial = round(TRUST_SHARE * entry.get("basis", entry["score"]), 1), entry.get("trial", 0)
        profile = round(entry["total"] - trust - trial, 1)
        candidates.append({**entry, "eligible": True, "trust": trust, "profile": profile, "trial": trial, "place": place + 1})
    for later in candidates[1:]:
        gap = round(candidates[0]["total"] - later["total"], 1)
        later["why"] = (f"{gap:g} points behind {candidates[0]['name']}" if gap
                        else f"Level with {candidates[0]['name']}, who joined first")
    if candidates:
        candidates[0]["why"] = _why_best(candidates)
    turned_away = [{**entry, "eligible": False, "why": entry["reason"], "evidence": entry.get("because")} for entry in skipped]
    return {"skill": record.data["skill"], "candidates": candidates + turned_away,
            "shares": {"trust": round(100 * TRUST_SHARE), "profile": round(100 * MATCH_SHARE)}, "lowest": HIRING_SCORE}


def _why_best(candidates: list[dict]) -> str:
    if len(candidates) == 1:
        return "The only agent that could take the job"
    best, second = candidates[:2]
    if best.get("turn"):
        return "It was a newcomer's turn, and this one passed a trial"
    trust, profile = best["trust"] - second["trust"], best["profile"] - second["profile"]
    if best["total"] == second["total"]:
        return f"Level with {second['name']}, but joined first"
    if trust > 0:
        return "Has the best record" + (", even though another profile matched better" if profile < 0 else "")
    return "Nobody had a better record, so the closer profile won"


def learned(records: Iterable[Record], until: int | None = None) -> list[dict]:
    """Each lesson the network saved, the mistake it came from, and every later contract that used it.

    With ``until``, only what was known at that moment is returned.
    """
    history = [r for r in records if until is None or r.seq <= until]
    by_seq = {r.seq: r for r in history}
    names = {r.body["agent"]: r.data["name"] for r in history if r.kind == "profile"}
    contracts = [r for r in history if r.kind == "contract"]
    deliveries = {r.data["contract"]: r for r in history if r.kind == "delivery"}
    verdicts = {r.data["contract"]: r for r in history if r.kind == "verdict"}

    def job(contract: Record, question: int = 1) -> dict:
        delivery, verdict = deliveries.get(contract.seq), verdicts.get(contract.seq)
        return {"contract": contract.seq, "worker": names.get(contract.data["worker"], "an unknown agent"),
                "checks": contract.data["terms"]["checks"], "delivery": delivery and delivery.seq,
                "sample": delivery and _sample(delivery, question), "verdict": verdict and verdict.seq,
                "result": verdict and verdict.data["result"]}

    found = []
    for record in history:
        if record.kind != "lesson":
            continue
        verdict = by_seq[record.because[0]]
        mistake = by_seq[verdict.data["contract"]]
        wrong = next(re.match(r"Question (\d+) says", reason) for reason in verdict.data["reasons"] if " says " in reason)
        before = job(mistake, int(wrong[1]))
        uses = [job(c) for c in contracts if any(one["record"] == record.seq for one in c.data["terms"]["lessons"])]
        found.append({
            "lesson": record.seq, "text": record.data["text"], "check": record.data["check"], "skill": record.data["skill"],
            "topic": f"lesson:{record.data['skill']}", "event": record.event_id, "reason": wrong.string,
            "mistake": before, "uses": [{**use, "added": [c for c in use["checks"] if c not in before["checks"]]} for use in uses],
        })
    return found


def _sample(delivery: Record, number: int) -> dict | None:
    """One question from a delivery."""
    question = next(iter(delivery.data["output"][number - 1:]), None)
    keep = ("text", "expression", "answer", "working")
    return {key: question[key] for key in keep if key in question} if isinstance(question, dict) else None


def message(record: Record, agents: Iterable[str]) -> dict:
    """Who a record went from and to. ``operator``, ``network`` and ``trace`` stand for the parts that aren't agents."""
    data, sender = record.data, record.body["agent"]
    source, target = "network", "network"
    match record.kind:
        case "goal":
            source = sender if sender in agents else "operator"
        case "profile" | "plan" | "need" | "accept" | "decline" | "delivery" | "give_up":
            source = sender
        case "assigned":
            target = data["agent"]
        case "discovery":
            source = "trace"  # the ranking is worked out from the saved history
        case "offer":
            source, target = sender, data["worker"]
        case "contract":
            source, target = "trace" if data["terms"]["lessons"] else "network", data["worker"]
        case "verdict":
            target = data["worker"]
        case "lesson":
            target = "trace"
        case "publish":
            source, target = sender, "operator"
        case "held":
            target = "operator"
        case "rating":
            source, target = sender, data["about"]
        case "incident":
            source = data["culprit"] or "stranger"
        case "approve" | "remove" | "trial":
            source, target = "operator", data["agent"]
        case "stop" | "resume":
            source, target = "operator", data["target"] if data["target"] in agents else "network"
        case "retire":
            source, target = "operator", "trace"
        case "ruling" | "experiment":
            source = "operator"
    return {"from": source, "to": target, "blocked": record.kind == "incident"}

