"""The three honest agents. Each runs as its own process with its own key."""

from __future__ import annotations

import re
import time
from collections import Counter

import httpx

from trackrecord import tables
from trackrecord.brains import ModelError
from trackrecord.checker import SHOW_WORKING, calculate, question_problems
from trackrecord.client import Client
from trackrecord.network import SOLVE, TABLE, WRITE, Refused

POLL_SECONDS = 0.3
MODEL_ATTEMPTS = 3
FINISHED = ("failed", "declined", "expired", "cancelled", "disputed")


class Agent:
    """Asks the gateway for work, does it and reports back."""

    def __init__(self, client: Client, brain):
        self.client, self.brain = client, brain

    def step(self) -> None:
        raise NotImplementedError

    def run(self) -> None:
        failures = 0
        while failures < 20:
            try:
                self.step()
                failures = 0
            except Refused as error:
                # Being refused is normal: for example, the operator pressed stop while we worked.
                print(f"refused: {error.reason}", flush=True)
            except httpx.TransportError:
                failures += 1
            time.sleep(POLL_SECONDS)


class Planner(Agent):
    """Turns a goal into jobs, finds partners through discovery and publishes the result."""

    def __init__(self, client: Client, brain):
        super().__init__(client, brain)
        self._problems: Counter = Counter()

    def step(self) -> None:
        for task in self.client.poll()["tasks"]:
            try:
                self._advance(task)
            except (Refused, ModelError) as error:
                print(f"task {task['id'][:8]}: {error}", flush=True)
                self._problems[task["id"]] += 1
                if self._problems[task["id"]] % MODEL_ATTEMPTS == 0:
                    self.client.send("give_up", {"task": task["id"], "reason": str(error)[:200]})

    def _advance(self, task: dict) -> None:
        status = {c["skill"]: c["status"] for c in task["contracts"]}  # the latest contract per skill
        writing, solving = status.get(WRITE), status.get(SOLVE)
        if task["table"]:
            self._advance_table(task, status.get(TABLE))
        elif task["spec"] is None:
            self.client.send("plan", {"task": task["id"], "spec": self._plan(task["goal"])})
        elif writing == "passed":
            self.client.send("publish", {"task": task["id"]})
        elif writing is None or writing in FINISHED:
            spec = task["spec"]
            self._hire(task, WRITE, f"maths word problems on {spec['topic']} for class {spec['grade']} "
                                    "with a correct answer key")
        elif writing == "delivered" and solving not in ("offered", "accepted", "delivered"):
            self._hire(task, SOLVE, "solve maths word problems without seeing the answers")

    def _advance_table(self, task: dict, cleaning: str | None) -> None:
        if task["spec"] is None:
            self.client.send("plan", {"task": task["id"], "spec": {"table": task["table"]}})
        elif cleaning == "passed":
            self.client.send("publish", {"task": task["id"]})
        elif cleaning is None or cleaning in FINISHED:
            self._hire(task, TABLE, "clean up a table remove repeats keep sort")

    def _plan(self, goal: str) -> dict:
        """The model reads the topic. Numbers written in the goal are read by code, because models misread them."""
        spec = self.brain.plan(goal)
        count = re.search(r"\b(\d+)\s+(?:[a-z-]+\s+){0,3}(?:questions|problems|sums)\b", goal, re.IGNORECASE)
        grade = re.search(r"\b(?:class|grade)\s+(\d+)\b", goal, re.IGNORECASE)
        return {**spec, **({"count": int(count[1])} if count else {}), **({"grade": int(grade[1])} if grade else {})}

    def _hire(self, task: dict, skill: str, query: str) -> None:
        found = self.client.send("need", {"task": task["id"], "skill": skill, "query": query})
        if found["ranked"]:
            self.client.send("offer", {"task": task["id"], "skill": skill, "worker": found["ranked"][0]["agent"]})


class Worker(Agent):
    """Accepts contracts and delivers. Subclasses do the actual work."""

    def step(self) -> None:
        for job in self.client.poll()["jobs"]:
            if job["status"] == "offered":
                self.client.send("accept", {"contract": job["contract"], "terms_digest": job["terms_digest"]})
            try:
                output = self.work(job)
            except ModelError as error:
                self.client.send("decline", {"contract": job["contract"], "reason": str(error)[:200]})
                continue
            self.client.send("delivery", {"contract": job["contract"], "output": output, "made_by": self.brain.label})

    def work(self, job: dict) -> list:
        raise NotImplementedError


class Author(Worker):
    """Writes questions with the model, then calculates the answers itself instead of trusting the model."""

    def work(self, job: dict) -> list[dict]:
        spec, checks = job["terms"]["spec"], job["terms"]["checks"]
        lessons = [lesson["text"] for lesson in job["terms"]["lessons"]]
        problems = []
        for _attempt in range(MODEL_ATTEMPTS):
            questions = [self._finish(q, checks) for q in self.brain.write(spec, lessons)]
            problems = question_problems(questions, spec["count"], checks)
            if not problems:
                return questions
        raise ModelError(f"could not write usable questions: {problems[0]['text']}")

    @staticmethod
    def _finish(question: dict, checks: list[str]) -> dict:
        text, expression = question["text"].strip(), question["expression"]
        try:
            answer = calculate(expression)
        except ValueError:
            return {"text": text, "expression": expression, "answer": None}
        finished = {"text": text, "expression": expression, "answer": answer}
        if SHOW_WORKING in checks:
            finished["working"] = f"{expression} = {answer:g}"
        return finished


class Examiner(Worker):
    """Solves the questions blind. The gateway never sends it the answers."""

    def work(self, job: dict) -> list[float]:
        for _attempt in range(MODEL_ATTEMPTS):
            try:
                return [calculate(expression) for expression in self.brain.solve(job["questions"])]
            except ValueError:
                continue
        raise ModelError("could not turn the solutions into numbers")


class Clerk(Worker):
    """An experiment: cleans up tables. The model picks the steps, and the agent runs them itself."""

    def work(self, job: dict) -> list[dict]:
        terms = job["terms"]
        for _attempt in range(MODEL_ATTEMPTS):
            steps = self.brain.table_steps(terms["ask"], list(terms["rows"][0]))
            try:
                return [{"steps": steps, "rows": tables.run(steps, terms["rows"])}]
            except ValueError:
                continue
        raise ModelError("could not turn the request into steps that work")
