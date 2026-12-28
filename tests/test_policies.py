"""Hiring under different rules, newcomers' turns, and comparing them offline."""

import pytest
from helpers import World
from test_experiments import trial

from trackrecord.discovery import CAREFUL_SHARE, MATCH_SHARE, POLICIES, TRIAL_POINTS, TRUST_SHARE, compare, next_trial
from trackrecord.domains import DOMAINS, RECONCILE
from trackrecord.estimate import careful_score
from trackrecord.identity import Identity
from trackrecord.network import PLAN, SOLVE, WRITE, Network, Refused


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def finish(world, writer=None):
    task = world.task()
    world.write(task, worker=writer)
    world.solve(task)
    return task


def search(world, skill=WRITE):
    return world.send(world.planner, "need", task=world.task(), skill=skill, query="maths")


def test_the_original_rules_are_the_default_and_their_records_did_not_change(world):
    finish(world)
    record = next(r for r in world.network.ledger.verified_records() if r.kind == "discovery")
    assert set(record.data) == {"skill", "ranked", "skipped"}
    assert set(record.data["ranked"][0]) == {"agent", "name", "score", "match", "total"}


def test_replaying_every_search_gives_exactly_the_saved_ranking(world):
    world.join("Second", [WRITE], ["write"], about="Perfect maths writer")
    for n in range(4):
        finish(world)
        if n == 1:
            world.network.command("experiment", {"name": "careful-ranking"})
    records = list(world.network.ledger.verified_records())
    searches = [r for r in records if r.kind == "discovery"]
    assert len(searches) == 8
    for record in searches:
        found = compare(records, record.seq)
        [used] = [row for row in found["policies"] if row["in_force"]]
        assert (used["ranked"], used["skipped"]) == (record.data["ranked"], record.data["skipped"])
        assert used["name"] == record.data.get("policy", "original")


def test_a_comparison_ignores_everything_that_happened_later(world):
    finish(world)
    seq = next(r.seq for r in world.network.ledger.verified_records() if r.kind == "discovery")
    before = compare(world.network.ledger.verified_records(), seq)
    finish(world)
    assert compare(world.network.ledger.verified_records(), seq) == before
    with pytest.raises(ValueError):
        compare(world.network.ledger.verified_records(), 1)


def test_a_profile_can_win_only_when_nothing_else_counts(world):
    world.join("Talker", [WRITE], ["write"], about="maths maths maths")
    world.network.state.agents[world.author.id].about = "quiet"
    finish(world)
    search(world)
    records = list(world.network.ledger.verified_records())
    first = {row["name"]: row["ranked"][0]["name"] for row in compare(records, records[-1].seq)["policies"]}
    assert first["original"] == first["combined"] == "Author"


def test_one_proven_job_beats_any_newcomer_under_every_policy_that_counts_work():
    newcomer = TRUST_SHARE * careful_score(0, 0, CAREFUL_SHARE) + MATCH_SHARE * 100 + TRIAL_POINTS
    assert newcomer < TRUST_SHARE * careful_score(1, 0, CAREFUL_SHARE)
    assert sum(policy.profile_only for policy in POLICIES.values()) == 1


def test_experiments_choose_the_policy(world):
    for name in ("owner-evidence", "skill-scores", "careful-ranking"):
        world.network.command("experiment", {"name": name})
    search(world)
    record = list(world.network.ledger.verified_records())[-1]
    assert record.data["policy"] == "combined" and "basis" in record.data["ranked"][0]


# Newcomers

def test_a_newcomer_gets_a_turn_only_after_a_trial_and_not_more_often_than_chosen(world):
    world.network.command("experiment", {"name": "trials"})
    world.network.command("experiment", {"name": "newcomer-turns", "every": 3})
    new, untested = world.join("New", [WRITE], ["write"]), world.join("Untested", [WRITE], ["write"])
    finish(world)  # Author has a record, so only a turn can put a newcomer first
    assert trial(world, new)["status"] == "passed"
    hired = []
    for _ in range(5):
        first = search(world)["ranked"][0]
        worker = next(a for a in (world.author, new, untested) if a.id == first["agent"])
        finish(world, worker)
        hired.append(first["name"])
    assert hired == ["Author", "New", "Author", "Author", "New"]
    assert "a second requester must agree" in world.network.state.trust.of(new.id).receipts[-1]["reason"]
    assert world.score(new) == 50  # a turn can't be used by one requester to lift a friend


