"""The shared website: nothing is kept on the server, and a visitor can't tamper with the network they carry."""

import json

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from trackrecord import attacks, hosted

client = TestClient(hosted.app)


class Visitor:
    room = None

    def go(self, path, body=None):
        reply = client.post("/api/room", json={"path": path, "body": body, "room": self.room}).raise_for_status().json()
        self.room = reply["room"] or self.room
        return reply

    def get(self, path, body=None):
        return json.loads(self.go(path, body)["body"])

    def command(self, kind, **data):
        return self.go("/api/operator", {"kind": kind, "data": data})

    def finish(self):
        for _ in range(40):
            state = self.get("/api/state")
            if state["tasks"][-1]["status"] != "open":
                return state["tasks"][-1]
        raise AssertionError("the job never finished")


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("ROOM_KEY", Fernet.generate_key().decode())


def test_three_agents_finish_a_job_across_separate_requests():
    visitor = Visitor()
    visitor.command("goal", text=attacks.GOAL)
    task = visitor.finish()
    assert task["status"] == "done"
    assert "Answer key" in visitor.go(f"/api/worksheet/{task['id']}")["body"]
    assert visitor.get("/api/verify")["records"] == len(visitor.get("/api/records"))


def test_the_same_attacks_are_blocked():
    visitor = Visitor()
    first = visitor.get("/api/attacks/bad-work", {})["steps"]
    assert first[0]["after"] == 20 and not any(step["got_through"] for step in first)
    assert not any(step["got_through"] for step in visitor.get("/api/attacks/impersonation", {})["steps"])


def test_stop_holds_until_a_person_resumes():
    visitor = Visitor()
    visitor.command("goal", text=attacks.GOAL)
    visitor.command("stop", target="network")
    stopped = visitor.get("/api/state")["records"]
    assert visitor.get("/api/state")["records"] == stopped
    visitor.command("resume", target="network")
    assert visitor.finish()["status"] == "done"


def test_a_job_the_recording_cannot_do_waits_for_a_person():
    visitor = Visitor()
    visitor.command("goal", text="Class 6 worksheet: 5 questions on fractions")
    assert visitor.finish()["status"] == "held"


def test_visitors_do_not_share_a_network():
    one, two = Visitor(), Visitor()
    one.command("stop", target="network")
    assert not two.get("/api/state")["network_stopped"]


def test_a_network_that_was_edited_is_refused():
    visitor = Visitor()
    visitor.go("/api/state")
    middle = len(visitor.room) // 2
    changed = visitor.room[:middle] + ("A" if visitor.room[middle] != "A" else "B") + visitor.room[middle + 1:]
    for room in (changed, "nonsense"):
        assert client.post("/api/room", json={"path": "/api/state", "room": room}).status_code == 410


def test_the_page_knows_it_is_hosted_and_only_the_api_can_be_reached():
    assert "<html data-hosted " in client.get("/").text
    for path in ("/", "/app.js", "http://example.com/api/state"):
        assert client.post("/api/room", json={"path": path}).status_code == 404


def test_explanations_and_the_report_work_without_a_server_that_remembers():
    visitor = Visitor()
    assert visitor.get("/api/attacks/bad-work") is None  # nothing has been tried yet
    steps = visitor.get("/api/attacks/bad-work", {})["steps"]
    assert visitor.get("/api/attacks/bad-work")["steps"] == steps
    [lesson] = visitor.get("/api/learned")
    assert lesson["mistake"]["worker"] == "Mallory" and lesson["uses"][0]["worker"] == "Author"
    tested = {s["name"]: s["tested"] for s in visitor.get("/api/report")["scenarios"]}
    assert tested == {name: name == "bad-work" for name in tested}
    assert "Not tested yet" in visitor.go("/api/report.html")["body"]


def test_the_deeper_views_work_on_the_shared_website_too():
    visitor = Visitor()
    visitor.get("/api/attacks/bad-work", {})
    agents = visitor.get("/api/state")["agents"]
    author = next(agent["id"] for agent in agents if agent["name"] == "Author")
    assert visitor.get(f"/api/passport/{author}")["overall"]["passed"] >= 1
    assert set(visitor.get(f"/api/credential/{author}")) == {"credential", "signature"}
    assert visitor.get("/api/network-view")["lessons"]["lessons"]
    assert visitor.get("/api/benchmark")["about"].startswith("Simulated")
