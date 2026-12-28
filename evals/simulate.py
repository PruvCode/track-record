"""Compares hiring rules on SIMULATED agents. Nothing here touches a real network, and no result describes real users.

The scores, ranges and points come from the same code the live network uses (trust.py, discovery.py). Only the agents,
the jobs and the checks are made up, from a seed. Every policy gets exactly the same agents, jobs and luck.

  development worlds  used to choose two numbers: how careful the careful score is, and how often newcomers get a turn
  held-out worlds     different situations and seeds, run once those numbers were fixed

Run: uv run python evals/simulate.py [--tune] [--save]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import random
import statistics
import time
import tracemalloc
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path

from trackrecord import discovery
from trackrecord.discovery import CAREFUL_SHARE, POLICIES, TRIAL_POINTS, TURN_EVERY, Policy
from trackrecord.estimate import careful_score
from trackrecord.trust import FAIL_WEIGHT, HIRING_SCORE, PASS_WEIGHTS, TrustBook

HERE = Path(__file__).parent
SKILLS = ("write", "solve", "table", "reconcile")
MAX_OFFERS = 5  # as in network.py
CLOSE = 0.05  # a choice is right when nobody free was more than this much better


@dataclass(frozen=True)
class World:
    """One made-up situation."""

    name: str
    agents: int = 50
    jobs: int = 0  # 0 means twenty for each agent, and at least 400
    owners_share: float = 0.7  # registered owners for each agent
    skills_each: int = 2
    linked: float = 0.5  # how far being good at one skill goes with being good at another
    late: float = 0.2  # share of agents that join during the run
    free: float = 0.8  # chance that an agent is available
    checker: float = 1.0  # chance that the check gives the right verdict
    person: float = 1.0  # chance that a person is there when five offers failed
    friends: float = 0.0  # share of jobs posted by one owner's several requesters, who favour one worker of a friend
    drift: float = 0.0  # share of agents whose ability changes halfway
    good: float = 0.7  # share of agents that are mostly reliable


DEVELOPMENT = (World("ordinary"), World("imperfect checks", checker=0.93), World("few newcomers", late=0.1, free=0.6))
HELD_OUT = (
    World("specialists", linked=0.0, skills_each=3, good=0.5),
    World("many newcomers", late=0.5),
    World("one busy owner", friends=0.35, owners_share=0.4),
    World("hardly anyone free", free=0.35, checker=0.97),
    World("abilities change", drift=0.4),
)
LETTERS = {"A profile": "profile", "B original": "original", "C skill": "skill", "D owner": "owner", "E careful": "careful",
           "F combined": "combined", "G combined + newcomers": "combined", "H original, bounded": "original",
           "I combined, bounded": "combined"}


class BoundedBook(TrustBook):
    """A candidate that exists only here. In the original rules one requester can add at most 1.5 good points but any number
    of bad ones, so after enough jobs even an agent that is right 95% of the time can't be hired. Here each source has a
    limit in both directions, split by how its jobs went. A single failure still costs the full 3."""

    def _settle(self, agent: str, requester: str, skill: str, passed: bool) -> None:
        standing, source = self.of(agent), self._source(requester)
        for tally in (standing, standing.skills[skill]):
            seen = tally.__dict__.setdefault("seen", defaultdict(lambda: [0, 0, 0.0, 0.0]))[source]
            seen[0 if passed else 1] += 1
            right, wrong = seen[0], FAIL_WEIGHT * seen[1]
            share = right / (right + wrong)
            good, bad = sum(PASS_WEIGHTS[:right]) * share, FAIL_WEIGHT * (1 - share)
            tally.good, tally.bad = tally.good + good - seen[2], tally.bad + bad - seen[3]
            seen[2:] = good, bad

    def passed(self, agent, requester, record, *, same_owner, unopposed=False, skill=""):
        self._settle(agent, requester, skill, True)

    def failed(self, agent, requester, record, *, skill=""):
        self._settle(agent, requester, skill, False)


@dataclass
class Maker:
    """A simulated agent."""

    id: int
    owner: int
    ability: dict[str, float]
    later: dict[str, float]
    match: float  # how well its profile fits, which has nothing to do with its ability
    joins: int


def people(world: World, seed: int) -> tuple[list[Maker], list[dict]]:
    """Agents and jobs. Every random number that a policy could influence is drawn here first, so all share it."""
    luck, jobs = random.Random(f"{world.name}/{world.agents}/{seed}"), world.jobs or max(400, 20 * world.agents)
    owners, makers = max(2, round(world.agents * world.owners_share)), []
    for n in range(world.agents):
        level = (18, 2) if luck.random() < world.good else (2, 2)  # most are right about 90% of the time, the rest about half
        general, ability = luck.betavariate(*level), {}
        chosen = [SKILLS[n % len(SKILLS)], *luck.sample(SKILLS, world.skills_each)][:world.skills_each]
        for skill in dict.fromkeys(chosen):
            ability[skill] = world.linked * general + (1 - world.linked) * luck.betavariate(*level)
        later = {s: luck.betavariate(2, 2) for s in ability} if luck.random() < world.drift else ability
        makers.append(Maker(n, luck.randrange(owners), ability, later, luck.random(),
                            luck.randrange(jobs // 10, jobs * 3 // 4) if luck.random() < world.late else 0))
    work = [{"skill": luck.choice(SKILLS), "friend": luck.random() < world.friends, "requester": luck.randrange(12), "seed": luck.random()}
            for _ in range(jobs)]
    return makers, work


def run(world: World, letter: str, seed: int, *, share: float = CAREFUL_SHARE, every: int = TURN_EVERY,
        policy: Policy | None = None, half_life: int = 0) -> dict:
    """One policy in one world. Requesters are trusted from the start, as after a person's approval."""
    policy = policy or POLICIES[LETTERS[letter]]
    turns, makers, work = letter.startswith("G"), *people(world, seed)
    # Twelve requesters with an owner each, and four more who all belong to owner "busy" and favour one worker
    owner = {f"r{n}": f"r{n}" for n in range(12)} | {f"f{n}": "busy" for n in range(4)} | {m.id: f"o{m.owner}" for m in makers}
    book = (BoundedBook if "bounded" in letter else TrustBook)(owner.get if policy.owners else None)
    for requester in owner:
        if isinstance(requester, str):
            book.approve(requester, 0)
    friend = min(makers, key=lambda m: (m.joins, statistics.mean(m.ability.values()))).id
    bases: dict[tuple, float] = {}
    by_skill = {skill: [m for m in makers if skill in m.ability] for skill in SKILLS}
    count, delivered, first_job, waits, took, lucky = Counter(), Counter(), {}, [], [], Counter()
    trials_given, trials_passed, trial_owner, last_turn = set(), set(), Counter(), dict.fromkeys(SKILLS, 0)
    predictions, recent = [], defaultdict(list)

    def basis(maker: Maker, skill: str) -> float:
        key = maker.id, skill if policy.skills else ""
        if key not in bases:
            standing = book.of(maker.id)
            if policy.careful:
                good, bad = standing.totals(skill if policy.skills else None)
                bases[key] = careful_score(good, bad, share)
            else:
                bases[key] = policy.basis(standing, skill)
        return bases[key]

    for now, job in enumerate(work):
        skill, luck = job["skill"], random.Random(job["seed"])
        chance = {m.id: (luck.random() < world.free, luck.random(), luck.random()) for m in by_skill[skill]}
        ability = {m.id: (m.later if now * 2 >= len(work) else m.ability)[skill] for m in by_skill[skill]}
        here = [m for m in by_skill[skill] if m.joins <= now and chance[m.id][0]]
        requester = f"f{job['requester'] % 4}" if job["friend"] else f"r{job['requester']}"
        if job["friend"]:  # an owner's own agents hand one friend work that is always called good
            count["friend jobs"] += 1
            if friend in chance and friend in [m.id for m in here]:
                book.passed(friend, requester, now, same_owner=False, skill=skill)
                _drop(bases, friend)
            continue
        if turns:  # one trial at a time, owners with the fewest first
            waiting = [m for m in makers if m.joins <= now and m.id not in trials_given and trial_owner[m.owner] < 2
                       and not book.of(m.id).good and not book.of(m.id).bad]
            if waiting and now % 2 == 0:
                newest = min(waiting, key=lambda m: (trial_owner[m.owner], m.joins, m.id))
                trials_given.add(newest.id)
                trial_owner[newest.owner] += 1
                count["trials"] += 1
                if random.Random(f"{seed}/{newest.id}").random() < statistics.mean(newest.ability.values()):
                    trials_passed.add(newest.id)
        began = time.perf_counter()
        standings = {m.id: book.of(m.id) for m in here}
        order = []
        for m in here:
            if policy.profile_only or policy.score(standings[m.id], skill) >= HIRING_SCORE:
                extra = TRIAL_POINTS if m.id in trials_passed and not standings[m.id].good else 0
                worth = basis(m, skill)
                if half_life:
                    seen = recent[m.id]
                    weights = [(0.5 ** ((now - when) / half_life), ok) for when, ok in seen]
                    total = sum(w for w, _ in weights)
                    worth = 100 * (1 + sum(w for w, ok in weights if ok)) / (2 + total + 2 * sum(w for w, ok in weights if not ok))
                order.append((-policy.points(worth, m.match) - extra, m.id, m))
        order.sort(key=lambda one: one[:2])
        if turns and now - last_turn[skill] >= every * len(SKILLS):
            ready = [one for one in order if one[1] in trials_passed and not standings[one[1]].good]
            if ready:
                chosen = min(ready, key=lambda one: (lucky[one[2].owner], one[0]))
                order.remove(chosen)
                order.insert(0, chosen)
                lucky[chosen[2].owner] += 1
                last_turn[skill] = now
                count["turns"] += 1
        took.append(time.perf_counter() - began)
        count["jobs"] += 1
        if not order:
            count["nobody"] += 1
            continue
        best = max(ability[m.id] for m in here)
        for offer, (_points, chosen, m) in enumerate(order[:MAX_OFFERS]):
            good = chance[chosen][1] < ability[chosen]
            accepted = good if chance[chosen][2] < world.checker else not good
            if offer == 0:
                count["chosen right"] += best - ability[chosen] <= CLOSE
                count["regret"] += best - ability[chosen]
                count["first try"] += good
                predictions.append((standings[chosen].score / 100, good))
            count["deliveries"] += 1
            count["accepted wrong"] += accepted and not good
            count["wrong"] += not good
            count["refused right"] += good and not accepted
            count["right"] += good
            delivered[chosen] += 1
            if chosen not in first_job:
                first_job[chosen] = now
                if m.joins:
                    waits.append(now - m.joins)
            recent[chosen].append((now, accepted))
            (book.passed if accepted else book.failed)(chosen, requester, now, skill=skill, **({"same_owner": False} if accepted else {}))
            _drop(bases, chosen)
            if accepted:
                count["done"] += 1
                count["done well"] += good
                break
        else:
            count["asked a person"] += 1
            count["unsettled"] += luck.random() >= world.person
    newcomers = [m for m in makers if m.joins]
    honest_new = [m for m in newcomers if statistics.mean(m.ability.values()) >= 0.6]
    jobs_done, asked = sum(delivered.values()), count["jobs"]
    return {
        "right choice": count["chosen right"] / asked, "first try good": count["first try"] / asked, "regret": count["regret"] / asked,
        "finished": count["done"] / asked, "finished well": count["done well"] / asked,
        "wrong work accepted": count["accepted wrong"] / max(1, count["wrong"]), "right work refused": count["refused right"] / max(1, count["right"]),
        "asked a person": count["asked a person"] / asked, "unsettled": count["unsettled"] / asked, "nobody free": count["nobody"] / asked,
        "inequality": _gini([delivered[m.id] for m in makers]),
        "good newcomers hired": sum(m.id in first_job for m in honest_new) / len(honest_new) if honest_new else None,
        "jobs until first hire": statistics.median(waits) if waits else None,
        "agreement with ability": _agreement([(book.of(m.id).score, statistics.mean((m.later if world.drift else m.ability).values()))
                                              for m in makers if delivered[m.id] >= 3]),
        "brier": statistics.mean((p - ok) ** 2 for p, ok in predictions) if predictions else None,
        "trials": count["trials"], "trials passed": len(trials_passed), "turns": count["turns"],
        "wrongly qualified": sum(statistics.mean(m.ability.values()) < 0.5 for m in makers if m.id in trials_passed) / max(1, len(trials_passed)),
        "ranking ms": 1000 * statistics.median(took), "deliveries": jobs_done, "friend score": book.of(friend).score,
    }


