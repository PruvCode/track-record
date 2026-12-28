"""What became of each lesson in TRACE, and whether it was used where it should be. Nothing here is stored twice."""

from __future__ import annotations

from collections.abc import Iterable

from trackrecord import explain
from trackrecord.domains import DOMAINS
from trackrecord.ledger import Record


def lifecycle(records: Iterable[Record], until: int | None = None) -> dict:
    history = [r for r in records if until is None or r.seq <= until]
    found, contracts = explain.learned(history), [r for r in history if r.kind == "contract" and not r.data.get("trial")]
    retired = {r.data["lesson"]: r for r in history if r.kind == "retire"}
    verdicts = {r.data["contract"]: r.data["result"] for r in history if r.kind == "verdict"}
    lessons, carried, right, due, met, extra = [], 0, 0, 0, 0, 0
    for lesson in found:
        seq, skill = lesson["lesson"], lesson["skill"]
        end = retired[seq].seq if seq in retired else None
        should = [c for c in contracts if c.data["skill"] == skill and c.seq > seq and (end is None or c.seq < end)]
        has = [c for c in contracts if any(one["record"] == seq for one in c.data["terms"]["lessons"])]
        carried, right = carried + len(has), right + sum(c in should for c in has)
        due, met = due + len(should), met + sum(c in has for c in should)
        judged = [use for use in lesson["uses"] if use["result"]]
        stages = ["observed", "verified", "stored", *(["retrieved", "applied"] if has else []), *(["evaluated"] if judged else [])]
        if end:
            newer = next((other["lesson"] for other in found if other["check"] == lesson["check"] and other["lesson"] > end), None)
            stages.append("superseded" if newer else "retired")
        lessons.append({**lesson, "label": DOMAINS[skill].label, "failure": "wrong_answer", "stages": stages, "stage": stages[-1],
                        "in_use": not end, "retired": end, "reason_retired": retired[seq].data["reason"] if end else "",
                        "evidence": [lesson["mistake"]["delivery"], lesson["mistake"]["verdict"]],
                        "outcomes": {"passed": sum(u["result"] == "passed" for u in judged), "failed": sum(u["result"] == "failed" for u in judged)},
                        "other_agents": len({u["worker"] for u in judged if u["result"] == "passed" and u["worker"] != lesson["mistake"]["worker"]})})
    for contract in contracts:
        allowed = {*DOMAINS[contract.data["skill"]].checks, *(one["check"] for one in contract.data["terms"]["lessons"])}
        extra += len(set(contract.data["terms"]["checks"]) - allowed)

    def failures(before: bool) -> dict:
        """Of judged jobs for skills that have a lesson, how many failed before it and after it."""
        first = {}
        for lesson in found:
            first.setdefault(lesson["skill"], lesson["lesson"])
        jobs = [c for c in contracts if c.data["skill"] in first and c.seq in verdicts and (c.seq < first[c.data["skill"]]) == before]
        return {"failed": sum(verdicts[c.seq] == "failed" for c in jobs), "of": len(jobs)}

    return {"lessons": lessons, "measures": {
        "precision": {"right": right, "of": carried}, "recall": {"right": met, "of": due},
        "failures_before": failures(True), "failures_after": failures(False),
        "reused_by_other_agents": sum(one["other_agents"] for one in lessons), "checks_nobody_asked_for": extra},
        "limit": "Fewer failures after a lesson don't prove that the lesson caused it, because the agent that failed is also hired less."}
