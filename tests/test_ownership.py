"""Evidence counted per owner, next to the original rule that counts per agent."""

import pytest
from helpers import World

from trackrecord.identity import Identity
from trackrecord.ledger import Ledger
from trackrecord.network import PLAN, SOLVE, WRITE, Network
from trackrecord.state import State
from trackrecord.trust import TrustBook

OWNERS = {"a1": "ann", "a2": "ann", "b": "bob", "c": "cat", "w": "wil"}


def books(*approved):
    made = {"agents": TrustBook(), "owners": TrustBook(OWNERS.get)}
    for book in made.values():
        for agent in approved:
            book.approve(agent, 1)
    return made


def give(book, *requesters, skill="s", **details):
    for n, requester in enumerate(requesters, 2):
        book.passed("w", requester, n, same_owner=False, skill=skill, **details)
    return book.of("w")


def test_two_agents_of_one_owner_are_one_source():
    made = books("a1", "a2")
    old, new = (give(made[name], "a1", "a2", "a1", "a2") for name in ("agents", "owners"))
    assert (old.good, new.good) == (3.0, 1.5)
    assert old.established and not new.established  # one owner alone can no longer make an agent established


def test_independent_owners_count_in_full_under_both_rules():
    for book in books("a1", "b", "c").values():
        assert give(book, "a1", "b", "c").good == 3.0


def test_repeat_work_from_one_agent_is_the_same_under_both_rules():
    for book in books("b").values():
        assert give(book, "b", "b", "b").good == 1.5


def test_a_second_agent_of_the_same_owner_is_not_a_second_opinion():
    made = books("a1", "a2")
    old, new = (give(made[name], "a1", "a2", unopposed=True) for name in ("agents", "owners"))
    assert old.good > 0 and new.good == 0
    assert "second owner must agree" in new.receipts[-1]["reason"]
    assert give(books("a1", "b")["owners"], "a1", "b", unopposed=True).good > 0


def test_each_skill_keeps_its_own_count_for_an_owner():
    book = books("a1", "a2")["owners"]
    give(book, "a1", "a2", skill="one")
    give(book, "a1", skill="two")
    standing = book.of("w")
    assert standing.skills["one"].good == 1.5 and standing.skills["two"].good == 1.0
    assert standing.good == 1.5  # in total, one owner still counts at most twice


def test_approving_an_agent_does_not_make_it_another_owner():
    book = books("a1")["owners"]
    give(book, "a1", "a1")
    book.approve("a2", 9)
    assert give(book, "a2").good == 1.5


@pytest.fixture
def world(tmp_path):
    """One owner with two approved planners, and one independent planner."""
    world = World(tmp_path)
    owner = Identity()
    world.pair = [world.join(f"Pair {n}", [PLAN], ["hire"], owner=owner) for n in (1, 2)]
    world.other = world.join("Other", [PLAN], ["hire"])
    for agent in (*world.pair, world.other):
        world.network.command("approve", {"agent": agent.id})
    return world


def job(world, planner):
    world.planner = planner
    task = world.send(planner, "goal", text="A worksheet")["task"]
    world.send(planner, "plan", task=task, spec={"grade": 7, "topic": "percentages", "count": 3})
    world.write(task)
    world.solve(task)


def test_the_history_gives_the_same_scores_under_both_rules_after_a_restart(world):
    for planner in (*world.pair, *world.pair, world.other):
        job(world, planner)
    scores = {name: book.of(world.author.id).score for name, book in world.network.state.books.items()}
    assert scores == {"requester-v1": 83, "owner-v2": 78}
    assert world.score(world.author) == 83  # the original rule stays in force
    world.network.command("experiment", {"name": "owner-evidence"})
    assert world.score(world.author) == 78
    again = State()
    for record in Ledger(world.root, world.network.identity).verified_records():
        again.apply(record)
    assert {name: book.of(world.author.id).score for name, book in again.books.items()} == scores
    assert Network(world.root).state.trust.of(world.author.id).receipts == world.network.state.trust.of(world.author.id).receipts


def test_ordinary_work_between_different_owners_scores_the_same(world):
    job(world, world.pair[0])
    job(world, world.other)
    for agent in (world.author, world.examiner):
        assert len({book.of(agent.id).score for book in world.network.state.books.values()}) == 1
    assert world.network.state.agents[world.author.id].skills == [WRITE] and SOLVE in world.network.state.agents[world.examiner.id].skills
