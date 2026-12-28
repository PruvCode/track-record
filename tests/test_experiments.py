"""Experiments are off by default, are switched on by a signed record, and never change the original rules."""

import itertools

import pytest
from helpers import World

from trackrecord.attacks import scripted_questions
from trackrecord.discovery import MATCH_SHARE, TRIAL_POINTS, TRUST_SHARE
from trackrecord.network import EXPERIMENTS, SOLVE, TRIAL_SPEC, WRITE, Network, Refused
from trackrecord.trust import score


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def search(world, skill, query="maths"):
    return world.send(world.planner, "need", task=world.task(), skill=skill, query=query)


def finish(world, writer=None):
    task = world.task()
    world.write(task, worker=writer)
    world.solve(task)


def test_nothing_is_on_by_default_and_a_restart_keeps_what_was_switched_on(world):
    assert world.network.state.experiments == set()
    for name in EXPERIMENTS:
        world.network.command("experiment", {"name": name})
        with pytest.raises(Refused):
            world.network.command("experiment", {"name": name})
    assert Network(world.root).state.experiments == set(EXPERIMENTS)


# A score for each skill

def test_a_good_writer_is_not_a_proven_solver(world):
    both = world.join("Both", [WRITE, SOLVE], ["write", "examine"])
    world.network.command("stop", {"target": world.author.id})
    finish(world, both)
    world.network.command("resume", {"target": world.author.id})
    entry = {e["name"]: e["score"] for e in search(world, SOLVE)["ranked"]}
    assert entry["Both"] == 67  # the original rule: one score for everything
    world.network.command("experiment", {"name": "skill-scores"})
    entry = {e["name"]: e["score"] for e in search(world, SOLVE)["ranked"]}
    assert (entry["Both"], entry["Examiner"]) == (50, 67)
    assert {e["name"]: e["score"] for e in search(world, WRITE)["ranked"]}["Both"] == 67


def test_failing_one_skill_does_not_close_another_but_cheating_does(world):
    world.network.command("experiment", {"name": "skill-scores"})
    both = world.join("Both", [WRITE, SOLVE], ["write", "examine"])
    world.write(world.task(), worker=both, wrong=True)
    assert "Both" in [e["name"] for e in search(world, SOLVE)["ranked"]]
    assert "Both" in [e["name"] for e in search(world, WRITE)["skipped"]]
    with pytest.raises(Refused):
        world.network.submit(both.message("rating", {}, world.network.id, claim=world.author.id))
    assert "Both" in [e["name"] for e in search(world, SOLVE)["skipped"]]


# Trial jobs

def trial(world, agent, *, wrong=False):
    contract = world.network.command("trial", {"agent": agent.id})["contract"]
    job = world.poll(agent)["jobs"][0]
    world.send(agent, "accept", contract=contract, terms_digest=job["terms_digest"])
    output = scripted_questions(TRIAL_SPEC["count"], job["terms"]["checks"], wrong=wrong)
    return world.send(agent, "delivery", contract=contract, output=output, made_by="script")


def test_a_trial_never_changes_a_score_and_helps_only_against_other_newcomers(world):
    world.network.command("experiment", {"name": "trials"})
    first, second = world.join("First", [WRITE], ["write"]), world.join("Second", [WRITE], ["write"])
    assert trial(world, second)["status"] == "passed"
    assert world.score(second) == 50
    assert search(world, WRITE)["ranked"][0]["name"] == "Second"
    finish(world, second)
    finish(world, second)
    assert "trial" not in search(world, WRITE)["ranked"][0]  # a real record replaces it
    assert world.score(first) == 50


def test_a_trial_can_never_beat_an_agent_with_one_proven_job():
    newcomer = TRUST_SHARE * score(0, 0) + MATCH_SHARE * 100 + TRIAL_POINTS
    assert newcomer < TRUST_SHARE * score(1, 0)


def test_trials_are_one_each_and_only_for_newcomers(world):
    with pytest.raises(Refused, match="experiment is off"):
        world.network.command("trial", {"agent": world.author.id})
    world.network.command("experiment", {"name": "trials"})
    assert trial(world, world.author, wrong=True)["status"] == "failed"
    assert world.score(world.author) == 50
    task = next(reversed(world.network.state.tasks.values()))
    assert task.status == "ended"
    for agent in (world.author, world.examiner):  # had one already, and doesn't write
        with pytest.raises(Refused):
            world.network.command("trial", {"agent": agent.id})
    finish(world)
    assert not world.network.state.trust.of(world.author.id).trials
    assert Network(world.root).state.trust.of(world.author.id).receipts == world.network.state.trust.of(world.author.id).receipts


def test_a_trial_ends_when_a_person_stops_the_agent(world):
    world.network.command("experiment", {"name": "trials"})
    contract = world.network.command("trial", {"agent": world.author.id})["contract"]
    world.network.command("stop", {"target": world.author.id})
    assert world.network.state.contracts[contract].status == "cancelled"
    assert next(reversed(world.network.state.tasks.values())).status == "ended"


def test_switching_every_experiment_on_leaves_a_normal_job_unchanged(tmp_path):
    results = []
    for names in ((), tuple(EXPERIMENTS)):
        world = World(tmp_path / str(len(names)))
        for name in names:
            world.network.command("experiment", {"name": name})
        for _ in range(2):
            finish(world)
        results.append((world.score(world.author), world.score(world.examiner), search(world, WRITE)["ranked"][0]["name"]))
    assert all(a == b for a, b in itertools.pairwise(results))
