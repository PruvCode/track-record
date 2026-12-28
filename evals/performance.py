"""Times the real ledger, replay and hiring code as the history grows. The records are made by a script on this computer.

Run: uv run python evals/performance.py [--sizes 100 1000 10000] [--save]
100,000 records take several minutes, because each one is signed and saved the normal way.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from helpers import World

from trackrecord import discovery, evidence, server
from trackrecord.network import WRITE
from trackrecord.state import State

COLD = "import sys,time;from pathlib import Path;t=time.perf_counter();from trackrecord.network import Network;" \
       "n=Network(Path(sys.argv[1]));print((time.perf_counter()-t)*1000)"


def timed(action, times: int = 5) -> float:
    """The median, in milliseconds."""
    taken = []
    for _ in range(times):
        began = time.perf_counter()
        action()
        taken.append(1000 * (time.perf_counter() - began))
    return round(statistics.median(taken), 2)


def measure(size: int, root: Path) -> dict:
    world = World(root)
    network, ledger = world.network, world.network.ledger
    began = time.perf_counter()
    while ledger.count < size:  # real jobs first, then ordinary messages, so that hiring stays realistic
        if ledger.count < size * 0.5 and ledger.count < 4000:
            task = world.task()
            world.write(task)
            world.solve(task)
            world.send(world.planner, "publish", task=task)
        else:
            world.send(world.author, "rating", about=world.examiner.id, stars=5, comment="Good")
    built, records = time.perf_counter() - began, list(ledger.verified_records())

    def replay() -> None:
        state = State()
        for record in records:
            state.apply(record)

    few = 3 if size >= 10_000 else 5
    result = {
        "records": ledger.count, "made at (records/s)": round(ledger.count / built),
        "add one record": timed(lambda: world.send(world.author, "rating", about=world.examiner.id, stars=5, comment="Good"), 21),
        "read and verify everything": timed(lambda: list(ledger.verified_records()), few),
        "replay the rules only": timed(replay, few),
        "rank one search": timed(lambda: discovery.rank(network.state, WRITE, "maths", avoid={}), 21),
        "evidence for one agent": timed(lambda: evidence.assess(network.state, world.author.id), few),
        "dashboard state": timed(lambda: json.dumps(server.snapshot(network)), few),
        "new records for the dashboard": timed(lambda: list(ledger.since(ledger.count - 5)), few),
        "database (MB)": round(ledger.db.stat().st_size / 1e6, 1),
    }
    cold = [float(subprocess.run([sys.executable, "-c", COLD, str(root)], capture_output=True, text=True, check=True).stdout) for _ in range(few)]
    result["cold start"] = round(statistics.median(cold), 1)
    peak = subprocess.run(["/usr/bin/time", "-l", sys.executable, "-c", COLD, str(root)], capture_output=True, text=True, check=True).stderr
    result["peak memory (MB)"] = round(next(int(line.split()[0]) for line in peak.splitlines() if "maximum resident" in line) / 1e6)
    return result


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--sizes", type=int, nargs="+", default=[100, 1000, 10_000])
    options.add_argument("--save", type=Path)
    chosen, rows = options.parse_args(), []
    for size in chosen.sizes:
        with tempfile.TemporaryDirectory() as folder:
            rows.append(measure(size, Path(folder)))
            print(json.dumps(rows[-1]), flush=True)
    if chosen.save:
        chosen.save.write_text(json.dumps({"unit": "milliseconds unless it says otherwise, median", "computer":
                                           f"{platform.system()} {platform.machine()}, Python {platform.python_version()}", "rows": rows}, indent=1) + "\n")


if __name__ == "__main__":
    main()
