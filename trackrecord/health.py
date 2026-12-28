"""One look at the whole network, counted from the history."""

from __future__ import annotations

from collections import Counter

from trackrecord.discovery import next_trial, policy_of, trials_by_owner
from trackrecord.state import State


def look(state: State, records: list) -> dict:
    honest = [c for c in state.contracts.values() if c.status == "passed" and not c.trial]
    by_owner = Counter(state.owner_of(c.worker) for c in honest)
    trials = [c for c in state.contracts.values() if c.trial]
    people = [r for r in records if r.kind in ("stop", "resume", "remove", "ruling", "approve", "trial", "retire", "experiment")]
    waiting = next_trial(state) if "trials" in state.experiments else None
    return {
        "agents": len(state.agents), "active": sum(not state.stopped_by(agent) for agent in state.agents),
        "owners": len({agent.owner_key for agent in state.agents.values()}),
        "passed": len(honest), "failed": sum(c.status == "failed" and not c.trial for c in state.contracts.values()),
        "disputes": sum(c.status == "disputed" and state.contracts[c.terms["source"]].status == "delivered"
                        for c in state.contracts.values()),
        "waiting": sum(task.status == "held" for task in state.tasks.values()),
        "largest_owner_share": round(100 * max(by_owner.values()) / len(honest)) if honest else None,
        "working_owners": len(by_owner),
        "trials": {"given": len(trials), "passed": sum(c.status == "passed" for c in trials), "owners": len(trials_by_owner(state)),
                   "next": state.agents[waiting[0]].name if waiting else None},
        "people": [{"record": r.seq, "text": r.text, "at": r.body["at"]} for r in people[-5:]],
        "policy": policy_of(state).name, "experiments": sorted(state.experiments),
        "limit": "An owner is a key. One person can hold several keys, so different owners are not proof of different people. The attack demonstrations use some of the person's commands too.",
    }
