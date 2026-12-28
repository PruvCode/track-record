"""Measures the network, and keeps three kinds of result apart:

  deterministic  scripted agents and generated cases, so the same result every time
  recorded       the three agents in their own processes, replaying one real qwen3:8b run
  live           the same three agents asking qwen3:8b now (only with --live, needs Ollama)

Every result says how many cases it is based on. Nothing here changes a rule or a threshold.
Run: uv run python evals/evaluate.py [--live] [--save evals/results.json]
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import statistics
import sys
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parents[1] / "tests"))
from helpers import World  # the scripted agents that the tests use

from trackrecord import attacks, explain, report, tables
from trackrecord.arena import Arena
from trackrecord.brains import MODEL, RECORDING, TABLE_RECORDING, make_brain, ollama_ready
from trackrecord.checker import BASE_CHECKS, calculate, question_problems
from trackrecord.network import SOLVE, TABLE, WRITE, Network
from trackrecord.state import State

ATTACK_ROUNDS = 3
JOBS = 10
LIVE_JOBS = 3


def rate(good: int, total: int) -> dict:
    return {"count": good, "of": total}


def times(seconds: list[float]) -> dict:
    ordered = sorted(seconds)
    return {"samples": len(ordered), "median_ms": round(statistics.median(ordered) * 1000, 1),
            "slowest_ms": round(ordered[-1] * 1000, 1)}


# Deterministic

def question_checks(_root: Path) -> dict:
    """Does the checker reject right answers, or let wrong ones through?"""
    questions = [{"text": q["text"], "expression": q["expression"], "answer": calculate(q["expression"])}
                 for q in json.loads(RECORDING.read_text())["questions"]]
    size, checks = 4, list(BASE_CHECKS)
    groups = [questions[start:start + size] for start in range(len(questions) - size + 1)]
    changes: dict[str, Callable[[list[dict], int], list]] = {
        "one answer is wrong": lambda g, n: [{**q, "answer": q["answer"] + 1} if i == n else q for i, q in enumerate(g)],
        "one question is missing": lambda g, n: g[:n] + g[n + 1:],
        "one question is repeated": lambda g, n: [g[(n + 1) % size] if i == n else q for i, q in enumerate(g)],
        "one calculation is code": lambda g, n: [{**q, "expression": "__import__('os')"} if i == n else q for i, q in enumerate(g)],
    }
    caught = {name: rate(sum(bool(question_problems(change(g, n), size, checks)) for g in groups for n in range(size)),
                         len(groups) * size) for name, change in changes.items()}
    return {"right work that was rejected": rate(sum(bool(question_problems(g, size, checks)) for g in groups), len(groups)),
            "wrong work that was caught": caught}


def table_checks(_root: Path) -> dict:
    saved = json.loads(TABLE_RECORDING.read_text())["steps"]
    wrong = caught = 0
    for name, job in tables.JOBS.items():
        steps = saved[job.ask]
        for n in range(len(steps)):  # leave each step out in turn, with a table that honestly matches the steps
            broken = steps[:n] + steps[n + 1:]
            wrong += 1
            try:
                rows = tables.run(broken, job.rows)
            except (ValueError, KeyError, TypeError):
                rows = []
            caught += bool(tables.table_problems([{"steps": broken, "rows": rows}], name))
    right = [tables.table_problems([{"steps": saved[job.ask], "rows": tables.run(saved[job.ask], job.rows)}], name)
             for name, job in tables.JOBS.items()]
    return {"right work that was rejected": rate(sum(map(bool, right)), len(right)), "wrong work that was caught": rate(caught, wrong)}


def reputation(root: Path) -> dict:
    """Work the scores out a second time, and compare them with the network at every moment of its history."""
    world = World(root)
    cheats = [world.join(f"Cheat {n}", [WRITE], ["write"]) for n in range(4)]
    for n in range(12):
        task = world.task()
        if n % 3 == 0:
            world.network.command("stop", {"target": world.author.id})  # or nobody would hire the cheat
            world.write(task, worker=cheats[n // 3], wrong=True)
            world.network.command("resume", {"target": world.author.id})
        world.write(task)
        world.solve(task)
        world.send(world.planner, "publish", task=task)
    records = list(world.network.ledger.verified_records())
    trust = world.network.state.trust
    sums = right_sums = past = right_past = 0
    lines = {agent: explain.receipts(trust.of(agent), world.network.name) for agent in world.network.state.agents}
    for changes in lines.values():
        for change in changes:
            sums += 1
            right_sums += change["score"] == round(100 * (1 + change["good"]) / (2 + change["good"] + change["bad"]))
    replayed = State()
    for record in records:
        replayed.apply(record)
        for agent in replayed.agents:
            seen = [change for change in lines[agent] if change["record"] <= record.seq]
            past += 1
            right_past += (seen[-1] if seen else explain.start())["score"] == replayed.trust.of(agent).score
    reopened = Network(root)
    same = sum(reopened.state.trust.of(agent).receipts == trust.of(agent).receipts for agent in reopened.state.agents)

    # Memory: every writing contract after the lesson must carry it, and no solving contract may
    contracts = [r for r in records if r.kind == "contract"]
    lesson = next(r.seq for r in records if r.kind == "lesson")
    later = [r for r in contracts if r.data["skill"] == WRITE and r.seq > lesson]
    solving = [r for r in contracts if r.data["skill"] == SOLVE]
    return {"score sums that match a second calculation": rate(right_sums, sums),
            "past scores that match a full replay": rate(right_past, past),
            "agents with the same history after a restart": rate(same, len(reopened.state.agents)),
            "later writing contracts that carry the lesson": rate(sum(bool(r.data["terms"]["lessons"]) for r in later), len(later)),
            "other contracts that wrongly carry it": rate(sum(bool(r.data["terms"]["lessons"]) for r in solving), len(solving)),
            "copies of the same lesson": sum(r.kind == "lesson" for r in records)}


def experiments(root: Path) -> dict:
    """The optional rules next to the original ones, on the same history."""
    result = {}
    for name in ("original rules", "skill-scores"):
        world = World(root / name.replace(" ", "-"))
        if name in ("skill-scores",):
            world.network.command("experiment", {"name": name})
        both = world.join("Both", [WRITE, SOLVE], ["write", "examine"], about="maths")
        world.network.command("stop", {"target": world.author.id})
        task = world.task()
        world.write(task, worker=both)
        world.solve(task)
        world.network.command("resume", {"target": world.author.id})
        found = world.send(world.planner, "need", task=world.task(), skill=SOLVE, query="maths")
        result[name] = {"a proven writer, when a solver is needed": next(e["score"] for e in found["ranked"] if e["name"] == "Both")}
    for name in ("original rules", "trials"):
        world = World(root / f"new-{name.replace(' ', '-')}")
        first, second = (world.join(who, [WRITE], ["write"], about="maths") for who in ("First", "Second"))
        world.network.command("stop", {"target": world.author.id})
        if name == "trials":
            world.network.command("experiment", {"name": name})
            contract = world.network.command("trial", {"agent": second.id})["contract"]
            job = world.poll(second)["jobs"][0]
            world.send(second, "accept", contract=contract, terms_digest=job["terms_digest"])
            output = attacks.scripted_questions(job["terms"]["spec"]["count"], job["terms"]["checks"], wrong=False)
            world.send(second, "delivery", contract=contract, output=output, made_by="script")
        found = world.send(world.planner, "need", task=world.task(), skill=WRITE, query="maths")
        result.setdefault(name, {})["who is hired from two unknown agents"] = found["ranked"][0]["name"]
        result[name]["score of the one who had the chance of a trial"] = world.score(second)
        del first
    return result


# Recorded

def attack_rounds(root: Path) -> dict:
    """Each attack on fresh networks of its own, compared with what the documents say should happen."""
    counts: dict[str, dict] = {}
    for name in attacks.ATTACKS:
        made = {"steps": 0, "stopped": 0, "got through, as documented": 0, "not as expected": 0}
        for n in range(ATTACK_ROUNDS):
            folder = root / f"{name}-{n}"
            with Arena(folder, "recorded") as arena:
                attacks.run(name, arena)
                scenario = next(s for s in report.build(arena.network, folder)["scenarios"] if s["name"] == name)
            for step in scenario["steps"]:
                made["steps"] += 1
                through = step["outcome"] == report.LIMIT
                made["not as expected"] += not step["as_expected"]
                made["got through, as documented"] += through and step["as_expected"]
                made["stopped"] += not through
        counts[name] = {**made, "networks": ATTACK_ROUNDS}
    return counts


def _attack(name_root: tuple[str, str]) -> tuple[str, dict]:
    name, root = name_root
    kept, attacks.ATTACKS = attacks.ATTACKS, {name: attacks.ATTACKS[name]}
    try:
        return name, attack_rounds(Path(root))[name]
    finally:
        attacks.ATTACKS = kept


def finished_jobs(root: Path, brain: str, jobs: int) -> dict:
    """Give the three agents real jobs, and time the dashboard while the history grows."""
    done, seconds, pages = 0, [], []
    with Arena(root, brain) as arena:
        headers = {"X-Operator-Token": arena.token}
        for _ in range(jobs):
            began = time.monotonic()
            task = arena.run_goal(attacks.GOAL, timeout=900)
            seconds.append(time.monotonic() - began)
            done += arena.network.state.tasks[task].status == "done"
        for _ in range(30):
            for path in ("/api/state", "/api/records", "/api/learned", "/api/report"):
                began = time.monotonic()
                httpx.get(arena.url + path, headers=headers, timeout=30).raise_for_status()
                pages.append((path, time.monotonic() - began))
        records = arena.network.ledger.count
        failed = sum(r.kind == "verdict" and r.data["result"] == "failed" for r in arena.network.ledger.verified_records())
    return {"jobs finished": rate(done, jobs), "deliveries that failed on the way": failed, "time for one job": times(seconds),
            "events in the history": records,
            "dashboard replies": {path: times([s for p, s in pages if p == path]) for path in dict.fromkeys(p for p, _ in pages)}}


def tables_recorded(root: Path) -> dict:
    done = 0
    with Arena(root, "recorded", experiments=["tables"]) as arena:
        for name, job in tables.JOBS.items():
            task = arena.run_goal(job.ask, timeout=60, table=name)
            done += arena.network.state.tasks[task].status == "done"
    return {"table jobs finished": rate(done, len(tables.JOBS)), "skill": TABLE}


# Live

def live_tables(_root: Path) -> dict:
    brain, right, total, seconds = make_brain("live"), 0, 0, []
    for name, job in tables.JOBS.items():
        for _ in range(3):
            began = time.monotonic()
            steps = brain.table_steps(job.ask, list(job.rows[0]))
            seconds.append(time.monotonic() - began)
            total += 1
            try:
                right += not tables.table_problems([{"steps": steps, "rows": tables.run(steps, job.rows)}], name)
            except (ValueError, KeyError, TypeError):
                pass
    return {"plans that passed every check, first try": rate(right, total), "time for one plan": times(seconds)}


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--live", action="store_true", help=f"also measure {MODEL} through Ollama (several minutes)")
    options.add_argument("--save", type=Path, help="write the results to a file")
    chosen = options.parse_args()
    if chosen.live and not ollama_ready():
        sys.exit(f"Start Ollama with {MODEL} first.")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        result = {"made_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                  "computer": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}"}
        result["deterministic"] = {"question checks": question_checks(root), "table checks": table_checks(root),
                                   "reputation and memory": reputation(root / "reputation"), "experiments": experiments(root / "experiments")}
        # Timed on its own, so that nothing else slows it down
        result["recorded"] = {"teamwork": finished_jobs(root / "jobs", "recorded", JOBS), "tables": tables_recorded(root / "tables")}
        with ProcessPoolExecutor(4) as pool:
            result["recorded"]["attacks"] = dict(pool.map(_attack, [(name, str(root / "attacks")) for name in attacks.ATTACKS]))
        if chosen.live:
            result["live"] = {"model": MODEL, "teamwork": finished_jobs(root / "live", "live", LIVE_JOBS), "tables": live_tables(root)}
    text = json.dumps(result, indent=2, ensure_ascii=False)
    text = re.sub(r'\{\s+"count": (\d+),\s+"of": (\d+)\s+\}', r'"\1 of \2"', text)
    if chosen.save:
        chosen.save.write_text(text + "\n")
    print(text)
    bad = sum(row["not as expected"] for row in result["recorded"]["attacks"].values())
    sys.exit(f"{bad} attack steps did not end as documented" if bad else 0)


if __name__ == "__main__":
    main()
