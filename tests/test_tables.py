"""The second kind of work: steps are data, checked by recalculating and by tables the agent never saw."""

import json

import pytest
from helpers import World

from trackrecord import tables
from trackrecord.brains import TABLE_RECORDING
from trackrecord.network import PLAN, TABLE, Refused
from trackrecord.server import render_result

RIGHT = [{"do": "remove repeats", "column": "roll"},
         {"do": "keep", "column": "attendance", "compare": "at least", "value": 75},
         {"do": "sort", "column": "marks", "order": "highest first"}]


def deliver(steps, job="merit-list"):
    return [{"steps": steps, "rows": tables.run(steps, tables.JOBS[job].rows)}]


def codes(output, job="merit-list"):
    return [p["code"] for p in tables.table_problems(output, job)]


def test_right_work_passes_and_wrong_work_does_not():
    assert codes(deliver(RIGHT)) == []
    assert "wrong_table" in codes(deliver(RIGHT[1:]))
    assert "wrong_table" in codes(deliver([*RIGHT[:2], {**RIGHT[2], "order": "lowest first"}]))
    assert codes([{"steps": RIGHT, "rows": []}]) == ["not_from_steps", "wrong_table"]


def test_steps_that_only_fit_the_visible_table_are_caught():
    lucky = [RIGHT[0], {**RIGHT[1], "compare": "at least", "value": 74.5}, RIGHT[2]]
    assert codes(deliver(lucky)) == []  # the same as 75 on whole numbers
    lucky[1] = {"do": "keep", "column": "roll", "compare": "at least", "value": 1}
    assert "fails_unseen" in codes(deliver(lucky))


@pytest.mark.parametrize("steps", [
    None, [], "x", [1], [{}], [{"do": "__import__('os')"}], [{"do": "keep", "column": "marks"}], [{"do": "sort", "column": "age"}],
    [{"do": "keep", "column": "name", "compare": "at least", "value": 3}], [{"do": "average", "column": "name", "group": "roll"}],
    [{"do": "sort", "column": ["marks"], "order": "x"}], RIGHT * 5,
])
def test_anything_but_the_allowed_steps_is_refused(steps):
    assert codes([{"steps": steps, "rows": []}]) == ["bad_steps"]


@pytest.mark.parametrize("output", [None, [], [1], [{"steps": []}], [{"steps": RIGHT, "rows": [], "more": 1}]])
def test_junk_is_refused(output):
    assert codes(output) == ["bad_shape"]


def test_the_saved_model_answers_are_real_and_pass():
    saved = json.loads(TABLE_RECORDING.read_text())
    assert saved["model"] == "qwen3:8b"
    for name, job in tables.JOBS.items():
        assert codes(deliver(saved["steps"][job.ask], name), name) == []


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def test_the_experiment_is_off_unless_the_operator_switches_it_on(world):
    with pytest.raises(Refused, match="experiment is off"):
        world.network.command("goal", {"text": "x", "table": "merit-list"})


def test_a_table_job_uses_the_same_trust_as_any_other(world):
    world.network.command("experiment", {"name": "tables"})
    clerk, cheat = (world.join(name, [TABLE], ["write"]) for name in ("Clerk", "Cheat"))
    task = world.network.command("goal", {"text": "x", "table": "merit-list"})["task"]
    world.send(world.planner, "plan", task=task, spec={"table": "merit-list"})
    for worker, steps in ((cheat, RIGHT[2:]), (clerk, RIGHT)):
        contract = world.hire(task, TABLE, worker)
        world.send(worker, "delivery", contract=contract, output=deliver(steps), made_by="script")
    world.send(world.planner, "publish", task=task)
    assert (world.score(cheat), world.score(clerk)) == (20, 67)
    assert "Save as a CSV file" in render_result(world.network, task)
    assert PLAN in world.network.state.agents[world.planner.id].skills
