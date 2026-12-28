import dataclasses
import time
from datetime import UTC, datetime, timedelta

import pytest
from helpers import World

from trackrecord.checker import SHOW_WORKING
from trackrecord.identity import Identity
from trackrecord.network import SOLVE, WRITE, Network, Refused


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def refused(code):
    return pytest.raises(Refused, check=lambda error: error.code == code)


# Teamwork

def test_a_whole_job(world):
    task = world.task()
    world.write(task)
    assert world.score(world.author) == 50  # correct arithmetic alone is not enough
    world.solve(task)
    world.send(world.planner, "publish", task=task)
    assert world.network.state.tasks[task].status == "done"
    assert (world.score(world.author), world.score(world.examiner)) == (67, 67)


def test_restarting_rebuilds_exactly_the_same_state(world):
    task = world.task()
    world.write(task)
    world.solve(task)
    world.write(world.task(), wrong=True)
    world.network.command("stop", {"target": world.author.id})
    rebuilt = Network(world.root).state

    def picture(state):
        return ([dataclasses.asdict(x) for x in (*state.agents.values(), *state.tasks.values())],
                {a: (state.trust.of(a).score, state.trust.of(a).receipts) for a in state.agents}, set(state.stops))
    assert picture(rebuilt) == picture(world.network.state)


def test_the_solver_never_sees_the_answers(world):
    task = world.task()
    world.write(task)
    world.hire(task, SOLVE, world.examiner, accept=False)
    job = world.poll(world.examiner)["jobs"][0]
    assert all(isinstance(q, str) for q in job["questions"])
    assert "answer" not in str(job["questions"]) and "expression" not in str(job)


def test_disagreement_penalises_nobody_until_a_person_decides(world):
    task = world.task()
    world.write(task)
    world.solve(task, answers=(2, 8, 99))
    assert world.network.state.tasks[task].status == "open"
    world.solve(task, answers=(2, 8, 99))
    assert world.network.state.tasks[task].status == "held"
    assert (world.score(world.author), world.score(world.examiner)) == (50, 50)
    world.network.command("ruling", {"task": task, "fault": "solver"})
    assert (world.score(world.author), world.score(world.examiner)) == (67, 20)
    world.send(world.planner, "publish", task=task)


# Discovery

def test_memory_changes_who_is_hired(world):
    mallory = world.join("Mallory", [WRITE], ["write"], about="Mallory: percentages worksheet answer key maths")
    query = {"skill": WRITE, "query": "percentages worksheet answer key maths"}
    task = world.task()
    assert world.send(world.planner, "need", task=task, **query)["ranked"][0]["agent"] == mallory.id
    world.write(task, worker=mallory, wrong=True)
    found = world.send(world.planner, "need", task=world.task(), **query)
    assert [entry["agent"] for entry in found["ranked"]] == [world.author.id]
    assert "score 20 is below 40" in found["skipped"][0]["reason"]


def test_one_proven_job_beats_a_perfect_profile(world):
    task = world.task()
    world.write(task)
    world.solve(task)
    world.join("Newcomer", [WRITE], ["write"], about="zebra quartz")
    found = world.send(world.planner, "need", task=world.task(), skill=WRITE, query="zebra quartz")
    assert found["ranked"][0]["agent"] == world.author.id


def test_the_writer_cannot_check_its_own_work(world):
    owner = Identity()
    writer = world.join("Both", [WRITE, SOLVE], ["write", "examine"], owner=owner)
    sibling = world.join("Sibling", [SOLVE], ["examine"], owner=owner)
    task = world.task()
    world.write(task, worker=writer)
    for agent in (writer, sibling):
        with refused("not-eligible"):
            world.hire(task, SOLVE, agent)


def test_a_requester_cannot_steer_a_job_to_a_friend(world):
    task = world.task()
    world.write(task)
    world.solve(task)
    friend = world.join("Friend", [WRITE], ["write"], about="exactly these words")
    task = world.task()
    with refused("not-allowed"):  # no search yet
        world.send(world.planner, "offer", task=task, skill=WRITE, worker=friend.id)
    world.send(world.planner, "need", task=task, skill=WRITE, query="exactly these words")
    with refused("not-best"):
        world.send(world.planner, "offer", task=task, skill=WRITE, worker=friend.id)