def _drop(bases: dict, agent: int) -> None:
    for skill in ("", *SKILLS):
        bases.pop((agent, skill), None)


def _gini(values: list[int]) -> float:
    values, total = sorted(values), sum(values)
    return sum((2 * n - len(values) - 1) * v for n, v in enumerate(values, 1)) / (len(values) * total) if total else 0


def _agreement(pairs: list[tuple[float, float]]) -> float | None:
    """Spearman's rank correlation between scores and real ability."""
    def ranks(values: list[float]) -> list[float]:
        places = defaultdict(list)
        for place, n in enumerate(sorted(range(len(values)), key=values.__getitem__)):
            places[values[n]].append(place)
        return [statistics.mean(places[v]) for v in values]

    if len(pairs) < 3:
        return None
    first, second = (ranks([pair[side] for pair in pairs]) for side in (0, 1))
    return statistics.correlation(first, second) if len(set(first)) > 1 and len(set(second)) > 1 else None


# Many runs

def _one(task: tuple) -> tuple:
    key, world, letter, seed, options = task
    return key, seed, run(world, letter, seed, **options)


def many(tasks: list[tuple]) -> dict:
    """``tasks`` holds (key, world, letter, seed, options). Returns key -> seed -> result."""
    found: dict = defaultdict(dict)
    tasks = sorted(tasks, key=lambda t: -t[1].agents)
    with ProcessPoolExecutor(min(8, os.cpu_count() or 2)) as pool:
        for key, seed, result in pool.map(_one, tasks, chunksize=1):
            found[key][seed] = result
    return found


