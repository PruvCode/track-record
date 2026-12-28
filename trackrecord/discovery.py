"""Finds the right agent for a job. The ranking is a plain calculation, saved with its reasons.

It works in four steps: who may take the job, what evidence there is, the order, and the reasons (``explain.py``).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass

from trackrecord.domains import DOMAINS, SKILL_PERMISSIONS, SOLVE, WRITE
from trackrecord.estimate import careful_score
from trackrecord.state import State, Task
from trackrecord.trust import HIRING_SCORE, Standing

TRUST_SHARE = 0.9  # high enough that one proven job (67) always outranks a newcomer (50) with a perfect profile
MATCH_SHARE = 0.1
TRIAL_POINTS = 5  # an experiment: 45 + 10 + 5 = 60, still below the 60.3 of an agent with one proven job
CAREFUL_SHARE = 0.25  # chosen on the development worlds in evals/simulate.py, then left alone
TURN_EVERY = 10  # also chosen there: one job in this many goes to a newcomer who passed a trial


@dataclass(frozen=True)
class Policy:
    """Which rules rank the agents. The original rules are the default."""

    name: str
    about: str
    owners: bool = False  # count evidence per registered owner instead of per agent
    skills: bool = False  # use the score for this skill only
    careful: bool = False  # use the low end of the range instead of the score
    profile_only: bool = False

    def book(self, state: State):
        return state.books["owner-v2" if self.owners else "requester-v1"]

    def score(self, standing: Standing, skill: str) -> int:
        return standing.score_in(skill) if self.skills else standing.score

    def basis(self, standing: Standing, skill: str) -> float:
        """The number that is ranked."""
        if self.profile_only:
            return 0
        if not self.careful:
            return self.score(standing, skill)
        good, bad = standing.totals(skill if self.skills else None)
        return round(careful_score(good, bad, CAREFUL_SHARE), 1)

    def points(self, basis: float, match: float) -> float:
        return 100 * match if self.profile_only else TRUST_SHARE * basis + MATCH_SHARE * 100 * match


POLICIES = {policy.name: policy for policy in (
    Policy("profile", "What agents say about themselves", profile_only=True),
    Policy("original", "90% score, 10% profile"),
    Policy("skill", "The score for this skill only", skills=True),
    Policy("owner", "Evidence counted per registered owner", owners=True),
    Policy("careful", "The low end of what the evidence supports", careful=True),
    Policy("combined", "Owner, skill and careful together", owners=True, skills=True, careful=True),
)}


def policy_of(state: State) -> Policy:
    """The rules in force, from the experiments a person switched on with a signed record."""
    switches = {"owners": "owner-evidence" in state.experiments, "skills": "skill-scores" in state.experiments,
                "careful": "careful-ranking" in state.experiments}
    for policy in POLICIES.values():
        if not policy.profile_only and all(getattr(policy, name) == on for name, on in switches.items()):
            return policy
    return Policy("+".join(name for name, on in switches.items() if on), "A mix of experiments", **switches)


def text_match(query: str, profile: str) -> float:
    """Share of the words asked for that appear in the profile."""
    wanted, offered = (set(re.findall(r"[a-z0-9]+", text.lower())) for text in (query, profile))
    return len(wanted & offered) / len(wanted) if wanted else 0.0


def unsuitable(state: State, task: Task, skill: str) -> dict[str, str]:
    """Agents that may not take this job, whatever their score."""
    avoid = {task.owner: "can't hire itself"}
    for contract in task.contracts:
        if contract.skill == skill and contract.status in ("failed", "declined", "expired", "cancelled"):
            avoid[contract.worker] = f"its earlier contract for this task was {contract.status}"
    if skill == SOLVE and (written := task.latest(WRITE, "delivered", "passed")):
        for agent in state.agents:
            if state.same_owner(agent, written.worker):
                avoid[agent] = "wrote these questions, or has the same owner as the writer"
    return avoid


def unopposed(state: State, skill: str, ranked: list[dict]) -> bool:
    """Whether a newcomer leads only because every agent with a record in this skill is unavailable, or it is its turn."""
    policy = policy_of(state)

    def is_proven(agent: str) -> bool:
        standing = policy.book(state).of(agent)
        return standing.proven_in(skill) if policy.skills else standing.proven

    proven = {agent.id for agent in state.agents.values() if skill in agent.skills
              and is_proven(agent.id) and agent.id not in state.removed}
    return bool(proven) and (ranked[0].get("turn", False) or not proven & {entry["agent"] for entry in ranked})


def rank(state: State, skill: str, query: str, *, avoid: dict[str, str], policy: Policy | None = None) -> dict:
    """Rank every agent with the skill. ``avoid`` maps an agent ID to why it can't take this job."""
    ranked, skipped = [], []
    policy = policy or policy_of(state)
    for agent in state.agents.values():
        if skill not in agent.skills:
            continue
        # Who may take the job
        standing = policy.book(state).of(agent.id)
        score = policy.score(standing, skill)
        entry = {"agent": agent.id, "name": agent.name, "score": score}
        reason = state.stopped_by(agent.id) or avoid.get(agent.id)
        if not reason and SKILL_PERMISSIONS[skill] not in agent.permissions:
            reason = f"not allowed to {SKILL_PERMISSIONS[skill]}"
        if not reason and score < HIRING_SCORE and not policy.profile_only:
            losses = [r["record"] for r in standing.receipts
                      if r["change"] < 0 and (not policy.skills or r["skill"] in ("", skill))]
            reason = f"score {score} is below {HIRING_SCORE}; see record {losses[-1]}"
            entry["because"] = losses[-1]
        if reason:
            skipped.append({**entry, "reason": reason})
            continue
        # What evidence there is
        match, basis = text_match(query, f"{agent.about} {' '.join(agent.skills)}"), policy.basis(standing, skill)
        total = policy.points(basis, match)
        if policy.careful:
            entry["basis"] = basis
        if skill in standing.trials and not standing.good and not policy.profile_only:
            entry["trial"] = TRIAL_POINTS
            total += TRIAL_POINTS
        ranked.append({**entry, "match": round(100 * match), "total": round(total, 1)})
    order = {agent: place for place, agent in enumerate(state.agents)}
    ranked.sort(key=lambda entry: (-entry["total"], order[entry["agent"]]))
    if "newcomer-turns" in state.experiments and not policy.profile_only and (lucky := _newcomer(state, skill, ranked)):
        ranked.remove(lucky)
        ranked.insert(0, {**lucky, "turn": True})
    return {"ranked": ranked, "skipped": skipped}