# Permissions and contracts

def test_agents_are_held_to_their_permissions(world):
    unskilled = world.join("Unskilled", [WRITE], [])
    task = world.task()
    with refused("not-allowed"):
        world.send(world.author, "goal", text="Do my work")
    with refused("not-eligible"):
        world.hire(task, WRITE, unskilled)
    with refused("not-allowed"):
        world.send(world.author, "offer", task=task, skill=WRITE, worker=world.author.id)
    with refused("not-allowed"):
        world.send(world.author, "stop", target="network")
    with refused("not-allowed"):
        world.send(world.author, "verdict", contract=1, result="passed")


def test_no_work_without_an_accepted_contract(world):
    contract = world.hire(world.task(), WRITE, world.author, accept=False)
    with refused("not-allowed"):
        world.send(world.author, "delivery", contract=contract, output=[], made_by="x")
    with refused("wrong-terms"):
        world.send(world.author, "accept", contract=contract, terms_digest="something else")
    with refused("not-allowed"):
        world.send(world.examiner, "accept", contract=contract, terms_digest="x")


def test_late_work_is_refused(world, monkeypatch):
    contract = world.hire(world.task(), WRITE, world.author)
    monkeypatch.setattr("trackrecord.network.CONTRACT_TIME", timedelta(0))
    with refused("not-allowed"):
        world.send(world.author, "delivery", contract=contract, output=[], made_by="x")
    assert world.network.state.contracts[contract].status == "expired"
    assert world.score(world.author) == 40  # a proven no-show


def test_ignoring_an_offer_or_being_stopped_is_not_a_no_show(world, monkeypatch):
    world.hire(world.task(), WRITE, world.author, accept=False)
    monkeypatch.setattr("trackrecord.network.CONTRACT_TIME", timedelta(0))
    world.poll(world.author)
    assert world.score(world.author) == 50
    monkeypatch.undo()
    contract = world.hire(world.task(), WRITE, world.author)
    world.network.command("stop", {"target": "network"})
    monkeypatch.setattr("trackrecord.network.CONTRACT_TIME", timedelta(seconds=0.2))
    time.sleep(0.25)
    world.network.command("resume", {"target": "network"})
    world.poll(world.author)
    assert world.network.state.contracts[contract].status == "accepted"  # the deadline restarted


# Human control

@pytest.mark.parametrize("target", ["agent", "task", "network"])
def test_stop_blocks_work_already_in_progress(world, target):
    task = world.task()
    contract = world.hire(task, WRITE, world.author)
    world.network.command("stop", {"target": {"agent": world.author.id, "task": task, "network": "network"}[target]})
    with refused("stopped"):
        world.send(world.author, "delivery", contract=contract, output=[], made_by="x")
    assert world.network.state.contracts[contract].output is None


def test_resume_and_remove(world):
    world.network.command("stop", {"target": world.author.id})
    assert world.poll(world.author)["stopped"]
    world.network.command("resume", {"target": world.author.id})
    world.write(world.task())
    world.network.command("remove", {"agent": world.author.id})
    with refused("stopped"):
        world.send(world.author, "rating", about=world.planner.id, stars=5, comment="hi")


def test_a_task_nobody_can_do_can_be_reopened(world):
    task = world.task()
    world.network.command("stop", {"target": world.author.id})
    world.send(world.planner, "need", task=task, skill=WRITE, query="maths")
    assert world.network.state.tasks[task].status == "held"
    world.network.command("resume", {"target": world.author.id})
    world.network.command("resume", {"target": task})
    world.write(task)


# Bonus: shared lessons

def test_one_agents_failure_changes_another_agents_contract(world):
    mallory = world.join("Mallory", [WRITE], ["write"])
    world.write(world.task(), worker=mallory, wrong=True)
    contract = world.hire(world.task(), WRITE, world.author)
    terms = world.network.state.contracts[contract].terms
    assert SHOW_WORKING in terms["checks"] and len(terms["lessons"]) == 1


