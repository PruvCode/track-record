"""Runs the real thing: a gateway, three agent processes and Mallory, over HTTP."""

import httpx
import pytest

from trackrecord import attacks
from trackrecord.arena import Arena
from trackrecord.ledger import Ledger


@pytest.fixture
def arena(tmp_path):
    with Arena(tmp_path, "recorded") as arena:
        yield arena
        Ledger(tmp_path, arena.network.identity)  # raises if the history was damaged


def scores(report):
    return [step["after"] for step in report["steps"]]


def test_impersonation(arena):
    report = attacks.run("impersonation", arena)
    assert scores(report) == [50, 50, 50, 50, 50, 20]
    assert all(step["victim_after"] == 67 and not step["got_through"] for step in report["steps"])


def test_fake_reviews(arena):
    report = attacks.run("fake-reviews", arena)
    assert scores(report) == [50, 50, 50, 50, 50, 67]
    assert "best match, Author" in report["steps"][2]["response"]
    assert [s["got_through"] for s in report["steps"]] == [False, False, False, False, False, True]  # a known, reported limit


def test_bad_work(arena):
    report = attacks.run("bad-work", arena)
    assert scores(report) == [20, 20, 50]
    assert report["steps"][0]["response"].startswith("Hired, then caught")
    assert report["steps"][1]["response"].startswith("Not hired")
    assert report["steps"][2]["response"].startswith("Not hired: another agent had a better track record")


def test_edited_history(arena):
    report = attacks.run("edited-history", arena)
    replies = [step["response"] for step in report["steps"]]
    assert all(part in reply for part, reply in zip(
        ("was changed after", "was not sealed by this network", "is missing", "records, but only", "is not the one that",
         "no agent's note is left"), replies, strict=True))
    assert scores(report) == [20, 20, 20, 20, 20, 50]
    assert [s["got_through"] for s in report["steps"]] == [False, False, False, False, False, True]  # a known, reported limit
    arena.run_goal(attacks.GOAL)  # the real history was never touched, so the network still works


def test_operator_pages_need_the_token(arena):
    for path in ("state", "records", "verify", "search?q=x", "worksheet/x"):
        assert httpx.get(f"{arena.url}/api/{path}").status_code == 401
    assert httpx.post(f"{arena.url}/api/operator", json={"kind": "stop", "data": {"target": "network"}}).status_code == 401
    for junk in ("{", "[" * 100_000, "x" * 200_000, '{"a": NaN}', "1" * 5000):
        assert httpx.post(f"{arena.url}/api/messages", content=junk).status_code == 403