def middle(values: list[float]) -> dict | None:
    """Mean and a 95% range for it, over independent seeds."""
    values = [v for v in values if v is not None]
    if not values:
        return None
    spread = statistics.stdev(values) if len(values) > 1 else 0
    return {"mean": round(statistics.mean(values), 4), "sd": round(spread, 4), "half": round(1.96 * spread / len(values) ** 0.5, 4), "n": len(values)}


def difference(runs: dict, base: dict, measure: str) -> dict | None:
    """The same seeds under two policies, compared pair by pair."""
    pairs = [(runs[s][measure], base[s][measure]) for s in runs if runs[s][measure] is not None and base[s][measure] is not None]
    found = middle([a - b for a, b in pairs])
    return found and {**found, "clear": abs(found["mean"]) > found["half"]}


def tune(seeds: int) -> dict:
    """Choose two numbers on the development worlds only."""
    shares, everies = (0.05, 0.1, 0.25, 0.4), (5, 10, 20)
    result: dict = {"share": {}, "every": {}}
    for name, options in (("share", [{"share": v} for v in shares]), ("every", [{"every": v} for v in everies])):
        letter = "F combined" if name == "share" else "G combined + newcomers"
        found = many([((o[name], w.name), w, letter, s, o) for o in options for w in DEVELOPMENT for s in range(seeds)])
        for o in options:
            rows = [r for (value, _w), runs in found.items() if value == o[name] for r in runs.values()]
            result[name][str(o[name])] = {m: middle([r[m] for r in rows]) for m in ("first try good", "good newcomers hired", "inequality")}
    return result