def _newcomer(state: State, skill: str, ranked: list[dict]) -> dict | None:
    """Whose turn it is, on every tenth job. Owners take turns too, so extra profiles bring no extra chances."""
    jobs = [c for c in state.contracts.values() if c.skill == skill and not c.trial]
    since = next((n for n, c in enumerate(reversed(jobs)) if c.turn), len(jobs))
    if since + 1 < state.settings.get("every", TURN_EVERY) or not DOMAINS[skill].problems:
        return None
    turns = Counter(state.owner_of(c.worker) for c in jobs if c.turn)
    waiting = [entry for entry in ranked if entry.get("trial")]
    return min(waiting, key=lambda entry: (turns[state.owner_of(entry["agent"])], -entry["total"]), default=None)


def next_trial(state: State) -> tuple[str, str] | None:
    """The newcomer whose trial is next, and the skill. Owners with the fewest trials go first, then whoever joined first."""
    given = trials_by_owner(state)
    waiting = [(given[agent.owner_key], agent.joined, agent.id, skill) for agent in state.agents.values()
               for skill in agent.skills if not trial_problem(state, agent.id, skill)]
    return min(waiting)[2:] if waiting else None


def trials_by_owner(state: State) -> Counter:
    return Counter(state.owner_of(c.worker) for c in state.contracts.values() if c.trial)


def trial_problem(state: State, agent: str, skill: str) -> tuple[str, str] | None:
    """Why this agent can't have a trial for this skill now, as a code and a sentence."""
    member, standing, domain = state.agents[agent], state.trust.of(agent), DOMAINS[skill]
    if blocked := state.stopped_by(agent):
        return "stopped", blocked
    if skill not in member.skills or domain.permission not in member.permissions or not domain.trial:
        return "not-eligible", "trial jobs are only for agents whose work the network can check by itself"
    if standing.good or standing.bad:
        return "not-eligible", "trial jobs are only for agents with no record"
    if any(c.trial and c.worker == agent for c in state.contracts.values()):
        return "not-allowed", "that agent already had its trial"
    if trials_by_owner(state)[member.owner_key] >= state.settings.get("per_owner", 2):
        return "not-allowed", "this owner's agents already had their share of trial jobs"
    return None


def compare(records, seq: int) -> dict:
    """The same search under every policy, using only what was known just before it was made."""
    state, found = State(), None
    for record in records:
        if record.seq == seq:
            found = record
            break
        state.apply(record)
    if found is None or found.kind != "discovery":
        raise ValueError("that record is not a search for an agent")
    task, skill = state.tasks[found.task], found.data["skill"]
    query, avoid, rows = task.searches[skill], unsuitable(state, task, skill), []
    for policy in POLICIES.values():
        ranking = rank(state, skill, query, avoid=avoid, policy=policy)
        rows.append({**asdict(policy), **ranking, "in_force": policy.name == policy_of(state).name})
    return {"record": seq, "skill": skill, "known_until": seq - 1, "policies": rows, "needed": _needed(state, skill, query, avoid)}


def _needed(state: State, skill: str, query: str, avoid: dict[str, str]) -> list[dict]:
    """What would have changed the choice: the lowest trust at which each other agent would have come first.

    ``None`` means that no score is enough. Someone who may not take the job for another reason is left out.
    """
    policy, found = policy_of(state), rank(state, skill, query, avoid=avoid)
    if not found["ranked"]:
        return []
    winner, needed = found["ranked"][0], []
    for entry in [*found["ranked"][1:], *(entry for entry in found["skipped"] if "because" in entry)]:
        agent = state.agents[entry["agent"]]
        match, now = text_match(query, f"{agent.about} {' '.join(agent.skills)}"), entry.get("basis", entry["score"])
        enough = (score for score in range(max(HIRING_SCORE, round(now)), 101) if round(policy.points(score, match), 1) > winner["total"])
        needed.append({"name": entry["name"], "now": now, "trust": None if winner.get("turn") else next(enough, None)})
    return needed


__all__ = ["MATCH_SHARE", "POLICIES", "SKILL_PERMISSIONS", "TRIAL_POINTS", "TRUST_SHARE", "Policy", "compare", "next_trial",
           "policy_of", "rank", "text_match", "trial_problem", "unopposed", "unsuitable"]
