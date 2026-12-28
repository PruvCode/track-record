"""The safety report counts real events, and never contains anything secret."""

import json

from fastapi.testclient import TestClient
from helpers import World

from trackrecord import attacks, report
from trackrecord.network import WRITE
from trackrecord.server import create_app


def busy_world(tmp_path):
    world = World(tmp_path)
    mallory = world.join("Mallory", [WRITE], ["write"])
    task = world.task()
    world.write(task, worker=mallory, wrong=True)
    world.write(task)
    world.solve(task)
    world.send(world.planner, "publish", task=task)
    world.network.command("stop", {"target": mallory.id})
    return world


def test_the_numbers_are_counted_from_the_history(tmp_path):
    numbers = report.build(busy_world(tmp_path).network, tmp_path)["numbers"]
    assert numbers == {
        "Registered agents": 4, "Finished jobs": 1, "Deliveries that passed": 2, "Deliveries that failed": 1,
        "Attempts to cheat that were blocked and recorded": 0, "Trust changes": 3, "Lessons learned": 1,
        "Contracts that used a lesson": 1, "Times a person stopped or removed something": 1,
        "Jobs settled by a person": 0, "Jobs waiting for a person now": 0}


def test_an_attack_nobody_ran_is_never_reported_as_passed(tmp_path):
    made = report.build(busy_world(tmp_path).network, tmp_path)
    assert {s["name"] for s in made["scenarios"]} == set(attacks.ATTACKS)
    assert not any(s["tested"] or s["steps"] for s in made["scenarios"])
    assert report.render(made).count("Not tested yet.") == len(attacks.ATTACKS)


def test_a_result_that_was_not_expected_is_marked(tmp_path):
    world = busy_world(tmp_path)
    step = {"tried": "x", "response": "Accepted", "before": 50, "after": 71, "got_through": True}
    (tmp_path / "attacks").mkdir()
    (tmp_path / "attacks" / "bad-work.json").write_text(json.dumps(
        {"steps": [step] * 3, "at": "now", "records": [1, 2]}))
    made = report.build(world.network, tmp_path)
    scenario = next(s for s in made["scenarios"] if s["name"] == "bad-work")
    assert [s["outcome"] for s in scenario["steps"]] == [report.LIMIT] * 3
    assert not any(s["as_expected"] for s in scenario["steps"]) and "(not expected)" in report.render(made)


def test_the_report_holds_no_keys_signatures_or_tokens(tmp_path):
    world = busy_world(tmp_path)
    client = TestClient(create_app(world.network, "operator-token"))
    for path in ("/api/report", "/api/report.html"):
        assert client.get(path).status_code == 401
        page = client.get(path, headers={"X-Operator-Token": "operator-token"}).text
        secrets = [p.read_bytes().hex() for p in (tmp_path / "keys").glob("*.key")]
        secrets += [value for r in world.network.ledger.verified_records() for value in (r.envelope["sig"], r.envelope["by"])]
        assert secrets and not any(secret in page for secret in [*secrets, "operator-token", str(tmp_path)])


def test_agent_text_is_escaped(tmp_path):
    world = busy_world(tmp_path)
    (tmp_path / "attacks").mkdir()
    step = {"tried": "<script>", "response": "<img onerror=x>", "before": 50, "after": 50, "got_through": False}
    (tmp_path / "attacks" / "bad-work.json").write_text(json.dumps({"steps": [step] * 3, "at": "now", "records": [1, 2]}))
    page = report.render(report.build(world.network, tmp_path))
    assert "<script>" not in page and "<img" not in page
