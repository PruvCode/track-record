"""An experiment: a third kind of work, comparing a list of bills with a list of payments.

The answer is three lists of numbers. The network compares the two lists itself, so no model and no opinion is involved.
"""

from __future__ import annotations

from dataclasses import dataclass

CHECKS = ("lists_compared_again",)
PARTS = ("missing", "unexpected", "different")  # billed but not paid, paid but not billed, and paid with another amount


@dataclass(frozen=True)
class Job:
    title: str
    ask: str
    rows: dict[str, list[dict]]


# Made-up bills
JOBS = {"fee-payments": Job(
    "Fee payments", "Compare the fees that were billed with the payments that arrived",
    {"billed": [{"id": 101, "amount": 4500}, {"id": 102, "amount": 4500}, {"id": 103, "amount": 5200}, {"id": 104, "amount": 3900}],
     "paid": [{"id": 101, "amount": 4500}, {"id": 103, "amount": 2500}, {"id": 104, "amount": 3900}, {"id": 109, "amount": 4500}]})}


def right_answer(rows: dict[str, list[dict]]) -> dict[str, list[int]]:
    billed, paid = ({row["id"]: row["amount"] for row in rows[side]} for side in ("billed", "paid"))
    return {"missing": sorted(billed.keys() - paid.keys()), "unexpected": sorted(paid.keys() - billed.keys()),
            "different": sorted(n for n in billed.keys() & paid.keys() if billed[n] != paid[n])}


def problems(output: object, name: str) -> list[dict]:
    """Return every reason the answer can't be accepted. An empty list means it passes."""
    if not (isinstance(output, list) and len(output) == 1 and isinstance(output[0], dict) and set(output[0]) == set(PARTS)
            and all(isinstance(ids, list) and all(type(n) is int for n in ids) for ids in output[0].values())):
        return [{"code": "bad_shape", "text": f"Expected three lists of numbers: {', '.join(PARTS)}"}]
    right = right_answer(JOBS[name].rows)
    return [{"code": "wrong_list", "text": f"The {part!r} list is wrong"} for part in PARTS if sorted(output[0][part]) != right[part]]
