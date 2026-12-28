"""The gateway's rules. Every message from every agent passes through ``Network.submit``."""

from __future__ import annotations

import re
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from trackrecord import checker, witness
from trackrecord.discovery import policy_of, rank, trial_problem, unopposed, unsuitable
from trackrecord.domains import (
    DOMAINS,
    JOB_EXPERIMENTS,
    JOB_SKILLS,
    JOBS,
    PLAN,
    RECONCILE,
    SKILL_PERMISSIONS,
    SOLVE,
    TABLE,
    TRIAL_SPEC,
    WRITE,
)
from trackrecord.identity import Identity, canonical, digest, id_for, signature_ok
from trackrecord.ledger import Ledger, Record, Replay, redact
from trackrecord.state import ACTIVE, Contract, State, Task

PERMISSIONS = {"hire", "write", "examine"}
OPERATOR_KINDS = {"goal", "approve", "stop", "resume", "remove", "ruling", "experiment", "trial", "retire"}
EXPERIMENTS = {"skill-scores": "a separate score for each skill", "trials": "trial jobs for new agents",
               "tables": "a second kind of work, cleaning up tables",
               "reconcile": "a third kind of work, comparing two lists",
               "owner-evidence": "evidence counted per registered owner",
               "careful-ranking": "ranking by what the evidence supports at least",
               "newcomer-turns": "one job in ten for a newcomer who passed a trial"}
SETTINGS = {"trials": {"per_owner": (1, 5)}, "newcomer-turns": {"every": (3, 50)}}  # numbers a person may choose, and their limits
AGENT_KINDS = {"goal", "plan", "need", "offer", "accept", "decline", "delivery", "publish", "give_up", "rating"}
MAX_MESSAGE_BYTES = 64_000
MAX_AGE = timedelta(minutes=2)
CONTRACT_TIME = timedelta(minutes=5)
MAX_OFFERS = 5  # per skill, per task; after that a person decides
MAX_ANONYMOUS_INCIDENTS = 100  # stops strangers filling the ledger


class Refused(Exception):
    def __init__(self, code: str, reason: str):
        super().__init__(reason)
        self.code, self.reason = code, reason


def need(condition: object, code: str, reason: str) -> None:
    if not condition:
        raise Refused(code, reason)


def text_field(data: dict, name: str, limit: int) -> str:
    value = data.get(name)
    need(isinstance(value, str) and value.strip() and len(value) <= limit, "malformed",
         f"{name} must be text of 1 to {limit} characters")
    return value


