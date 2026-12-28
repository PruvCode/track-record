"""Finds the right agent for a job. The ranking is a plain calculation, saved with its reasons."""

from __future__ import annotations

import re

from trackrecord.state import State
from trackrecord.trust import HIRING_SCORE

TRUST_SHARE = 0.9  # high enough that one proven job (67) always outranks a newcomer (50) with a perfect profile
MATCH_SHARE = 0.1

# What a worker must be allowed to do before it can be hired for a skill.
SKILL_PERMISSIONS = {
    "plan-worksheets": "hire",
    "write-maths-questions": "write",
    "solve-maths-questions": "examine",
}


def text_match(query: str, profile: str) -> float:
    """Share of the words asked for that appear in the profile."""
    wanted, offered = (set(re.findall(r"[a-z0-9]+", text.lower())) for text in (query, profile))
    return len(wanted & offered) / len(wanted) if wanted else 0.0


def unopposed(state: State, skill: str, ranked: list[dict]) -> bool:
    """Whether a newcomer leads only because every agent with a record in this skill is unavailable."""
    proven = {agent.id for agent in state.agents.values() if skill in agent.skills
              and state.trust.of(agent.id).proven and agent.id not in state.removed}
    return bool(proven) and not proven & {entry["agent"] for entry in ranked}


def rank(state: State, skill: str, query: str, *, avoid: dict[str, str]) -> dict:
    """Rank every agent with the skill. ``avoid`` maps an agent ID to why it can't take this job."""
    ranked, skipped = [], []
    for agent in state.agents.values():
        if skill not in agent.skills:
            continue
        standing = state.trust.of(agent.id)
        entry = {"agent": agent.id, "name": agent.name, "score": standing.score}
        reason = state.stopped_by(agent.id) or avoid.get(agent.id)
        if not reason and SKILL_PERMISSIONS[skill] not in agent.permissions:
            reason = f"not allowed to {SKILL_PERMISSIONS[skill]}"
        if not reason and standing.score < HIRING_SCORE:
            losses = [r["record"] for r in standing.receipts if r["change"] < 0]
            reason = f"score {standing.score} is below {HIRING_SCORE}; see record {losses[-1]}"
            entry["because"] = losses[-1]
        if reason:
            skipped.append({**entry, "reason": reason})
            continue
        match = text_match(query, f"{agent.about} {' '.join(agent.skills)}")
        total = TRUST_SHARE * standing.score + MATCH_SHARE * 100 * match
        ranked.append({**entry, "match": round(100 * match), "total": round(total, 1)})
    order = list(state.agents)
    ranked.sort(key=lambda entry: (-entry["total"], order.index(entry["agent"])))
    return {"ranked": ranked, "skipped": skipped}
