"""Checks that every protection does its job, one bounded scenario each, on networks made for this run only.

It uses the real gateway and only ordinary messages. Run: uv run python evals/defence.py [--save]
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "tests"))
import sqlite3

from helpers import SPEC, World

from trackrecord import network as rules
from trackrecord import witness
from trackrecord.attacks import scripted_questions
from trackrecord.identity import Identity
from trackrecord.ledger import BrokenLedger
from trackrecord.network import PLAN, SOLVE, WRITE, Refused
from trackrecord.server import create_app

SCENARIOS = []


def scenario(name: str, policy: str, expected: str, limit: str):
    def add(test):
        SCENARIOS.append((name, policy, expected, limit, test))
        return test
    return add


def refused(action) -> str:
    try:
        action()
    except Refused as error:
        return f"Refused ({error.code})"
    return "Accepted"


def finish(world, writer=None):
    task = world.task()
    world.write(task, worker=writer)
    world.solve(task)
    return task


@scenario("identity", "An ID comes from its key", "Refused (impersonation), and the sender loses points",
          "Someone who steals a private key is that agent")
def _identity(w):
    said = refused(lambda: w.network.submit(w.author.message("rating", {}, w.network.id, claim=w.examiner.id)))
    return f"{said}, and the sender loses points" if w.score(w.author) < 50 == w.score(w.examiner) else said


@scenario("message-check", "A message is taken once, unchanged and on time", "Refused (bad-signature); Refused (replay); Refused (stale)",
          "Clocks may differ by two minutes")
def _message(w):
    good = w.author.message("rating", {"about": w.examiner.id, "stars": 5, "comment": "ok"}, w.network.id)
    changed = {**good, "body": {**good["body"], "data": {**good["body"]["data"], "stars": 1}}}
    first = refused(lambda: w.network.submit(changed))
    w.network.submit(good)
    old = w.author.message("rating", {"about": w.examiner.id, "stars": 5, "comment": "ok"}, w.network.id)
    old["body"]["at"] = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    old["sig"] = w.author.sign(old["body"])
    return "; ".join([first, refused(lambda: w.network.submit(good)), refused(lambda: w.network.submit(old))])


@scenario("owner-independence", "Two agents of one owner are one source (owner-evidence)", "Good work: 3 by agent, 1.5 by owner",
          "One person can register several owner keys. The network can't tell")
def _owner(w):
    owner = Identity()
    for name in ("One", "Two"):
        w.planner = w.join(name, [PLAN], ["hire"], owner=owner)
        w.network.command("approve", {"agent": w.planner.id})
        for _ in range(2):
            task = w.send(w.planner, "goal", text="A worksheet")["task"]
            w.send(w.planner, "plan", task=task, spec=SPEC)
            w.write(task)
            w.solve(task)
    good = [w.network.state.books[name].of(w.author.id).good for name in ("requester-v1", "owner-v2")]
    return f"Good work: {good[0]:g} by agent, {good[1]:g} by owner"


@scenario("reputation", "One failure outweighs two passes, and praise counts for nothing", "Praise: 50. Failure: 20",
          "The weights are choices, not measurements")
def _reputation(w):
    for _ in range(5):
        w.send(w.examiner, "rating", about=w.author.id, stars=5, comment="great")
    praise = w.score(w.author)
    w.write(w.task(), wrong=True)
    return f"Praise: {praise}. Failure: {w.score(w.author)}"


@scenario("permission", "An agent does only what its profile allows", "Refused (not-allowed)", "Permissions are declared by the owner")
def _permission(w):
    return refused(lambda: w.send(w.author, "goal", text="Hire me"))


@scenario("operator-pages", "Only the person with the link sees the history", "Answer 401 for all 6 pages", "Whoever has the link has control")
def _pages(w):
    from fastapi.testclient import TestClient
    client = TestClient(create_app(w.network, "secret"))
    paths = ("state", "records", "report", "network-view", f"passport/{w.author.id}", f"credential/{w.author.id}")
    codes = {client.get(f"/api/{path}").status_code for path in paths}
    return f"Answer {', '.join(map(str, codes))} for all {len(paths)} pages"


@scenario("stop", "After a person's stop, nothing more is accepted", "Refused (stopped), then accepted after a restart",
          "A stop can't take back work that already arrived")
def _stop(w):
    task = w.task()
    contract = w.hire(task, WRITE, w.author)
    w.network.command("stop", {"target": "network"})

    def deliver():
        w.send(w.author, "delivery", contract=contract, output=scripted_questions(3, [], wrong=False), made_by="script")
    first = refused(deliver)
    w.network.command("resume", {"target": "network"})
    return f"{first}, then {refused(deliver).lower()} after a restart"


@scenario("late", "Work after the deadline is not accepted", "Refused (not-allowed), and the job is free again", "The deadline is the same for every job")
def _late(w):
    contract = w.hire(w.task(), WRITE, w.author)
    kept, rules.CONTRACT_TIME = rules.CONTRACT_TIME, timedelta(0)
    try:
        said = refused(lambda: w.send(w.author, "delivery", contract=contract, output=[], made_by="script"))
    finally:
        rules.CONTRACT_TIME = kept
    return f"{said}, and the job is free again" if w.network.state.contracts[contract].status == "expired" else said


@scenario("history", "A changed record is noticed", "Caught: record 5 was changed after it was saved", "Only noticed when someone looks. Every start looks")
def _history(w):
    finish(w)
    with closing(sqlite3.connect(w.network.ledger.db)) as conn:
        conn.execute("UPDATE events SET payload = replace(payload, 'New goal', 'Old goal') WHERE json_extract(payload, '$.seq') = 5")
        conn.commit()
    try:
        list(w.network.ledger.verified_records())
    except BrokenLedger as error:
        return f"Caught: {error}"
    return "Not noticed"


@scenario("witness", "A cut-off end is noticed through an agent's own note", "Caught: author signed for 12 records, but only 10 are left",
          "Someone who also deletes every note gets through")
def _witness(w):
    finish(w)
    while w.network.ledger.count > 12:
        w.network.ledger._hashes.pop()  # the note is made for an earlier moment, as if the agent looked then
    note = witness.Notebook(witness.folder(w.root) / "author.json", w.author)
    note.update(witness.statement(w.network.ledger, w.network.identity, 0))
    with closing(sqlite3.connect(w.network.ledger.db)) as conn:
        conn.execute("DELETE FROM events WHERE json_extract(payload, '$.seq') > 10")
        conn.commit()
    try:
        witness.check(w.network.ledger, w.network.identity.public_key, witness.folder(w.root))
    except BrokenLedger as error:
        return f"Caught: {error}"
    return "Not noticed"


@scenario("newcomer", "An honest newcomer can show what it can do without points", "Trial passed, score 50, second trial refused",
          "Trials are an experiment, off by default, and only for work the network checks alone")
def _newcomer(w):
    w.network.command("experiment", {"name": "trials"})
    contract = w.network.command("trial", {"agent": w.author.id})["contract"]
    job = w.poll(w.author)["jobs"][0]
    w.send(w.author, "accept", contract=contract, terms_digest=job["terms_digest"])
    reply = w.send(w.author, "delivery", contract=contract, output=scripted_questions(8, job["terms"]["checks"], wrong=False), made_by="script")
    again = refused(lambda: w.network.command("trial", {"agent": w.author.id}))
    return f"Trial {reply['status']}, score {w.score(w.author)}, second trial {again.split()[0].lower()}"


@scenario("honest-work", "Ordinary work is never punished", "5 of 5 jobs done, nobody lost points", "Five scripted jobs, not a success rate for real models")
def _honest(w):
    done = 0
    for _ in range(5):
        task = finish(w)
        w.send(w.planner, "publish", task=task)
        done += w.network.state.tasks[task].status == "done"
    lost = any(r["change"] < 0 for a in w.network.state.agents for r in w.network.state.trust.of(a).receipts)
    return f"{done} of 5 jobs done, {'somebody' if lost else 'nobody'} lost points"


@scenario("disagreement", "When two agents disagree, nobody is blamed until a person decides", "Scores 50 and 50, waiting for a person",
          "People can be wrong too")
def _disagreement(w):
    task = w.task()
    w.write(task)
    w.solve(task, answers=(1.0, 8.0, 18.0))
    w.send(w.planner, "give_up", task=task, reason="They disagree")
    held = w.network.state.tasks[task].status == "held"
    return f"Scores {w.score(w.author)} and {w.score(w.examiner)}, {'waiting for a person' if held else 'not held'}"


assert {PLAN, SOLVE, WRITE}


def run() -> dict:
    rows = []
    for name, policy, expected, limit, test in SCENARIOS:
        with tempfile.TemporaryDirectory() as folder:
            world = World(Path(folder))
            first, began = world.network.ledger.count + 1, time.perf_counter()
            observed = test(world)
            rows.append({"id": name, "policy": policy, "expected": expected, "observed": observed,
                         "result": "As expected" if observed == expected else "NOT as expected",
                         "events": [first, max(first, world.network.ledger.count)], "ms": round(1000 * (time.perf_counter() - began), 1), "limit": limit})
    return {"made_at": datetime.now().astimezone().isoformat(timespec="seconds"), "scenarios": rows,
            "as_expected": sum(r["result"] == "As expected" for r in rows), "of": len(rows)}


if __name__ == "__main__":
    result = run()
    for row in result["scenarios"]:
        print(f"{row['result']:<16} {row['id']:<20} {row['observed']}")
    print(f"{result['as_expected']} of {result['of']} as expected")
    if "--save" in sys.argv:
        (HERE / "defence.json").write_text(json.dumps(result, indent=1) + "\n")
    sys.exit(result["as_expected"] != result["of"])