class Network:
    def __init__(self, root: Path):
        keys = root / "keys"
        self.identity = Identity.load_or_create(keys / "network.key")
        self.operator = Identity.load_or_create(keys / "operator.key")
        self.id = self.identity.id
        self.lock = threading.RLock()
        self.state = State()
        self._polls: dict[str, datetime] = {}
        self._anonymous_incidents = 0
        self.ledger = Ledger(root, self.identity)
        for record in self.ledger.since():  # opening the ledger has just verified all of them
            self.state.apply(record)

    # Receiving messages

    def submit(self, envelope: dict) -> dict:
        """Check a signed message, save it and act on it. Raises ``Refused`` if it isn't allowed."""
        with self.lock:
            sender = self._authenticate(envelope)
            body = envelope["body"]
            kind, data = body["kind"], body["data"]
            if self.ledger.contains(envelope):
                self._incident(None, body, "Repeated an earlier message")
                raise Refused("replay", "this message was already received")
            self._check_age(body)
            need(redact(body) == body, "secret", "message contains text that looks like a secret")
            if sender == self.operator.id:
                need(kind in OPERATOR_KINDS, "not-allowed", f"the operator can't send {kind!r}")
                return self._handle(f"_operator_{kind}", envelope, data, None)
            if kind == "profile":
                return self._handle("_on_profile", envelope, data, None)
            need(kind in AGENT_KINDS, "not-allowed", f"agents can't send {kind!r}")
            self._expire_overdue()
            blocked = self.state.stopped_by(sender)
            need(not blocked, "stopped", blocked)
            return self._handle(f"_on_{kind}", envelope, data, sender)

    def poll(self, envelope: dict) -> dict:
        """What an agent should know: jobs offered to it and tasks it runs. Reading is not saved."""
        with self.lock:
            agent = self._authenticate(envelope)
            body = envelope["body"]
            need(body["kind"] == "poll", "malformed", "expected a poll message")
            self._check_age(body)
            now = datetime.now(UTC)
            self._polls = {k: at for k, at in self._polls.items() if now - at < 2 * MAX_AGE}
            need(digest(body) not in self._polls, "replay", "this message was already received")
            self._polls[digest(body)] = now
            self._expire_overdue()
            history = witness.statement(self.ledger, self.identity, body["data"].get("seen", 0))
            blocked = self.state.stopped_by(agent)
            if blocked:
                return {"stopped": blocked, "jobs": [], "tasks": [], "history": history}
            jobs = [self._job(c) for c in self.state.contracts.values()
                    if c.worker == agent and c.status in ("offered", "accepted") and c.task not in self.state.stops]
            tasks = [{"id": t.id, "goal": t.goal, "spec": t.spec, "status": t.status, "table": t.table,
                      "contracts": [{"id": c.id, "skill": c.skill, "status": c.status} for c in t.contracts]}
                     for t in self.state.tasks.values()
                     if t.owner == agent and t.status == "open" and t.id not in self.state.stops]
            return {"stopped": None, "jobs": jobs, "tasks": tasks, "history": history}

    def command(self, kind: str, data: dict) -> dict:
        """Sign and submit an operator command."""
        return self.submit(self.operator.message(kind, redact(data), self.id))

    def _handle(self, method: str, envelope: dict, data: dict, sender: str | None) -> dict:
        return getattr(self, method)(envelope, data, sender)

    def _authenticate(self, envelope: object) -> str:
        """Return the proven sender, or refuse and record who tried what."""
        try:
            body, key, signature = envelope["body"], envelope["by"], envelope["sig"]
            valid = (set(envelope) == {"body", "by", "sig"} and isinstance(body["data"], dict)
                     and all(isinstance(body[name], str) for name in ("kind", "agent", "network", "at", "nonce"))
                     and len(canonical(envelope)) <= MAX_MESSAGE_BYTES)
            sender = id_for(key)
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            valid = False
        need(valid, "malformed", "not a valid signed message")
        if not signature_ok(key, signature, body):
            self._incident(None, body, "Sent a message with an invalid signature")
            raise Refused("bad-signature", "the signature does not match the message")
        need(body["network"] == self.id, "wrong-network", "this message was signed for another network")
        if body["agent"] != sender:
            culprit = sender if sender in self.state.agents else None
            self._incident(culprit, body, "Signed a message while claiming to be another agent", envelope)
            raise Refused("impersonation", "the sender's key does not belong to the agent it claims to be")
        known = sender in self.state.agents or sender == self.operator.id or body["kind"] == "profile"
        need(known, "unknown-agent", "register a profile first")
        return sender

    @staticmethod
    def _check_age(body: dict) -> None:
        try:
            age = datetime.now(UTC) - datetime.fromisoformat(body["at"])
        except (ValueError, TypeError) as error:
            raise Refused("malformed", "at must be a time with a time zone") from error
        need(abs(age) <= MAX_AGE, "stale", "this message is too old or its clock is wrong")

    # Saving records

    def _save(self, envelope: dict, text: str, **details) -> Record:
        try:
            record = self.ledger.append(envelope, text, **details)
        except Replay as error:
            raise Refused("replay", str(error)) from error
        self.state.apply(record)
        return record

    def _announce(self, kind: str, data: dict, text: str, **details) -> Record:
        """Save a record signed by the network itself."""
        return self._save(self.identity.message(kind, redact(data), self.id), text, **details)

    def _incident(self, culprit: str | None, body: dict, reason: str, envelope: dict | None = None) -> None:
        if culprit is None:
            if self._anonymous_incidents >= MAX_ANONYMOUS_INCIDENTS:
                return
            self._anonymous_incidents += 1
        claimed = body["agent"][:40]
        target = self.name(claimed)
        # The signed message is the proof, so anyone can check that the penalty is fair.
        proof = envelope if culprit and redact(envelope) == envelope else None
        who = f"{self.name(culprit)} was caught" if culprit else "An unidentified sender was blocked"
        self._announce("incident", {"culprit": culprit, "claimed": claimed, "reason": reason, "proof": proof},
                       f"{who}: {reason.lower()} (claimed to be {target})")

    def name(self, agent: str | None) -> str:
        if agent == self.operator.id:
            return "Operator"
        if agent == self.id:
            return "Network"
        known = self.state.agents.get(agent)
        return known.name if known else "an unknown agent"

    # Profiles and ratings

    def _on_profile(self, envelope: dict, data: dict, _sender: None) -> dict:
        agent = envelope["body"]["agent"]
        need("network" not in self.state.stops, "stopped", "the operator stopped the whole network")
        need(agent not in self.state.agents, "already-registered", "this agent already has a profile")
        name, owner = text_field(data, "name", 30), text_field(data, "owner", 40)
        text_field(data, "about", 400)
        need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]*", name), "malformed", "names use plain letters and numbers")
        reserved = {"operator", "network", *(a.name.lower() for a in self.state.agents.values())}
        need(name.lower() not in reserved, "name-taken", f"the name {name!r} is already taken")
        for field, allowed in (("skills", set(SKILL_PERMISSIONS)), ("permissions", PERMISSIONS)):
            values = data.get(field)
            need(isinstance(values, list) and all(isinstance(v, str) for v in values) and set(values) <= allowed,
                 "malformed", f"{field} must come from: {', '.join(sorted(allowed))}")
        claims = {key: value for key, value in data.items() if key != "owner_signature"} | {"agent": agent}
        need(signature_ok(data.get("owner_key"), data.get("owner_signature"), claims), "bad-owner",
             "the owner did not sign this profile")
        record = self._save(envelope, f"{name} joined the network, owned by {owner}", topic="profile")
        return {"record": record.seq, "agent": agent}

    def _on_rating(self, envelope: dict, data: dict, sender: str) -> dict:
        about, stars = data.get("about"), data.get("stars")
        need(isinstance(about, str) and about in self.state.agents, "malformed", "unknown agent")
        need(type(stars) is int and 1 <= stars <= 5, "malformed", "stars must be 1 to 5")
        text_field(data, "comment", 200)
        record = self._save(envelope, f"{self.name(sender)} gave {self.name(about)} a {stars}-star rating (not counted)")
        return {"record": record.seq, "counted": False}

    # Tasks and discovery

    def _on_goal(self, envelope: dict, data: dict, sender: str) -> dict:
        self._require(sender, "hire")
        need("table" not in data, "not-allowed", "only the operator can ask for a table")
        return self._open_task(envelope, data, sender)

    def _operator_goal(self, envelope: dict, data: dict, _sender: None) -> dict:
        if "table" in data:
            need(isinstance(data["table"], str) and data["table"] in JOBS, "malformed", "unknown table")
            wanted = JOB_EXPERIMENTS[JOB_SKILLS[data["table"]]]
            need(wanted in self.state.experiments, "not-allowed", f"the {wanted} experiment is off")
        found = rank(self.state, PLAN, text_field(data, "text", 300), avoid={})
        need(found["ranked"], "nobody-available", "no planning agent is available")
        return self._open_task(envelope, data, found["ranked"][0]["agent"])

    def _open_task(self, envelope: dict, data: dict, owner: str) -> dict:
        goal = text_field(data, "text", 300)
        task = self.ledger.new_task(goal[:200])
        first = self._save(envelope, f"New goal: {goal}", task=task)
        self._announce("assigned", {"agent": owner}, f"{self.name(owner)} is running this task",
                       task=task, because=[first.seq])
        return {"task": task, "record": first.seq}

    def _on_plan(self, envelope: dict, data: dict, sender: str) -> dict:
        task, spec = self._own_task(data, sender), data.get("spec")
        need(task.spec is None, "not-allowed", "this task already has a plan")
        if task.table:
            need(spec == {"table": task.table}, "malformed", "the plan must name the table that was asked for")
            record = self._save(envelope, f"{self.name(sender)} planned the job: {JOBS[task.table].ask}",
                                task=task.id, because=[task.record])
            return {"record": record.seq}
        need(isinstance(spec, dict) and set(spec) == {"grade", "topic", "count"}, "malformed",
             "a plan needs grade, topic and count")
        need(type(spec["grade"]) is int and 1 <= spec["grade"] <= 12, "malformed", "grade must be 1 to 12")
        need(type(spec["count"]) is int and 3 <= spec["count"] <= 10, "malformed", "count must be 3 to 10")
        text_field(spec, "topic", 60)
        record = self._save(envelope, f"{self.name(sender)} planned {spec['count']} questions on {spec['topic']} "
                                      f"for Class {spec['grade']}", task=task.id, because=[task.record])
        return {"record": record.seq}

    def _on_need(self, envelope: dict, data: dict, sender: str) -> dict:
        self._require(sender, "hire")
        task, skill = self._own_task(data, sender), self._skill(data)
        query = text_field(data, "query", 300)
        asked = self._save(envelope, f"{self.name(sender)} is looking for: {query}", task=task.id)
        found = rank(self.state, skill, query, avoid=unsuitable(self.state, task, skill))
        if found["ranked"]:
            best = found["ranked"][0]
            text = f"Best match is {best['name']} (score {best['score']}, profile match {best['match']}%)"
            if best.get("turn"):
                text = f"It is a newcomer's turn, and {best['name']} passed a trial"
        else:
            text = "No suitable agent was found"
        if found["skipped"]:
            text += ". Skipped " + "; ".join(f"{s['name']}: {s['reason']}" for s in found["skipped"])
        because = [asked.seq, *(s["because"] for s in found["skipped"] if "because" in s)][:9]
        policy = policy_of(self.state).name
        details = {} if policy == "original" else {"policy": policy}
        record = self._announce("discovery", {"skill": skill, **found, **details}, text, task=task.id, because=because)
        if not found["ranked"]:
            self._hold(task, "No suitable agent is available")
        return {"record": record.seq, **found}

    # Contracts

    def _on_offer(self, envelope: dict, data: dict, sender: str) -> dict:
        self._require(sender, "hire")
        task, skill, worker = self._own_task(data, sender), self._skill(data), data.get("worker")
        need(task.spec, "not-allowed", "plan the task first")
        need(skill in ((task.product,) if task.table else (WRITE, SOLVE)), "malformed", "this skill can't be contracted")
        need(not any(c.skill == skill and c.status in (*ACTIVE, "passed") for c in task.contracts),
             "not-allowed", "this job is already taken")
        source = task.latest(WRITE, "delivered") if skill == SOLVE else None
        need(skill != SOLVE or source, "not-allowed", "there are no questions to solve yet")
        need(skill in task.searches, "not-allowed", "search for an agent first")
        ranked = rank(self.state, skill, task.searches[skill], avoid=unsuitable(self.state, task, skill))["ranked"]
        need(worker in [entry["agent"] for entry in ranked], "not-eligible", "that agent can't take this job")
        # Without this rule, a dishonest requester could send easy jobs to a friend.
        need(worker == ranked[0]["agent"], "not-best", f"the job must go to the best match, {ranked[0]['name']}")
        if sum(c.skill == skill for c in task.contracts) >= MAX_OFFERS:
            self._hold(task, "Too many attempts")
            raise Refused("held", "too many attempts; waiting for the operator")
        lessons = self._lessons(skill)
        checks = [*DOMAINS[skill].checks, *(lesson["check"] for lesson in lessons)]
        terms = {"spec": task.spec, "checks": list(dict.fromkeys(checks)), "source": source.id if source else None,
                 "lessons": lessons, "minutes": CONTRACT_TIME.seconds // 60}
        if task.table:
            terms |= {"ask": JOBS[task.table].ask, "rows": JOBS[task.table].rows}
        offer = self._save(envelope, f"{self.name(sender)} offered the job to {self.name(worker)}", task=task.id)
        learned = f", with {len(lessons)} lesson from earlier work" if lessons else ""
        record = self._announce(
            "contract", {"requester": sender, "worker": worker, "skill": skill, "terms": terms,
                         "unopposed": unopposed(self.state, skill, ranked), **({"turn": True} if ranked[0].get("turn") else {})},
            f"Contract opened for {self.name(worker)}{learned}", task=task.id,
            because=[offer.seq, *(lesson["record"] for lesson in lessons)])
        return {"contract": record.seq}

    def _lessons(self, skill: str) -> list[dict]:
        """Recall what the network learned from earlier failures. Only its own records count."""
        lessons = {}
        for record in self.ledger.recall(f"lesson:{skill}"):
            if record.body["agent"] == self.id and record.kind == "lesson" and record.seq not in self.state.retired:
                lessons.setdefault(record.data["check"], {**record.data, "record": record.seq})
        return list(lessons.values())

    def _job(self, contract: Contract) -> dict:
        """What the worker sees. A solver gets the question text only, never the answers."""
        source = self.state.contracts.get(contract.terms["source"])
        return {"contract": contract.id, "skill": contract.skill, "status": contract.status, "terms": contract.terms,
                "terms_digest": digest(contract.terms),
                "questions": [q["text"] for q in source.output] if source else None}

    def _on_accept(self, envelope: dict, data: dict, sender: str) -> dict:
        contract = self._own_contract(data, sender, "offered")
        need(data.get("terms_digest") == digest(contract.terms), "wrong-terms", "these are not the terms on offer")
        record = self._save(envelope, f"{self.name(sender)} accepted the contract", task=contract.task,
                            because=[contract.id])
        return {"record": record.seq}

    def _on_decline(self, envelope: dict, data: dict, sender: str) -> dict:
        contract = self._own_contract(data, sender, "offered", "accepted")
        reason = text_field(data, "reason", 200)
        record = self._save(envelope, f"{self.name(sender)} declined: {reason}", task=contract.task)
        self._close(contract, "declined", reason, because=record.seq)
        return {"record": record.seq}

    def _on_delivery(self, envelope: dict, data: dict, sender: str) -> dict:
        contract = self._own_contract(data, sender, "accepted")
        need(isinstance(data.get("output"), list), "malformed", "output must be a list")
        text_field(data, "made_by", 60)
        self._save(envelope, f"{self.name(sender)} delivered its work and says it is done", task=contract.task,
                   because=[contract.id])
        {WRITE: self._judge_questions, SOLVE: self._judge_solutions}.get(contract.skill, self._judge_alone)(contract)
        return {"status": contract.status, "reasons": contract.reasons}

    # Judging

    def _judge_questions(self, contract: Contract) -> None:
        problems = DOMAINS[WRITE].problems(contract.output, contract.terms)
        if problems or contract.trial:
            return self._judge_alone(contract)
        self._announce("checked", {"contract": contract.id},
                       "Every answer was recalculated and is correct. Next, a second agent must agree",
                       task=contract.task, because=[contract.delivery])

    def _judge_solutions(self, contract: Contract) -> None:
        source, task = self.state.contracts[contract.terms["source"]], self.state.tasks[contract.task]
        wrong = checker.disagreements(contract.output, source.output)
        if wrong is None:
            self._verdict(contract, "failed", ["The solutions were not a list of numbers, one per question"])
        elif not wrong:
            self._verdict(source, "passed", ["Answers recalculated, and a blind solver agreed"], contract.delivery)
            self._verdict(contract, "passed", ["Solved every question correctly without seeing the answers"])
        else:
            # Either the wording or the solver could be wrong, so nobody is penalised yet.
            numbers = ", ".join(map(str, wrong))
            self._close(contract, "disputed", f"Different answers for question {numbers}", because=contract.delivery)
            if sum(c.terms["source"] == source.id and c.status == "disputed" for c in task.contracts) >= 2:
                self._hold(task, f"The solver disagreed twice, most recently on question {numbers}")

    def _judge_alone(self, contract: Contract) -> None:
        """Work the network can check without a second agent."""
        domain = DOMAINS[contract.skill]
        problems = domain.problems(contract.output, contract.terms)
        verdict = self._verdict(contract, "failed" if problems else "passed", [p["text"] for p in problems] or [domain.passed])
        if problems and not contract.trial:
            self._learn(contract, problems, verdict)

    def _learn(self, contract: Contract, problems: list[dict], verdict: Record) -> None:
        """Save what this failure teaches. Only fixed checks written in ``domains.py`` can become a lesson, never an agent's text."""
        lesson = DOMAINS[contract.skill].lesson(problems)
        if lesson and lesson["check"] not in [known["check"] for known in self._lessons(contract.skill)]:  # once is enough
            self._announce("lesson", {"skill": contract.skill, "check": lesson["check"], "text": lesson["text"],
                                      "failure": lesson["failure"]},
                           lesson["summary"], task=contract.task, topic=f"lesson:{contract.skill}", because=[verdict.seq])

    def _verdict(self, contract: Contract, result: str, reasons: list[str], evidence: int | None = None) -> Record:
        return self._announce("verdict", {"contract": contract.id, "worker": contract.worker, "result": result,
                                            "reasons": reasons[:10]},
                                f"{self.name(contract.worker)} {result}: {'; '.join(reasons[:3])}",
                                task=contract.task, because=[s for s in (contract.delivery, evidence) if s])

    def _close(self, contract: Contract, result: str, reason: str, because: int) -> None:
        self._announce("closed", {"contract": contract.id, "result": result, "reasons": [reason]},
                       f"Contract with {self.name(contract.worker)} {result}: {reason}",
                       task=contract.task, because=[because])

    def _hold(self, task: Task, reason: str) -> None:
        self._announce("held", {"reason": reason}, f"Waiting for a person: {reason}", task=task.id)

    def _expire_overdue(self) -> None:
        now = datetime.now(UTC)
        for contract in list(self.state.contracts.values()):
            if contract.status not in ("offered", "accepted") or {"network", contract.task} & self.state.stops.keys():
                continue
            started = max(contract.offered_at, self.state.resumed_at)
            if now - datetime.fromisoformat(started) > CONTRACT_TIME:
                self._close(contract, "expired", "nothing arrived in time", because=contract.id)

    def _on_publish(self, envelope: dict, data: dict, sender: str) -> dict:
        task = self._own_task(data, sender)
        finished = task.latest(task.product, "passed")
        need(finished, "not-allowed", "the work has not passed yet")
        record = self._save(envelope, f"{self.name(sender)} published the finished {'work' if task.product == RECONCILE else 'table' if task.table else 'worksheet'}",
                            task=task.id, because=[finished.delivery])
        return {"record": record.seq}

    def _on_give_up(self, envelope: dict, data: dict, sender: str) -> dict:
        task, reason = self._own_task(data, sender), text_field(data, "reason", 200)
        record = self._save(envelope, f"{self.name(sender)} asked for help: {reason}", task=task.id)
        self._hold(task, reason)
        return {"record": record.seq}

    # Operator commands

    def _operator_approve(self, envelope: dict, data: dict, _sender: None) -> dict:
        agent = self._known_agent(data)
        return {"record": self._save(envelope, f"Operator approved {self.name(agent)} as a requester").seq}

    def _operator_stop(self, envelope: dict, data: dict, _sender: None) -> dict:
        target = data.get("target")
        label = self._stop_label(target)
        need(target not in self.state.stops, "not-allowed", f"{label} is already stopped")
        record = self._save(envelope, f"Operator stopped {label}")
        if target in self.state.agents:
            self._cancel_work(target, record)
        return {"record": record.seq}

    def _operator_resume(self, envelope: dict, data: dict, _sender: None) -> dict:
        target = data.get("target")
        label = self._stop_label(target)
        stop = self.state.stops.get(target)
        held = target in self.state.tasks and self.state.tasks[target].status == "held"
        need(stop or held, "not-allowed", f"{label} is not stopped")
        record = self._save(envelope, f"Operator resumed {label}", supersedes=stop.event_id if stop else None,
                            because=[stop.seq] if stop else None)
        return {"record": record.seq}

    def _operator_remove(self, envelope: dict, data: dict, _sender: None) -> dict:
        agent = self._known_agent(data)
        need(agent not in self.state.removed, "not-allowed", "that agent is already removed")
        record = self._save(envelope, f"Operator removed {self.name(agent)} from the network")
        self._cancel_work(agent, record)
        return {"record": record.seq}

    def _operator_ruling(self, envelope: dict, data: dict, _sender: None) -> dict:
        """Settle a held disagreement by deciding whose work was wrong."""
        task_id, fault = data.get("task"), data.get("fault")
        task = self.state.tasks.get(task_id) if isinstance(task_id, str) else None
        need(task and task.status == "held", "not-allowed", "that task is not waiting for a decision")
        need(fault in ("writer", "solver"), "malformed", "fault must be writer or solver")
        written, solved = task.latest(WRITE, "delivered"), task.latest(SOLVE, "disputed")
        need(written and solved, "not-allowed", "there is no disagreement to settle")
        ruling = self._save(envelope, f"Operator decided that the {fault}'s work was wrong", task=task.id)
        for contract, role in ((written, "writer"), (solved, "solver")):
            result = "failed" if role == fault else "passed"
            self._verdict(contract, result, ["Decided by the operator"], ruling.seq)
        return {"record": ruling.seq}

    # Experiments. A signed record switches one on, so replaying the history always gives the same scores.

    def _operator_experiment(self, envelope: dict, data: dict, _sender: None) -> dict:
        name = data.get("name")
        need(isinstance(name, str) and name in EXPERIMENTS, "malformed", f"choose one of: {', '.join(EXPERIMENTS)}")
        need(name not in self.state.experiments, "not-allowed", "that experiment is already on")
        limits = SETTINGS.get(name, {})
        for key, value in data.items():
            need(key == "name" or (key in limits and type(value) is int and limits[key][0] <= value <= limits[key][1]),
                 "malformed", f"{key} is not a setting of this experiment, or is out of range")
        return {"record": self._save(envelope, f"Operator switched on an experiment: {EXPERIMENTS[name]}").seq}

    def _operator_trial(self, envelope: dict, data: dict, _sender: None) -> dict:
        """One small checked job for a newcomer. It never changes the score, and each agent gets only one."""
        need("trials" in self.state.experiments, "not-allowed", "the trials experiment is off")
        agent = self._known_agent(data)
        member = self.state.agents[agent]
        wanted = self._skill(data) if "skill" in data else next((s for s in member.skills if DOMAINS[s].trial), None)
        need(wanted, "not-eligible", "trial jobs are only for agents whose work the network can check by itself")
        problem = trial_problem(self.state, agent, wanted)
        need(not problem, *(problem or ("", "")))
        task = self.ledger.new_task(f"Trial job for {member.name}")
        first = self._save(envelope, f"Operator gave {member.name} a trial job", task=task)
        terms = {"checks": list(DOMAINS[wanted].checks), "source": None, "lessons": [],
                 "minutes": CONTRACT_TIME.seconds // 60, **DOMAINS[wanted].trial()}
        record = self._announce("contract", {"requester": self.id, "worker": agent, "skill": wanted, "terms": terms,
                                             "unopposed": False, "trial": True},
                                f"Trial contract opened for {member.name}", task=task, because=[first.seq])
        return {"contract": record.seq, "task": task}

    def _operator_retire(self, envelope: dict, data: dict, _sender: None) -> dict:
        """Take a lesson out of use. TRACE keeps it, marked as replaced, and later contracts no longer carry it."""
        text_field(data, "reason", 200)
        lesson = next((r for r in self.ledger.verified_records() if r.kind == "lesson" and r.seq == data.get("lesson")), None)
        need(lesson and lesson.seq not in self.state.retired, "malformed", "that is not a lesson in use")
        record = self._save(envelope, f"Operator retired a lesson: {data['reason']}", task=lesson.task,
                            supersedes=lesson.event_id, because=[lesson.seq])
        return {"record": record.seq}

    def _cancel_work(self, agent: str, record: Record) -> None:
        for contract in list(self.state.contracts.values()):
            if contract.worker == agent and contract.status in ("offered", "accepted"):
                self._close(contract, "cancelled", "the operator stopped the agent", because=record.seq)

    # Shared checks

    def _stop_label(self, target: object) -> str:
        if target == "network":
            return "the whole network"
        need(isinstance(target, str) and (target in self.state.agents or target in self.state.tasks), "malformed",
             "target must be network, an agent or a task")
        return self.name(target) if target in self.state.agents else "a task"

    def _known_agent(self, data: dict) -> str:
        agent = data.get("agent")
        need(isinstance(agent, str) and agent in self.state.agents, "malformed", "unknown agent")
        return agent

    def _require(self, agent: str, permission: str) -> None:
        need(permission in self.state.agents[agent].permissions, "not-allowed",
             f"{self.name(agent)} is not allowed to {permission}")

    @staticmethod
    def _skill(data: dict) -> str:
        skill = data.get("skill")
        need(isinstance(skill, str) and skill in SKILL_PERMISSIONS, "malformed", "unknown skill")
        return skill

    def _own_task(self, data: dict, sender: str) -> Task:
        task_id = data.get("task")
        task = self.state.tasks.get(task_id) if isinstance(task_id, str) else None
        need(task and task.owner == sender, "not-allowed", "this is not your task")
        need(task.id not in self.state.stops, "stopped", "the operator stopped this task")
        need(task.status == "open", "not-allowed", f"this task is {task.status}")
        return task

    def _own_contract(self, data: dict, sender: str, *statuses: str) -> Contract:
        contract_id = data.get("contract")
        contract = self.state.contracts.get(contract_id) if type(contract_id) is int else None
        need(contract and contract.worker == sender, "not-allowed", "this is not your contract")
        need(contract.task not in self.state.stops, "stopped", "the operator stopped this task")
        need(contract.status in statuses, "not-allowed", f"this contract is {contract.status}")
        return contract


__all__ = ["EXPERIMENTS", "PLAN", "SOLVE", "TABLE", "TRIAL_SPEC", "WRITE", "Network", "Refused"]