def test_extra_profiles_bring_an_owner_no_extra_chances(world):
    world.network.command("experiment", {"name": "trials", "per_owner": 2})
    greedy = Identity()
    many = [world.join(f"Greedy {n}", [WRITE], ["write"], owner=greedy) for n in range(4)]
    single = world.join("Single", [WRITE], ["write"])
    order = []
    while (found := next_trial(world.network.state)):
        agent = next(a for a in (world.author, *many, single) if a.id == found[0])
        trial(world, agent)
        order.append(world.network.state.agents[agent.id].name)
    assert order == ["Author", "Greedy 0", "Single", "Greedy 1"]
    with pytest.raises(Refused, match="share of trial jobs"):
        world.network.command("trial", {"agent": many[2].id})
    assert next_trial(Network(world.root).state) is None


def test_settings_have_limits(world):
    for data in ({"name": "trials", "per_owner": 0}, {"name": "trials", "per_owner": True}, {"name": "tables", "every": 5}):
        with pytest.raises(Refused, match="setting"):
            world.network.command("experiment", data)


# Kinds of work

def test_a_third_kind_of_work_uses_the_same_network(world):
    with pytest.raises(Refused, match="experiment is off"):
        world.network.command("goal", {"text": "Compare", "table": "fee-payments"})
    world.network.command("experiment", {"name": "reconcile"})
    clerk = world.join("Matcher", [RECONCILE], ["write"])

    def job(output):
        task = world.network.command("goal", {"text": "Compare", "table": "fee-payments"})["task"]
        world.send(world.planner, "plan", task=task, spec={"table": "fee-payments"})
        contract = world.hire(task, RECONCILE, clerk)
        return task, world.send(clerk, "delivery", contract=contract, output=output, made_by="script")

    task, reply = job([{"missing": [102], "unexpected": [109], "different": [103]}])
    assert reply["status"] == "passed" and world.score(clerk) == 67
    world.send(world.planner, "publish", task=task)
    assert world.network.state.tasks[task].status == "done"
    assert job([{"missing": [], "unexpected": [109], "different": [103]}])[1]["status"] == "failed"
    assert job_is_refused(world, clerk)


def job_is_refused(world, clerk):
    task = world.network.command("goal", {"text": "Compare", "table": "fee-payments"})["task"]
    world.send(world.planner, "plan", task=task, spec={"table": "fee-payments"})
    return not world.send(world.planner, "need", task=task, skill=RECONCILE, query="x")["ranked"]


def test_every_domain_is_complete():
    for domain in DOMAINS.values():
        assert domain.label and domain.category and domain.permission and domain.verified_by
        assert domain.trial is None or domain.problems
    names = [alias for domain in DOMAINS.values() for alias in domain.aliases]
    assert len(names) == len(set(names)) and not set(names) & DOMAINS.keys()
    for domain in DOMAINS.values():
        if domain.problems and domain.trial:
            for nonsense in (None, [], {}, [{}], [None], ["x"], [{"steps": 1, "rows": 2}]):
                assert domain.problems(nonsense, {**domain.trial(), "checks": []})
    assert {PLAN, SOLVE} <= DOMAINS.keys()


def test_it_says_what_would_have_changed_the_choice(world):
    rival = world.join("Rival", [WRITE], ["write"])
    task = world.task()
    world.write(task)
    world.solve(task)
    task = world.task()
    found = world.send(world.planner, "need", task=task, skill=WRITE, query="maths questions")
    seq = next(r.seq for r in reversed(list(world.network.ledger.verified_records())) if r.kind == "discovery")
    needed = compare(world.network.ledger.verified_records(), seq)["needed"]
    assert found["ranked"][0]["name"] == "Author" and rival.id != found["ranked"][0]["agent"]
    one = next(row for row in needed if row["name"] == "Rival")
    assert one["now"] == 50 and 50 < one["trust"] <= 100
