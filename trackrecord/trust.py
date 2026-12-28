"""Reputation rules. A score is never stored; it is worked out from the history.

score = 100 * (1 + good) / (2 + good + bad)
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

PASS_WEIGHTS = (1.0, 0.5)  # first and second pass for the same requester; later ones add nothing
FAIL_WEIGHT = 3.0
CHEAT_WEIGHT = 3.0
NO_SHOW_WEIGHT = 0.5  # one is forgivable (a crash looks the same); two put a newcomer below the hiring score
ESTABLISHED_SCORE = 75
HIRING_SCORE = 40


@dataclass
class Standing:
    approved: bool = False
    good: float = 0.0
    bad: float = 0.0
    receipts: list[dict] = field(default_factory=list)
    passes: Counter = field(default_factory=Counter)

    @property
    def score(self) -> int:
        return round(100 * (1 + self.good) / (2 + self.good + self.bad))

    @property
    def established(self) -> bool:
        return self.approved or self.score >= ESTABLISHED_SCORE

    @property
    def proven(self) -> bool:
        """Has done work that counted, and can still be hired."""
        return self.good > 0 and self.score >= HIRING_SCORE


class TrustBook:
    def __init__(self):
        self._standings: dict[str, Standing] = {}

    def of(self, agent: str) -> Standing:
        return self._standings.setdefault(agent, Standing())

    def approve(self, agent: str, record: int) -> None:
        self.of(agent).approved = True
        self._note(agent, record, "Approved by the operator as a requester")

    def passed(self, agent: str, requester: str, record: int, *, same_owner: bool,
               unopposed: bool = False) -> None:
        standing = self.of(agent)
        if same_owner:
            return self._note(agent, record, "Passed, but the requester has the same owner")
        if not self.of(requester).established:
            return self._note(agent, record, "Passed, but the requester is not established")
        others = standing.passes.keys() - {requester}
        earlier = standing.passes[requester]
        standing.passes[requester] += 1
        if unopposed and not others:
            # One trusted requester could have waited for this moment to help a friend, so its word isn't enough.
            return self._note(agent, record, "Passed, but every proven agent was away, so a second requester must agree")
        weight = PASS_WEIGHTS[earlier] if earlier < len(PASS_WEIGHTS) else 0.0
        standing.good += weight
        reason = "Passed the network's check" if weight else "Passed, but repeat work for this requester no longer counts"
        self._note(agent, record, reason, weight)

    def failed(self, agent: str, requester: str, record: int) -> None:
        if not self.of(requester).established:
            return self._note(agent, record, "Failed, but the requester is not established")
        self.of(agent).bad += FAIL_WEIGHT
        self._note(agent, record, "Failed the network's check", -FAIL_WEIGHT)

    def no_show(self, agent: str, requester: str, record: int) -> None:
        if not self.of(requester).established:
            return self._note(agent, record, "Never delivered, but the requester is not established")
        self.of(agent).bad += NO_SHOW_WEIGHT
        self._note(agent, record, "Accepted a job and never delivered", -NO_SHOW_WEIGHT)

    def cheated(self, agent: str, record: int, reason: str) -> None:
        self.of(agent).bad += CHEAT_WEIGHT
        self._note(agent, record, reason, -CHEAT_WEIGHT)

    def _note(self, agent: str, record: int, reason: str, change: float = 0.0) -> None:
        standing = self.of(agent)
        standing.receipts.append(
            {"record": record, "reason": reason, "change": change, "score": standing.score}
        )
