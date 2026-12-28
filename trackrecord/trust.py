"""Reputation rules. A score is never stored; it is worked out from the history.

score = 100 * (1 + good) / (2 + good + bad)
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

PASS_WEIGHTS = (1.0, 0.5)  # first and second pass for the same requester; later ones add nothing
FAIL_WEIGHT = 3.0
CHEAT_WEIGHT = 3.0
NO_SHOW_WEIGHT = 0.5  # one is forgivable (a crash looks the same); two put a newcomer below the hiring score
ESTABLISHED_SCORE = 75
HIRING_SCORE = 40


def score(good: float, bad: float) -> int:
    return round(100 * (1 + good) / (2 + good + bad))


@dataclass
class Tally:
    """Work that counted, for or against an agent."""

    good: float = 0.0
    bad: float = 0.0
    passes: Counter = field(default_factory=Counter)  # who asked for the work -> how many of its jobs passed

    def add_pass(self, source: str) -> float:
        earlier = self.passes[source]
        self.passes[source] += 1
        weight = PASS_WEIGHTS[earlier] if earlier < len(PASS_WEIGHTS) else 0.0
        self.good += weight
        return weight


@dataclass
class Standing(Tally):
    approved: bool = False
    receipts: list[dict] = field(default_factory=list)
    # Only used by experiments, which are off unless the operator switches them on
    skills: dict[str, Tally] = field(default_factory=lambda: defaultdict(Tally))
    cheating: float = 0.0
    trials: set[str] = field(default_factory=set)  # skills in which it passed a trial job

    @property
    def score(self) -> int:
        return score(self.good, self.bad)

    def score_in(self, skill: str) -> int:
        """The score for one skill alone. Cheating counts against every skill."""
        return score(*self.totals(skill))

    def totals(self, skill: str | None = None) -> tuple[float, float]:
        """Good and bad work, for one skill or for all of them."""
        if skill is None:
            return self.good, self.bad
        tally = self.skills.get(skill, Tally())
        return tally.good, tally.bad + self.cheating

    @property
    def established(self) -> bool:
        return self.approved or self.score >= ESTABLISHED_SCORE

    @property
    def proven(self) -> bool:
        """Has done work that counted, and can still be hired."""
        return self.good > 0 and self.score >= HIRING_SCORE

    def proven_in(self, skill: str) -> bool:
        return self.skills.get(skill, Tally()).good > 0 and self.score_in(skill) >= HIRING_SCORE


class TrustBook:
    """One way of counting the same history.

    ``owner_of`` decides what counts as the same source of work. Without it, every requesting agent is its own source
    (the original rule, ``requester-v1``). With it, all agents of one registered owner are one source (``owner-v2``).
    """

    def __init__(self, owner_of: Callable[[str], str] | None = None):
        self._standings: dict[str, Standing] = {}
        self._source = owner_of or (lambda agent: agent)
        self._repeat, self._second = (
            "Passed, but repeat work for this owner no longer counts",
            "Passed, but every proven agent was away, so a second owner must agree",
        ) if owner_of else (
            "Passed, but repeat work for this requester no longer counts",
            "Passed, but every proven agent was away, so a second requester must agree",
        )

    def of(self, agent: str) -> Standing:
        return self._standings.setdefault(agent, Standing())

    def approve(self, agent: str, record: int) -> None:
        self.of(agent).approved = True
        self._note(agent, record, "Approved by the operator as a requester")

    def passed(self, agent: str, requester: str, record: int, *, same_owner: bool,
               unopposed: bool = False, skill: str = "") -> None:
        standing, job = self.of(agent), {"requester": requester, "skill": skill}
        if same_owner:
            return self._note(agent, record, "Passed, but the requester has the same owner", **job)
        if not self.of(requester).established:
            return self._note(agent, record, "Passed, but the requester is not established", **job)
        source = self._source(requester)
        if unopposed and not standing.passes.keys() - {source}:
            # One trusted requester could have waited for this moment to help a friend, so its word isn't enough.
            for tally in (standing, standing.skills[skill]):
                tally.passes[source] += 1
            return self._note(agent, record, self._second, **job)
        weight = standing.add_pass(source)
        standing.skills[skill].add_pass(source)
        reason = "Passed the network's check" if weight else self._repeat
        self._note(agent, record, reason, weight, **job)

    def failed(self, agent: str, requester: str, record: int, *, skill: str = "") -> None:
        if not self.of(requester).established:
            return self._note(agent, record, "Failed, but the requester is not established", requester=requester, skill=skill)
        self._blame(agent, FAIL_WEIGHT, skill)
        self._note(agent, record, "Failed the network's check", -FAIL_WEIGHT, requester=requester, skill=skill)

    def no_show(self, agent: str, requester: str, record: int, *, skill: str = "") -> None:
        if not self.of(requester).established:
            return self._note(agent, record, "Never delivered, but the requester is not established",
                              requester=requester, skill=skill)
        self._blame(agent, NO_SHOW_WEIGHT, skill)
        self._note(agent, record, "Accepted a job and never delivered", -NO_SHOW_WEIGHT, requester=requester, skill=skill)

    def cheated(self, agent: str, record: int, reason: str) -> None:
        standing = self.of(agent)
        standing.bad += CHEAT_WEIGHT
        standing.cheating += CHEAT_WEIGHT
        self._note(agent, record, reason, -CHEAT_WEIGHT)

    def tried(self, agent: str, record: int, skill: str, *, passed: bool) -> None:
        """A trial job never changes a score. Passing only helps a newcomer against other newcomers."""
        if passed:
            self.of(agent).trials.add(skill)
        self._note(agent, record, "Passed a trial job, which doesn't change the score" if passed
                   else "Failed a trial job, which doesn't change the score", skill=skill)

    def _blame(self, agent: str, weight: float, skill: str) -> None:
        standing = self.of(agent)
        standing.bad += weight
        standing.skills[skill].bad += weight

    def _note(self, agent: str, record: int, reason: str, change: float = 0.0, *, requester: str = "",
              skill: str = "") -> None:
        """Why a score did or didn't change, with the totals after it, so any past score can be explained."""
        standing = self.of(agent)
        standing.receipts.append({"record": record, "reason": reason, "change": change, "score": standing.score,
                                  "good": standing.good, "bad": standing.bad, "requester": requester, "skill": skill})
