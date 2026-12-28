"""Explanations must agree with what the network really decided, now and at every moment in the past."""

import pytest
from helpers import World

from trackrecord import explain
from trackrecord.checker import SHOW_WORKING
from trackrecord.network import SOLVE, WRITE, Network
from trackrecord.state import State
from trackrecord.trust import CHEAT_WEIGHT, FAIL_WEIGHT


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


@pytest.fixture
def story(world):
    """Mallory fails, Author learns from it, and then she is caught cheating."""
    world.mallory = world.join("Mallory", [WRITE], ["write"], about="Mallory exactly these words")
    world.first = world.task()
    world.write(world.first, worker=world.mallory, wrong=True)
    world.write(world.first)
    world.solve(world.first)
    world.send(world.planner, "publish", task=world.first)
    return world


def records(world):
    return list(world.network.ledger.verified_records())


def receipts(world, agent):
    return explain.receipts(world.network.state.trust.of(agent.id), world.network.name)


# Scores

def test_every_past_score_matches_a_network_that_had_only_seen_that_much(story):
    history, now = records(story), story.network.state
    for end in range(len(history) + 1):
        past = State()
        for record in history[:end]:
            past.apply(record)
        for agent in past.agents:
            seen = [r for r in explain.receipts(now.trust.of(agent), story.network.name) if r["record"] <= end]
            assert (seen[-1] if seen else explain.start())["score"] == past.trust.of(agent).score


def test_a_change_is_explained_with_the_sum_before_and_after(story):
    [failure] = receipts(story, story.mallory)
    assert failure["before"]["working"] == "100 × (1 + 0) ÷ (2 + 0 + 0) = 50"
    assert failure["working"] == "100 × (1 + 0) ÷ (2 + 0 + 3) = 20"
    assert (failure["before"]["hireable"], failure["hireable"], failure["requester"]) == (True, False, "Planner")


def test_work_that_does_not_count_says_why(world):
    for _ in range(3):
        task = world.task()
        world.write(task)
        world.solve(task)
    assert [r["change"] for r in receipts(world, world.author)] == [1.0, 0.5, 0.0]
    assert "Only two jobs" in receipts(world, world.author)[-1]["rule"]


def test_the_rules_quote_the_real_weights():
    assert f"adds {FAIL_WEIGHT:g}" in explain.RULES["Failed the network's check"]
    assert f"adds {CHEAT_WEIGHT:g}" in explain.CHEATING_RULE


# Hiring

def test_hiring_points_add_up_to_the_saved_ranking(story):
    story.send(story.planner, "need", task=story.task(), skill=WRITE, query="exactly these words")
    record = records(story)[-1]
    told = explain.hiring(record)
    for candidate, entry in zip(told["candidates"], record.data["ranked"]):
        assert round(candidate["trust"] + candidate["profile"], 1) == entry["total"]
    author, mallory = told["candidates"]
    assert (author["name"], author["eligible"], author["why"]) == ("Author", True, "The only agent that could take the job")
    assert (mallory["eligible"], mallory["evidence"]) == (False, receipts(story, story.mallory)[0]["record"])


def test_hiring_says_why_a_better_profile_lost(world):
    task = world.task()
    world.write(task)
    world.solve(task)
    world.join("Newcomer", [WRITE], ["write"], about="zebra quartz")
    world.send(world.planner, "need", task=world.task(), skill=WRITE, query="zebra quartz")
    best, second = explain.hiring(records(world)[-1])["candidates"]
    assert best["why"] == "Has the best record, even though another profile matched better"
    assert second["profile"] > best["profile"] and second["why"].endswith("points behind Author")


# Lessons

def test_a_lesson_links_the_mistake_to_the_contract_and_the_work_it_changed(story):
    [lesson] = explain.learned(records(story))
    [use] = lesson["uses"]
    assert (lesson["mistake"]["worker"], use["worker"]) == ("Mallory", "Author")
    assert use["added"] == [SHOW_WORKING] and SHOW_WORKING not in lesson["mistake"]["checks"]
    assert "working" not in lesson["mistake"]["sample"] and use["sample"]["working"].endswith(f"= {use['sample']['answer']:g}")
    kinds = {r.seq: r.kind for r in records(story)}
    assert [kinds[n] for n in (lesson["lesson"], lesson["mistake"]["contract"], use["contract"], use["delivery"])] == \
        ["lesson", "contract", "contract", "delivery"]


def test_a_lesson_survives_a_restart(story):
    before = explain.learned(records(story))
    story.network = Network(story.root)
    assert explain.learned(records(story)) == before
    contract = story.hire(story.task(), WRITE, story.author)
    assert story.network.state.contracts[contract].terms["lessons"][0]["record"] == before[0]["lesson"]


def test_a_lesson_is_reused_by_a_third_agent(story):
    third = story.join("Third", [WRITE], ["write"])
    story.network.command("stop", {"target": story.author.id})
    contract = story.hire(story.task(), WRITE, third)
    assert SHOW_WORKING in story.network.state.contracts[contract].terms["checks"]


def test_a_lesson_about_writing_is_left_out_of_other_work(story):
    solving = [c for c in story.network.state.contracts.values() if c.skill == SOLVE]
    assert solving and all(not c.terms["lessons"] for c in solving)


def test_looking_back_never_shows_a_later_lesson(story):
    history = records(story)
    lesson = next(r.seq for r in history if r.kind == "lesson")
    used = next(r.seq for r in history if r.kind == "contract" and r.data["terms"]["lessons"])
    assert explain.learned(history, lesson - 1) == []
    assert explain.learned(history, lesson)[0]["uses"] == []
    assert explain.learned(history, used)[0]["uses"][0]["delivery"] is None


def test_the_same_mistake_is_only_learned_once(story):
    second = story.join("Second", [WRITE], ["write"])
    story.network.command("stop", {"target": story.author.id})
    story.write(story.task(), worker=second, wrong=True)
    assert story.score(second) == 20
    assert sum(r.kind == "lesson" for r in records(story)) == 1


# Who sent each message, which the stage acts out

def test_every_record_goes_from_someone_known_to_someone_known(story):
    rating = {"about": story.author.id, "stars": 1, "comment": "x"}
    with pytest.raises(Exception, match="does not belong"):
        story.network.submit(story.mallory.message("rating", rating, story.network.id, claim=story.examiner.id))
    story.network.command("stop", {"target": story.first})
    agents = story.network.state.agents
    messages = {r.kind: explain.message(r, agents) for r in records(story)}
    for message in messages.values():
        assert {message["from"], message["to"]} <= {"operator", "network", "trace", *agents}
    assert messages["incident"] == {"from": story.mallory.id, "to": "network", "blocked": True}
    assert messages["contract"]["from"] == "network" and messages["lesson"]["to"] == "trace"
    assert (messages["goal"]["from"], messages["publish"]["to"]) == ("operator", "operator")
