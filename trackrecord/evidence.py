"""How much evidence is behind a score. Kept apart from the score itself, and never changes it.

Everything is worked out from the replayed history. The moment it is judged at is always given, or is the time of the
latest record, so looking back gives the same answer on any day.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from trackrecord.domains import DOMAINS, SOLVE, WRITE
from trackrecord.estimate import beta_quantile
from trackrecord.state import Contract, State
from trackrecord.trust import CHEAT_WEIGHT, score

HIGH, MEDIUM = (5, 5.0), (2, 2.0)  # different owners, and the amount of evidence
WINDOWS = (1, 7, 30)  # days
RANGE = (0.05, 0.95)


def assess(state: State, agent: str, skill: str | None = None, *, at: str | None = None) -> dict:
    """``skill`` limits it to one skill. Proven cheating counts in every skill."""
    at = at or state.at
    standing, now = state.trust.of(agent), datetime.fromisoformat(at)
    good, bad = standing.totals(skill)
    jobs = [c for c in state.contracts.values() if c.worker == agent and not c.trial and skill in (None, c.skill)]
    judged = [c for c in jobs if c.status in ("passed", "failed")]
    passed = sum(c.status == "passed" for c in judged)
    receipts = [r for r in standing.receipts if r["requester"] and skill in (None, r["skill"])]
    counted = [r for r in receipts if r["change"]]
    helped = {r["requester"] for r in counted if r["change"] > 0}
    owners = {state.owner_of(r["requester"]) for r in counted}
    disputes = open_disputes(state, agent, skill)
    volume = good + bad
    # Jobs for one owner are not independent, so one owner's jobs never narrow the range more than one job would
    independent = min(volume, len(owners) + standing.cheating)
    share = independent / volume if volume else 0
    low, high = (round(100 * beta_quantile(q, 1 + good * share, 1 + bad * share)) for q in RANGE)
    return {
        "reputation": score(good, bad), "verified": len(judged), "passed": passed, "failed": len(judged) - passed,
        "success_rate": round(100 * passed / len(judged)) if judged else None,
        "good": good, "bad": bad, "volume": volume, "independent_volume": round(independent, 2),
        "owners": len(owners), "requesters": len({r["requester"] for r in counted}),
        "helped_by": {"owners": len({state.owner_of(r) for r in helped}), "requesters": len(helped)},
        "not_counted": sum(not r["change"] for r in receipts), "cheating": round(standing.cheating / CHEAT_WEIGHT),
        "disputes": disputes, "range": [low, high], "strength": strength(len(owners), volume, standing.cheating),
        "method": "Heuristic range from weighted evidence. It is not a calibrated probability.",
        "recent": recent(judged, now), "recovery": recovery(judged), "judged_at": at,
    }


def strength(owners: int, volume: float, cheating: float = 0) -> str:
    """A policy, not a statistic: how many different owners, and how much counted work."""
    if not volume:
        return "none"
    if cheating:
        return "high"  # a signature proves it, so more witnesses would add nothing
    for name, (least_owners, least_volume) in (("high", HIGH), ("medium", MEDIUM)):
        if owners >= least_owners and volume >= least_volume:
            return name
    return "low"


def open_disputes(state: State, agent: str, skill: str | None = None) -> int:
    """Disagreements about this agent's work that nobody has settled. They cost no points."""
    count = 0
    for contract in state.contracts.values():
        if contract.skill != SOLVE or contract.status != "disputed":
            continue
        source = state.contracts[contract.terms["source"]]
        if source.status == "delivered":
            count += (contract.worker == agent and skill in (None, SOLVE)) or (source.worker == agent and skill in (None, WRITE))
    return count


def recent(judged: list[Contract], now: datetime) -> dict:
    """Lifetime and recent work side by side. Old misconduct never disappears, and a quiet agent is not punished."""
    times = [(datetime.fromisoformat(c.decided_at), c.status == "passed") for c in judged]
    windows = {}
    for days in WINDOWS:
        inside = [ok for when, ok in times if timedelta(0) <= now - when <= timedelta(days=days)]
        windows[f"{days}d"] = {"jobs": len(inside), "passed": sum(inside), "failed": len(inside) - sum(inside)}
    last = max((when for when, _ok in times), default=None)
    good = max((when for when, ok in times if ok), default=None)
    age = now - last if last else None
    freshness = "none" if age is None else "fresh" if age <= timedelta(days=7) else "ageing" if age <= timedelta(days=30) else "old"
    return {"last_checked": last and last.isoformat(), "last_passed": good and good.isoformat(), "freshness": freshness,
            "windows": windows, "lifetime": len(times)}


def recovery(judged: list[Contract]) -> dict | None:
    """What an agent did after its latest failure."""
    failures = [n for n, c in enumerate(judged) if c.status == "failed"]
    if not failures:
        return None
    return {"failures": len(failures), "last_failure": judged[failures[-1]].decided, "passed_since": len(judged) - failures[-1] - 1}


def skills(state: State, agent: str, *, at: str | None = None) -> list[dict]:
    """Every skill the agent offers, with a score of its own. Work in one skill says nothing about another."""
    rows = []
    for skill in state.agents[agent].skills:
        found, domain = assess(state, agent, skill, at=at), DOMAINS[skill]
        rows.append({"skill": skill, "label": domain.label, "category": domain.category, "aliases": list(domain.aliases),
                     "verified_by": domain.verified_by, "enough": found["strength"] != "none", **found})
    return rows
