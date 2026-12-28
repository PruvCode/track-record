"""How sure a score is, for all work and for one skill. Nothing here changes a score."""

import pytest
from helpers import World

from trackrecord import evidence
from trackrecord.estimate import beta_cdf, beta_quantile, careful_score
from trackrecord.network import SOLVE, WRITE, Refused
from trackrecord.state import State


def test_the_beta_distribution_matches_known_values():
    assert beta_cdf(1, 1, 0.3) == pytest.approx(0.3)
    assert beta_cdf(2, 1, 0.5) == pytest.approx(0.25)  # x squared
    assert beta_cdf(3, 4, 0.4) == pytest.approx(0.45568)
    for a, b in ((1, 1), (2, 5), (120, 7), (1.5, 4)):
        for share in (0.05, 0.5, 0.95):
            assert beta_cdf(a, b, beta_quantile(share, a, b)) == pytest.approx(share, abs=1e-6)


def test_the_same_score_with_more_evidence_is_surer():
    assert careful_score(20, 2, 0.25) > careful_score(2, 0.2, 0.25)
    wide, narrow = ((beta_quantile(0.05, 1 + g, 1 + b), beta_quantile(0.95, 1 + g, 1 + b)) for g, b in ((2, 1), (20, 10)))
    assert wide[0] < narrow[0] and narrow[1] < wide[1]


def test_strength_needs_both_different_owners_and_enough_work():
    assert evidence.strength(0, 0) == "none"
    assert evidence.strength(1, 50) == "low"
    assert evidence.strength(2, 2) == "medium"
    assert evidence.strength(5, 5) == "high"
    assert evidence.strength(9, 1) == "low"
    assert evidence.strength(0, 3, cheating=3) == "high"


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def finish(world, writer=None, wrong=False):
    task = world.task()
    world.write(task, worker=writer, wrong=wrong)
    if not wrong:
        world.solve(task)
    return task


def look(world, agent, skill=None, **details):
    return evidence.assess(world.network.state, agent.id, skill, **details)


def test_every_number_comes_from_the_history(world):
    for _ in range(3):
        finish(world)
    found = look(world, world.author)
    assert (found["verified"], found["passed"], found["failed"], found["success_rate"]) == (3, 3, 0, 100)
    assert (found["good"], found["volume"], found["not_counted"]) == (1.5, 1.5, 1)
    assert (found["owners"], found["requesters"], found["strength"]) == (1, 1, "low")
    assert found["reputation"] == world.score(world.author)
    assert found["range"][0] < found["reputation"] < found["range"][1]
    assert found["independent_volume"] == 1  # three jobs for one owner are no more than one independent opinion


def test_a_newcomer_has_no_evidence_instead_of_a_made_up_number(world):
    found = look(world, world.author)
    assert found["strength"] == "none" and found["success_rate"] is None and found["recent"]["freshness"] == "none"
    assert found["range"] == [5, 95]


def test_skills_are_separate_but_cheating_is_not(world):
    both = world.join("Both", [WRITE, SOLVE], ["write", "examine"])
    world.network.command("stop", {"target": world.author.id})
    finish(world, both)
    rows = {row["skill"]: row for row in evidence.skills(world.network.state, both.id)}
    assert rows[WRITE]["enough"] and rows[WRITE]["reputation"] == 67
    assert not rows[SOLVE]["enough"] and rows[SOLVE]["reputation"] == 50
    with pytest.raises(Refused):
        world.network.submit(both.message("rating", {}, world.network.id, claim=world.examiner.id))
    rows = {row["skill"]: row for row in evidence.skills(world.network.state, both.id)}
    assert all(row["cheating"] == 1 for row in rows.values()) and rows[SOLVE]["reputation"] == 20


def test_an_open_dispute_shows_for_both_sides_and_costs_nobody(world):
    task = world.task()
    world.write(task)
    world.solve(task, answers=(1.0, 8.0, 18.0))
    for agent in (world.author, world.examiner):
        assert look(world, agent)["disputes"] == 1 and world.score(agent) == 50
    assert look(world, world.author, SOLVE)["disputes"] == 0


def test_looking_back_uses_the_time_it_is_given(world):
    finish(world)
    now = look(world, world.author)
    assert now == look(world, world.author)  # the computer's clock plays no part
    later = look(world, world.author, at="2030-01-01T00:00:00+00:00")
    assert later["recent"]["freshness"] == "old" and later["recent"]["windows"]["30d"]["jobs"] == 0
    assert later["reputation"] == now["reputation"] and later["recent"]["lifetime"] == 1  # being quiet costs nothing


def test_a_failure_is_named_until_good_work_follows_and_stays_in_the_count(world):
    finish(world, wrong=True)
    [contract] = world.network.state.contracts.values()
    assert look(world, world.author)["recovery"] == {"failures": 1, "last_failure": contract.decided, "passed_since": 0}
    contract.status = "passed"  # had it passed, there would be nothing to recover from
    assert look(world, world.author)["recovery"] is None


def test_replaying_to_any_moment_gives_what_was_known_then(world):
    known = {}
    for _ in range(2):
        finish(world)
        known[world.network.ledger.count] = look(world, world.author)
    for end, found in known.items():
        state = State()
        for record in world.network.ledger.verified_records():
            if record.seq <= end:
                state.apply(record)
        assert evidence.assess(state, world.author.id) == found
