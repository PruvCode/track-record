"""How reliable the checkers are, kept apart from how good the work is.

A checker only gets credit or blame where something other than the checker settled the truth: a recalculated answer, or
a person. Two agents agreeing is never proof. An open disagreement counts for nobody.
"""

from __future__ import annotations

from trackrecord.domains import SOLVE, WRITE
from trackrecord.state import State

ENOUGH = 5  # settled assessments before a share is shown


def assess(state: State) -> dict:
    """One line for each agent that has checked work, and how much of the work was checked at all."""
    rows = {}
    for contract in state.contracts.values():
        if contract.skill != SOLVE or contract.status not in ("passed", "failed", "disputed"):
            continue
        row = rows.setdefault(contract.worker, dict.fromkeys(
            ("confirmed_by_calculation", "confirmed_by_person", "overturned_by_person", "unusable", "unresolved",
             "later_solver_disagreed"), 0))
        source = state.contracts[contract.terms["source"]]
        if contract.status == "disputed":
            # Another solver agreeing with the writer is a second opinion, not proof, so this is only noted
            row["later_solver_disagreed" if source.status == "passed" else "unresolved"] += 1
        elif contract.by_person:
            row["confirmed_by_person" if contract.status == "passed" else "overturned_by_person"] += 1
        else:
            row["confirmed_by_calculation" if contract.status == "passed" else "unusable"] += 1
    for agent, row in rows.items():
        right = row["confirmed_by_calculation"] + row["confirmed_by_person"]
        settled = right + row["overturned_by_person"] + row["unusable"]
        row |= {"agent": agent, "name": state.agents[agent].name, "settled": settled, "right": right, "enough": settled >= ENOUGH,
                "accuracy": round(100 * right / settled) if settled >= ENOUGH else None}
    written = [c for c in state.contracts.values() if c.skill == WRITE and not c.trial and c.delivery]
    reached = [c for c in written if not (c.status == "failed" and not c.by_person)]  # wrong sums never reach a solver
    solved = {c.terms["source"] for c in state.contracts.values() if c.skill == SOLVE and c.delivery}
    return {
        "reviewers": list(rows.values()),
        "coverage": {"deliveries": len(written), "recalculated": len(written), "sent_to_solver": len(reached),
                     "solved_blind": sum(c.id in solved for c in reached)},
        "kinds": {
            "Objective": "The network recalculated the answer in code. This is the authority for arithmetic",
            "Independent": "A second agent solved the question without seeing the answer. Useful, but not proof",
            "Person": "The operator decided whose work was wrong",
            "Opinion": "Stars and comments. They never count"},
        "limit": "A solver that agrees is confirmed at once, but one that disagrees waits for a person. So the share can look "
                 "better than it is until people settle the open ones.",
    }
