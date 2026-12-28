"""Drives the gateway directly, without HTTP, processes or a model."""

from trackrecord.attacks import scripted_questions
from trackrecord.identity import Identity
from trackrecord.network import PLAN, SOLVE, WRITE, Network

SPEC = {"grade": 7, "topic": "percentages", "count": 3}


class World:
    def __init__(self, root):
        self.root = root
        self.network = Network(root)
        self.planner = self.join("Planner", [PLAN], ["hire"])
        self.author = self.join("Author", [WRITE], ["write"])
        self.examiner = self.join("Examiner", [SOLVE], ["examine"])
        self.network.command("approve", {"agent": self.planner.id})

    def join(self, name, skills, permissions, about=None, owner=None):
        agent, owner = Identity(), owner or Identity()
        profile = {"name": name, "owner": "Someone", "skills": skills, "permissions": permissions, "about": about or f"{name} maths",
                   "owner_key": owner.public_key}
        signature = owner.sign({**profile, "agent": agent.id})
        self.send(agent, "profile", **profile, owner_signature=signature)
        return agent

    def send(self, agent, kind, **data):
        return self.network.submit(agent.message(kind, data, self.network.id))

    def poll(self, agent):
        return self.network.poll(agent.message("poll", {}, self.network.id))

    def task(self):
        task = self.network.command("goal", {"text": "A worksheet"})["task"]
        self.send(self.planner, "plan", task=task, spec=SPEC)
        return task

    def hire(self, task, skill, worker, accept=True):
        name = self.network.state.agents[worker.id].name
        self.send(self.planner, "need", task=task, skill=skill, query=name)
        contract = self.send(self.planner, "offer", task=task, skill=skill, worker=worker.id)["contract"]
        if accept:
            job = next(j for j in self.poll(worker)["jobs"] if j["contract"] == contract)
            self.send(worker, "accept", contract=contract, terms_digest=job["terms_digest"])
        return contract

    def write(self, task, worker=None, wrong=False):
        worker = worker or self.author
        contract = self.hire(task, WRITE, worker)
        checks = self.network.state.contracts[contract].terms["checks"]
        output = scripted_questions(SPEC["count"], checks, wrong=wrong)
        return self.send(worker, "delivery", contract=contract, output=output, made_by="script")

    def solve(self, task, answers=(2.0, 8.0, 18.0)):
        contract = self.hire(task, SOLVE, self.examiner)
        return self.send(self.examiner, "delivery", contract=contract, output=list(answers), made_by="script")

    def score(self, agent):
        return self.network.state.trust.of(agent.id).score
