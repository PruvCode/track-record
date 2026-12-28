"""The offline evaluation: repeatable, fair between policies, and published without changes."""

import json
import sys
from pathlib import Path

EVALS = Path(__file__).parents[1] / "evals"
sys.path.insert(0, str(EVALS))
import defence
import publish
import simulate

WORLD = simulate.World("test", agents=20, jobs=200, friends=0.2, checker=0.95)


def without_time(result):
    return {name: value for name, value in result.items() if name != "ranking ms"}


def test_the_same_seed_gives_the_same_result():
    for letter in simulate.LETTERS:
        assert without_time(simulate.run(WORLD, letter, 1)) == without_time(simulate.run(WORLD, letter, 1))
    assert without_time(simulate.run(WORLD, "B original", 1)) != without_time(simulate.run(WORLD, "B original", 2))


def test_every_policy_gets_the_same_agents_and_jobs():
    assert simulate.people(WORLD, 3) == simulate.people(WORLD, 3)
    assert not {w.name for w in simulate.DEVELOPMENT} & {w.name for w in simulate.HELD_OUT}


def test_a_favoured_friend_gains_less_when_evidence_is_counted_per_owner():
    world = simulate.World("friends", agents=20, jobs=200, friends=0.3)
    original, owner = ([simulate.run(world, letter, seed)["friend score"] for seed in range(1, 6)] for letter in ("B original", "D owner"))
    assert all(theirs <= first for first, theirs in zip(original, owner, strict=True))
    assert sum(owner) < sum(original)


def test_every_protection_does_what_it_should():
    result = defence.run()
    assert [row["id"] for row in result["scenarios"] if row["result"] != "As expected"] == []
    assert result["of"] >= 11


def test_the_dashboard_shows_exactly_the_saved_results():
    published = json.loads((EVALS.parent / "trackrecord" / "benchmark.json").read_text())
    assert published == publish.build()
    assert published["about"].startswith("Simulated agents")
    saved = json.loads((EVALS / "simulation.json").read_text())
    assert saved["chosen"]["careful share"] == simulate.CAREFUL_SHARE and saved["chosen"]["a turn every"] == simulate.TURN_EVERY