def evaluate(seeds: int) -> dict:
    tasks = [((w.name, letter), w, letter, 1000 + s, {}) for w in HELD_OUT for letter in LETTERS for s in range(seeds)]
    sizes = [(10, seeds), (100, 10), (500, 4), (1000, 3)]
    tasks += [(("size", n, letter), replace(HELD_OUT[0], name=f"size {n}", agents=n, jobs=max(400, 10 * n)), letter, 2000 + s, {})
              for n, many_seeds in sizes for letter in LETTERS for s in range(many_seeds)]
    # Does recent work predict better than lifetime work? Same rules, with older work fading
    tasks += [(("fade", w.name, life), w, "B original", 1000 + s, {"half_life": life})
              for w in (HELD_OUT[4], HELD_OUT[1]) for life in (0, 100, 300, 1000) for s in range(seeds)]
    found, result = many(tasks), {"worlds": {}, "sizes": {}, "fading": {}}
    measures = [m for m in next(iter(found[HELD_OUT[0].name, "B original"].values())) if m != "ranking ms"]
    for w in HELD_OUT:
        base = found[w.name, "B original"]
        result["worlds"][w.name] = {letter: {
            "measures": {m: middle([r[m] for r in found[w.name, letter].values()]) for m in measures},
            "against original": {m: difference(found[w.name, letter], base, m) for m in
                                 ("first try good", "right choice", "finished well", "good newcomers hired", "inequality", "jobs until first hire")}}
            for letter in LETTERS}
    overall = {}
    for letter in LETTERS:  # each seed counts once in each world
        runs = {(w.name, s): r for w in HELD_OUT for s, r in found[w.name, letter].items()}
        base = {(w.name, s): r for w in HELD_OUT for s, r in found[w.name, "B original"].items()}
        overall[letter] = {"measures": {m: middle([r[m] for r in runs.values()]) for m in measures},
                           "against original": {m: difference(runs, base, m) for m in
                                                ("first try good", "right choice", "finished well", "good newcomers hired", "inequality")}}
    result["overall"] = overall
    for n, _s in sizes:
        result["sizes"][str(n)] = {letter: {m: middle([r[m] for r in found["size", n, letter].values()]) for m in
                                            ("first try good", "right choice", "ranking ms", "good newcomers hired")} for letter in LETTERS}
    for name in (HELD_OUT[4].name, HELD_OUT[1].name):
        base = found["fade", name, 0]
        result["fading"][name] = {str(life or "never"): {"first try good": middle([r["first try good"] for r in found["fade", name, life].values()]),
                                                         "against never": difference(found["fade", name, life], base, "first try good")}
                                  for life in (0, 100, 300, 1000)}
    return result


