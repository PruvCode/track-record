"""The current picture of the network, built only by replaying the ledger.

Nothing here is saved. Restarting the network replays the records and must
arrive at exactly the same state.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from trackrecord.domains import JOB_SKILLS, WRITE
from trackrecord.ledger import Record
from trackrecord.trust import TrustBook

ACTIVE = ("offered", "accepted", "delivered")


@dataclass
class Agent:
    id: str
    public_key: str
    name: str
    owner: str
    owner_key: str
    about: str
    skills: list[str]
    permissions: list[str]
    joined: int
    ratings: list[dict] = field(default_factory=list)


@dataclass
class Contract:
    id: int
    task: str
    requester: str
    worker: str
    skill: str
    terms: dict
    offered_at: str
    unopposed: bool = False
    trial: bool = False
    status: str = "offered"
    output: list | None = None
    delivery: int | None = None
    reasons: list[str] = field(default_factory=list)
    decided: int | None = None  # the record that ended it, and when
    decided_at: str = ""
    by_person: bool = False
    turn: bool = False  # it went to a qualified newcomer because it was a newcomer's turn


@dataclass
class Task:
    id: str
    goal: str
    record: int
    owner: str | None = None
    spec: dict | None = None
    table: str | None = None  # set when the job is to clean up a table instead of writing a worksheet
    status: str = "open"
    held_because: str = ""
    searches: dict[str, str] = field(default_factory=dict)  # skill -> the latest words searched for
    contracts: list[Contract] = field(default_factory=list)

    @property
    def product(self) -> str:
        """The skill whose accepted work finishes this task."""
        return JOB_SKILLS[self.table] if self.table else WRITE

    def latest(self, skill: str, *statuses: str) -> Contract | None:
        matches = [c for c in self.contracts if c.skill == skill and c.status in statuses]
        return matches[-1] if matches else None


class State:
    def __init__(self):
        self.agents: dict[str, Agent] = {}
        self.tasks: dict[str, Task] = {}
        self.contracts: dict[int, Contract] = {}
        self.books = {"requester-v1": TrustBook(), "owner-v2": TrustBook(self.owner_of)}
        self.at = ""  # when the latest record was made, so nothing here needs to ask what time it is
        self.stops: dict[str, Record] = {}  # what is stopped -> the stop record
        self.removed: set[str] = set()
        self.experiments: set[str] = set()  # off unless the operator switched them on
        self.settings: dict[str, int] = {}  # numbers the operator chose along with an experiment
        self.rulings: set[int] = set()
        self.retired: dict[int, int] = {}  # lesson record -> the record that retired it
        self.resumed_at = ""  # deadlines restart after a resume, so a stop never makes an agent late

    @property
    def trust(self) -> TrustBook:
        """The way of counting that is in force."""
        return self.books["owner-v2" if "owner-evidence" in self.experiments else "requester-v1"]

    def owner_of(self, agent: str) -> str:
        return self.agents[agent].owner_key if agent in self.agents else agent

    def _count(self, event: str, *args, **details) -> None:
        """Every way of counting sees every event, so both can be compared at any moment."""
        for book in self.books.values():
            getattr(book, event)(*args, **details)

    @staticmethod
    def _decide(contract: Contract, record: Record) -> None:
        contract.status, contract.reasons = record.data["result"], record.data["reasons"]
        contract.decided, contract.decided_at = record.seq, record.body["at"]

    def apply(self, record: Record) -> None:
        self.at = record.body["at"]
        handler = getattr(self, f"_{record.kind}", None)
        if handler:
            handler(record, record.data)

    def same_owner(self, first: str, second: str) -> bool:
        return self.agents[first].owner_key == self.agents[second].owner_key

    def stopped_by(self, agent: str, task: str | None = None) -> str | None:
        """The reason an agent may not act right now, if there is one."""
        if agent in self.removed:
            return "this agent was removed by the operator"
        for target, label in (("network", "the whole network"), (agent, "this agent"), (task, "this task")):
            if target in self.stops:
                return f"the operator stopped {label}"
        return None

    # One small method per record kind.

    def _profile(self, record: Record, data: dict) -> None:
        agent = record.body["agent"]
        self.agents[agent] = Agent(
            id=agent, public_key=record.envelope["by"], name=data["name"], owner=data["owner"], owner_key=data["owner_key"], about=data["about"],
            skills=data["skills"], permissions=data["permissions"], joined=record.seq,
        )

    def _approve(self, record: Record, data: dict) -> None:
        self._count("approve", data["agent"], record.seq)

    def _goal(self, record: Record, data: dict) -> None:
        self.tasks[record.task] = Task(record.task, data["text"], record.seq, table=data.get("table"))

    def _assigned(self, record: Record, data: dict) -> None:
        self.tasks[record.task].owner = data["agent"]

    def _plan(self, record: Record, data: dict) -> None:
        self.tasks[record.task].spec = data["spec"]

    def _need(self, record: Record, data: dict) -> None:
        self.tasks[record.task].searches[data["skill"]] = data["query"]

    def _contract(self, record: Record, data: dict) -> None:
        contract = Contract(id=record.seq, task=record.task, requester=data["requester"], worker=data["worker"],
                            skill=data["skill"], terms=data["terms"], offered_at=record.body["at"],
                            unopposed=data.get("unopposed", False), trial=data.get("trial", False),
                            turn=data.get("turn", False))
        self.contracts[contract.id] = contract
        self.tasks[record.task].contracts.append(contract)

    def _accept(self, record: Record, data: dict) -> None:
        self.contracts[data["contract"]].status = "accepted"

    def _delivery(self, record: Record, data: dict) -> None:
        contract = self.contracts[data["contract"]]
        contract.status, contract.output, contract.delivery = "delivered", data["output"], record.seq

    def _closed(self, record: Record, data: dict) -> None:
        """Ended without a verdict: declined, expired, cancelled or disputed. Only a no-show affects trust."""
        contract = self.contracts[data["contract"]]
        if data["result"] == "expired" and contract.status == "accepted":
            self._count("no_show", contract.worker, contract.requester, record.seq, skill=contract.skill)
        self._decide(contract, record)
        if contract.trial:
            self.tasks[contract.task].status = "ended"

    def _verdict(self, record: Record, data: dict) -> None:
        contract = self.contracts[data["contract"]]
        self._decide(contract, record)
        contract.by_person = bool(self.rulings.intersection(record.because))
        if contract.trial:
            self._count("tried", contract.worker, record.seq, contract.skill, passed=data["result"] == "passed")
            self.tasks[contract.task].status = "ended"
        elif data["result"] == "passed":
            same_owner = self.same_owner(contract.worker, contract.requester)
            self._count("passed", contract.worker, contract.requester, record.seq, same_owner=same_owner,
                              unopposed=contract.unopposed, skill=contract.skill)
        else:
            self._count("failed", contract.worker, contract.requester, record.seq, skill=contract.skill)

    def _held(self, record: Record, data: dict) -> None:
        task = self.tasks[record.task]
        task.status, task.held_because = "held", data["reason"]

    def _ruling(self, record: Record, data: dict) -> None:
        self.tasks[record.task].status = "open"
        self.rulings.add(record.seq)

    def _publish(self, record: Record, data: dict) -> None:
        self.tasks[record.task].status = "done"

    def _rating(self, record: Record, data: dict) -> None:
        """Shown on the profile. Deliberately has no effect on trust."""
        self.agents[data["about"]].ratings.append(
            {"from": record.body["agent"], "stars": data["stars"], "comment": data["comment"], "record": record.seq})

    def _incident(self, record: Record, data: dict) -> None:
        if data["culprit"]:
            self._count("cheated", data["culprit"], record.seq, data["reason"])

    def _stop(self, record: Record, data: dict) -> None:
        self.stops[data["target"]] = record

    def _resume(self, record: Record, data: dict) -> None:
        self.stops.pop(data["target"], None)
        self.resumed_at = record.body["at"]
        task = self.tasks.get(data["target"])
        if task and task.status == "held":
            task.status = "open"

    def _experiment(self, record: Record, data: dict) -> None:
        self.experiments.add(data["name"])
        self.settings |= {key: value for key, value in data.items() if key != "name"}

    def _retire(self, record: Record, data: dict) -> None:
        self.retired[data["lesson"]] = record.seq

    def _trial(self, record: Record, data: dict) -> None:
        self.tasks[record.task] = Task(record.task, f"Trial job for {self.agents[data['agent']].name}", record.seq,
                                       owner=record.body["network"])

    def _remove(self, record: Record, data: dict) -> None:
        self.removed.add(data["agent"])