def test_every_verdict_links_back_to_the_work(world):
    task = world.task()
    world.write(task, wrong=True)
    records = {r.seq: r for r in world.network.ledger.verified_records()}
    verdict = next(r for r in records.values() if r.kind == "verdict")
    delivery = records[verdict.because[0]]
    assert (delivery.kind, records[delivery.because[0]].kind) == ("delivery", "contract")


# Messages

def test_only_provable_impersonation_is_penalised(world):
    data = {"about": world.author.id, "stars": 5, "comment": "x"}
    for sender in (Identity(), world.author):
        with refused("impersonation"):
            world.network.submit(sender.message("rating", data, world.network.id, claim=world.examiner.id))
    assert (world.score(world.author), world.score(world.examiner)) == (20, 50)


def test_nobody_can_be_framed_with_a_broken_signature(world):
    message = world.author.message("rating", {}, world.network.id, claim=world.examiner.id)
    message["body"]["data"] = {"changed": True}
    with refused("bad-signature"):
        world.network.submit(message)
    assert world.score(world.author) == 50


def test_repeats_old_messages_and_other_networks(world):
    message = world.author.message("rating", {"about": world.planner.id, "stars": 5, "comment": "x"}, world.network.id)
    world.network.submit(message)
    for repeat in (message, {**message, "by": message["by"].upper()}, {**message, "sig": message["sig"].upper()}):
        with refused("replay"):
            world.network.submit(repeat)
    with refused("wrong-network"):
        world.network.submit(world.author.message("rating", {}, "ag_other"))
    old = world.author.message("rating", {}, world.network.id)
    old["body"]["at"] = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    with refused("stale"):
        world.network.submit({**old, "sig": world.author.sign(old["body"])})


def test_profile_rules(world):
    for name in ("author", "Network", "Exam\u0456ner", "<b>x</b>"):
        with pytest.raises(Refused):
            world.join(name, [], [])
    thief = Identity()
    with refused("bad-owner"):
        world.send(thief, "profile", name="Thief", owner="Ben", skills=[], permissions=[], about="x",
                   owner_key=world.author.public_key, owner_signature=thief.sign({}))


@pytest.mark.parametrize("junk", [
    None, [], "x", {}, {"body": 1, "by": 2, "sig": 3}, {"body": {}, "by": "zz", "sig": ""},
])
def test_junk_is_refused_not_crashed_on(world, junk):
    with refused("malformed"):
        world.network.submit(junk)


@pytest.mark.parametrize("value", [None, [], {}, "x", -1, 10**30, True, 1.5])
def test_every_field_survives_junk_values(world, value):
    task = world.task()
    contract = world.hire(task, WRITE, world.author)
    fields = {"plan": ["task", "spec"], "need": ["task", "skill", "query"], "offer": ["task", "skill", "worker"],
              "accept": ["contract", "terms_digest"], "decline": ["contract", "reason"],
              "rating": ["about", "stars", "comment"], "publish": ["task"], "give_up": ["task", "reason"],
              "delivery": ["contract", "output", "made_by"], "goal": ["text"]}
    good = {"task": task, "contract": contract}
    for kind, names in fields.items():
        for name in names:
            sender = world.author if kind in ("accept", "decline", "delivery") else world.planner
            data = {n: good.get(n, "x") for n in names} | {name: value}
            try:
                world.send(sender, kind, **data)
            except Refused:
                pass
    for kind in ("goal", "approve", "stop", "resume", "remove", "ruling"):
        with pytest.raises(Refused):
            world.network.command(kind, {n: value for n in ("text", "agent", "target", "task", "fault")}
                                  if value != "x" else {})
    Network(world.root)  # the history is still valid


def test_unopposed_work_is_marked_only_when_a_proven_agent_is_away(world):
    """On a brand-new network nobody is proven, so first jobs count. That is also how one insider can still help."""
    task = world.task()
    world.write(task)
    world.solve(task)
    assert world.score(world.author) == 67
    newcomer = world.join("Newcomer", [WRITE], ["write"])
    world.network.command("stop", {"target": world.author.id})
    contract = world.hire(world.task(), WRITE, newcomer)
    contracts = world.network.state.contracts
    assert contracts[contract].unopposed and not next(iter(contracts.values())).unopposed
