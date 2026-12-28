"""Agents keep their own notes of the history, so that it can't be changed behind their backs."""

import json
import sqlite3

import pytest
from helpers import World

from trackrecord.client import DirectClient
from trackrecord.identity import Identity
from trackrecord.ledger import BrokenLedger, Ledger
from trackrecord.network import Network, Refused
from trackrecord.witness import check, folder


@pytest.fixture
def world(tmp_path):
    world = World(tmp_path)
    for name in ("planner", "author"):
        client(world, name).poll()
    return world


def client(world, name, network=None):
    return DirectClient(network or world.network, getattr(world, name), folder(world.root) / f"{name}.json")


def verify(world):
    key = world.network.identity
    return check(Ledger(world.root, key), key.public_key, folder(world.root))


def cut_last(world):
    with sqlite3.connect(world.network.ledger.db) as conn:
        newest = conn.execute("SELECT max(id) FROM events").fetchone()
        conn.execute("DELETE FROM events_fts WHERE rowid = ?", newest)
        conn.execute("DELETE FROM events WHERE id = ?", newest)


def test_untouched_history_agrees_with_every_note(world):
    world.task()  # history that nobody has signed for yet is fine
    assert set(verify(world)) == {world.planner.id, world.author.id}


def test_cutting_off_the_end_is_caught(world):
    cut_last(world)
    with pytest.raises(BrokenLedger, match="signed for 4 records, but only 3 are left"):
        verify(world)


def test_a_running_network_notices_that_its_file_was_cut(world):
    cut_last(world)
    with pytest.raises(BrokenLedger, match="only 3 are left"):
        check(world.network.ledger, world.network.identity.public_key, folder(world.root))


def test_an_agent_refuses_a_history_that_lost_what_it_saw(world):
    cut_last(world)
    restarted = Network(world.root)
    with pytest.raises(BrokenLedger, match="no longer matches"):
        client(world, "author", restarted).poll()
    restarted.command("approve", {"agent": world.author.id})  # the same length again, but not the same history
    with pytest.raises(BrokenLedger, match="no longer matches"):
        client(world, "author", restarted).poll()


def test_agents_still_sign_while_everything_is_stopped(world):
    world.network.command("stop", {"target": "network"})
    client(world, "author").poll()
    assert json.loads((folder(world.root) / "author.json").read_text())["signed"]["note"]["records"] == 5


@pytest.mark.parametrize("change", ["records", "hash", "resign"])
def test_a_changed_note_is_caught(world, change):
    path = folder(world.root) / "author.json"
    page = json.loads(path.read_text())
    if change == "resign":  # an agent can't blame the network, because it can't make the network's signature
        page["signed"]["note"]["records"] = 99
        page["witness"] = world.author.sign(page["signed"])
    else:
        page["signed"]["note"][change] = 2 if change == "records" else "0" * 64
    path.write_text(json.dumps(page))
    with pytest.raises(BrokenLedger, match="note kept by author was changed"):
        verify(world)


def test_strange_values_for_what_an_agent_saw_are_harmless(world):
    for seen in (-1, 99, True, "1", None, [1]):
        message = world.author.message("poll", {"seen": seen}, world.network.id)
        assert world.network.poll(message)["history"]["earlier"] is None


def test_strangers_get_no_statement(world):
    with pytest.raises(Refused):
        world.network.poll(Identity().message("poll", {}, world.network.id))


def test_two_requesters_who_plan_ahead_reach_75_at_most(world):
    """The remaining gap, stated as a number so that the documents can't drift from it."""
    trust = world.network.state.trust
    second = world.join("Ida", [], ["hire"])
    trust.approve(second.id, 0)
    for requester in (world.planner.id, second.id) * 20:
        trust.passed("friend", requester, 1, same_owner=False, unopposed=True)
    assert trust.of("friend").score == 75