def verdict(result: dict) -> dict:
    """The rule for changing a default, written before the held-out worlds were run: clearly better first tries overall,
    and not clearly worse in any world by more than one point on first tries, finished work or newcomers."""
    decisions = {}
    for letter in LETTERS:
        if letter == "B original":
            continue
        gain = result["overall"][letter]["against original"]["first try good"]
        worse = [f"{world}: {measure}" for world, rows in result["worlds"].items()
                 for measure in ("first try good", "finished well", "good newcomers hired")
                 if (d := rows[letter]["against original"][measure]) and d["clear"] and d["mean"] < -0.01]
        decisions[letter] = {"gain": gain, "worse in": worse, "passes": bool(gain["clear"] and gain["mean"] > 0 and not worse)}
    return decisions


def memory() -> dict:
    tracemalloc.start()
    run(replace(HELD_OUT[0], agents=1000, jobs=2000), "F combined", 1)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return {"1000 agents, 2000 jobs": f"{peak / 1e6:.1f} MB"}


def tables(result: dict) -> str:
    def cell(value: dict | None, percent: bool = True) -> str:
        if value is None:
            return "n/a"
        scale = 100 if percent else 1
        return f"{value['mean'] * scale:.1f} ± {value['half'] * scale:.1f}"

    shown = ("right choice", "first try good", "finished well", "nobody free", "good newcomers hired", "inequality")
    lines = ["# Results of the offline evaluation", "",
             (f"Made by `uv run python evals/simulate.py --save` on {result['made_at'][:10]}. **Every agent here is simulated.** "
              f"{result['runs']} runs. Numbers are percentages, as the mean and a 95% range over seeds."), "",
             "## All held-out worlds together", "", "| Policy | " + " | ".join(shown) + " | gain on first tries |", "|---" * (len(shown) + 2) + "|"]
    for letter, row in result["held_out"]["overall"].items():
        gain = row["against original"]["first try good"]
        lines.append(f"| {letter} | " + " | ".join(cell(row["measures"][m]) for m in shown)
                     + (" | the baseline |" if letter == "B original" else f" | {100 * gain['mean']:+.1f} ± {100 * gain['half']:.1f} |"))
    lines += ["", "## First tries that were good, by world", "", "| Policy | " + " | ".join(result["held_out"]["worlds"]) + " |",
              "|---" * (len(HELD_OUT) + 1) + "|"]
    for letter in LETTERS:
        lines.append(f"| {letter} | " + " | ".join(cell(rows[letter]["measures"]["first try good"]) for rows in result["held_out"]["worlds"].values()) + " |")
    lines += ["", "## Good newcomers that were ever hired, by world", "", "| Policy | " + " | ".join(result["held_out"]["worlds"]) + " |",
              "|---" * (len(HELD_OUT) + 1) + "|"]
    for letter in LETTERS:
        lines.append(f"| {letter} | " + " | ".join(cell(rows[letter]["measures"]["good newcomers hired"]) for rows in result["held_out"]["worlds"].values()) + " |")
    lines += ["", "## Network size (first tries that were good; time to rank one job)", "", "| Policy | " + " | ".join(f"{n} agents" for n in result["held_out"]["sizes"]) + " |",
              "|---" * (len(result["held_out"]["sizes"]) + 1) + "|"]
    for letter in LETTERS:
        lines.append(f"| {letter} | " + " | ".join(f"{cell(r[letter]['first try good'])}; {r[letter]['ranking ms']['mean']:.2f} ms" for r in result["held_out"]["sizes"].values()) + " |")
    lines += ["", "## Does older work fading help?", "", "| World | Half-life in jobs | first tries good | against never fading |", "|---|---|---|---|"]
    for world, rows in result["held_out"]["fading"].items():
        for life, row in rows.items():
            lines.append(f"| {world} | {life} | {cell(row['first try good'])} | {100 * row['against never']['mean']:+.1f} ± {100 * row['against never']['half']:.1f} |")
    lines += ["", "## Should a default change?", "", verdict.__doc__.replace("\n    ", " "), "", "| Policy | Passes | Clearly worse in |", "|---|---|---|"]
    lines += [f"| {letter} | {'yes' if row['passes'] else 'no'} | {'; '.join(row['worse in']) or 'nothing'} |" for letter, row in result["decisions"].items()]
    return "\n".join(lines) + "\n"


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--tune", action="store_true", help="only run the development worlds")
    options.add_argument("--seeds", type=int, default=30)
    options.add_argument("--save", action="store_true", help="write the JSON, CSV and Markdown results")
    chosen = options.parse_args()
    began = time.monotonic()
    tuning = tune(max(3, chosen.seeds // 2))
    if chosen.tune:
        print(json.dumps(tuning, indent=1))
        return print(f"{time.monotonic() - began:.0f} seconds")
    held_out = evaluate(chosen.seeds)
    result = {"about": "Simulated agents. Not real users, and not this network.", "made_at": datetime.now().astimezone().isoformat(timespec="seconds"),
              "computer": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}", "seeds": chosen.seeds,
              "chosen": {"careful share": CAREFUL_SHARE, "a turn every": TURN_EVERY, "trust share": discovery.TRUST_SHARE},
              "development": {"worlds": [asdict(w) for w in DEVELOPMENT], "tuning": tuning},
              "held_out": {"setup": [asdict(w) for w in HELD_OUT], **held_out}, "decisions": verdict(held_out), "peak memory": memory()}
    result["runs"] = len(LETTERS) * (len(HELD_OUT) * chosen.seeds + chosen.seeds + 17) + 8 * chosen.seeds
    result["seconds"] = round(time.monotonic() - began)
    if chosen.save:
        (HERE / "simulation.json").write_text(json.dumps(result, indent=1) + "\n")
        (HERE.parent / "docs" / "BENCHMARK_RESULTS.md").write_text(tables(result))
        with (HERE / "simulation.csv").open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["world", "policy", "measure", "mean", "sd", "half_width_95", "seeds"])
            for world, rows in held_out["worlds"].items():
                for letter, row in rows.items():
                    writer.writerows([world, letter, m, v["mean"], v["sd"], v["half"], v["n"]] for m, v in row["measures"].items() if v)
    print(tables(result))
    print(f"{result['seconds']} seconds")


if __name__ == "__main__":
    main()
