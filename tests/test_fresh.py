"""Starting a fresh network from the dashboard: isolated, and safe to press at the wrong moment."""

import threading
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from trackrecord import attacks
from trackrecord.arena import Arena


@pytest.fixture
def arena(tmp_path):
    with Arena(tmp_path / "first", "recorded", attack=attacks.run, demo=True) as arena:
        yield arena


def call(arena, path, body=None):
    return httpx.request("GET" if body is None else "POST", f"{arena.url}{path}", json=body, timeout=60,
                         headers={"X-Operator-Token": arena.token})


def test_a_fresh_network_shares_nothing_and_the_old_one_is_kept(arena, tmp_path):
    old = arena.network
    call(arena, "/api/attacks/bad-work", {})
    before = call(arena, "/api/state").json()
    assert call(arena, "/api/fresh", {}).json()["kept"] == "first"
    after = call(arena, "/api/state").json()
    assert after["network"] != before["network"] and [a["score"] for a in after["agents"]] == [50, 50, 50]
    assert not after["tasks"] and not call(arena, "/api/learned").json()
    assert not any(s["tested"] for s in call(arena, "/api/report").json()["scenarios"])
    assert sum(1 for _ in old.ledger.verified_records()) >= before["records"]
    assert {a["id"] for a in before["agents"]}.isdisjoint(a["id"] for a in after["agents"])
    # The new agents really work, and the same attack behaves as it did the first time
    assert [s["after"] for s in call(arena, "/api/attacks/bad-work", {}).json()["steps"]] == [20, 20, 50]


def test_only_one_thing_runs_at_a_time(tmp_path):
    started, go_on = threading.Event(), threading.Event()

    def slow(name, _arena):
        started.set()
        go_on.wait(20)
        return {"attack": name}

    with Arena(tmp_path / "one", "recorded", attack=slow) as arena, ThreadPoolExecutor() as pool:
        running = pool.submit(call, arena, "/api/attacks/bad-work", {})
        assert started.wait(10)
        assert call(arena, "/api/state").json()["busy"] == "attack:bad-work"
        for path in ("/api/attacks/bad-work", "/api/fresh"):
            assert call(arena, path, {}).json()["code"] == "busy"
        assert call(arena, "/api/operator", {"kind": "stop", "data": {"target": "network"}}).status_code == 200  # stop always works
        go_on.set()
        assert running.result().status_code == 200
        assert call(arena, "/api/state").json()["busy"] == ""


def test_a_failed_swap_keeps_the_old_network_running(arena, monkeypatch):
    before = arena.network
    monkeypatch.setattr(Arena, "enrol", lambda self: (_ for _ in ()).throw(RuntimeError("disk full")))
    assert call(arena, "/api/fresh", {}).status_code == 503
    assert arena.network is before and call(arena, "/api/state").json()["busy"] == ""
    arena.run_goal(attacks.GOAL, timeout=60)


def test_demo_mode_is_marked_on_the_page_and_changes_nothing_else(arena):
    assert "<html data-demo " in httpx.get(arena.url).text
    state = call(arena, "/api/state").json()
    assert state["experiments"] == [] and state["model"].startswith("recorded")
    assert httpx.post(f"{arena.url}/api/fresh").status_code == 401
