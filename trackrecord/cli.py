"""Commands: demo, attack, verify, serve and record."""

from __future__ import annotations

import argparse
import json
import signal
import sys
import textwrap
import time
from datetime import datetime
from pathlib import Path

from trackrecord import attacks
from trackrecord.arena import CAST, Arena
from trackrecord.brains import MODEL, RECORDING, make_brain, ollama_ready
from trackrecord.client import Client
from trackrecord.identity import Identity
from trackrecord.ledger import BrokenLedger, Ledger
from trackrecord.network import SOLVE, WRITE, Refused
from trackrecord.server import render_worksheet
from trackrecord.state import State
from trackrecord.witness import check, folder

DATA = Path("data")


def new_folder(name: str) -> Path:
    return DATA / f"{name}-{datetime.now().astimezone():%Y%m%d-%H%M%S-%f}"


def choose_brain(wanted: str) -> str:
    if wanted == "auto":
        wanted = "live" if ollama_ready() else "recorded"
    elif wanted == "live" and not ollama_ready():
        sys.exit(f"The live model isn't available. Start Ollama and run: ollama pull {MODEL}")
    print(f"Agents are using {make_brain(wanted).label}.\n")
    return wanted


def follow(arena: Arena):
    """Print each new record as it is saved."""
    shown = arena.network.ledger.count

    def show() -> None:
        nonlocal shown
        if arena.network.ledger.count == shown:
            return
        with arena.network.lock:
            fresh = [r for r in arena.network.ledger.verified_records() if r.seq > shown]
        for record in fresh:
            print(textwrap.fill(f"{record.seq:>4}  {record.text}", 110, subsequent_indent="      "), flush=True)
        shown += len(fresh)

    arena.on_wait = show
    return show


def print_scores(arena: Arena) -> None:
    print("\nScores")
    for agent in arena.network.state.agents.values():
        print(f"  {agent.name:<12} {arena.score(agent.id):>3}")


def demo(args: argparse.Namespace) -> None:
    with Arena(new_folder("demo"), choose_brain(args.brain)) as arena:
        show = follow(arena)
        task = arena.run_goal(args.goal)
        show()
        print_scores(arena)
        page = render_worksheet(arena.network, task)
        if page is None:
            sys.exit("\nThe task is waiting for a person. Run 'trackrecord serve' to settle tasks like this.")
        path = arena.root / "worksheet.html"
        path.write_text(page)
        print(f"\nWorksheet: {path}\nCheck the history: uv run trackrecord verify {arena.root}")


def attack(args: argparse.Namespace) -> None:
    for name in attacks.ATTACKS if args.name == "all" else [args.name]:
        with Arena(new_folder(name), "recorded") as arena:
            report = attacks.run(name, arena)
        print(f"\n=== {name} ===")
        for number, step in enumerate(report["steps"], 1):
            print(f"\n{number}. {step['tried']}")
            print(textwrap.indent(textwrap.fill(step["response"], 100), "   "))
            print(f"   Mallory's score: {step['before']} -> {step['after']}")
            if "victim_before" in step:
                print(f"   Examiner's score: {step['victim_before']} -> {step['victim_after']}")
            if step["got_through"]:
                print("   >>> THIS GOT THROUGH")
        print("\n" + textwrap.fill(report["summary"], 100))
        print(f"History: {arena.root}")


def verify(args: argparse.Namespace) -> None:
    root = args.folder or max((p for p in DATA.glob("*") if (p / "keys/network.key").exists()),
                              key=lambda p: p.stat().st_mtime, default=None)
    if root is None or not (root / "keys/network.key").exists():
        sys.exit("No history found. Run 'trackrecord demo' first.")
    try:
        network = Identity.load_or_create(root / "keys/network.key")
        ledger, state = Ledger(root, network), State()
        for item in ledger.verified_records():
            state.apply(item)
        witnesses = [state.agents[w].name for w in check(ledger, network.public_key, folder(root)) if w in state.agents]
    except BrokenLedger as error:
        sys.exit(f"FAILED: {error}\n({root})")
    if args.head and args.head != ledger.head:
        sys.exit(f"FAILED: the latest hash is {ledger.head}, not the one you saved. Newer records may be missing.")
    print(f"OK: {ledger.count} records, all signed and in order\nAgents whose own notes agree: "
          f"{', '.join(witnesses) or 'none'}\nLatest hash: {ledger.head}\n({root})\n")
    print("Scores recalculated from the history")
    for member in state.agents.values():
        print(f"  {member.name:<12} {state.trust.of(member.id).score:>3}")


def serve(args: argparse.Namespace) -> None:
    signal.signal(signal.SIGTERM, signal.default_int_handler)  # shut the agents down on a normal kill too
    with Arena(args.data, choose_brain(args.brain), port=args.port, attack=attacks.run, pace=args.pace) as arena:
        print(f"Dashboard: {arena.dashboard}\nThis link gives full control, so keep it private. Press Ctrl+C to stop.",
              flush=True)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nStopping")


def agent(args: argparse.Namespace) -> None:
    client = Client(args.url, Identity.load_or_create(args.key), args.notes)
    try:
        CAST[args.role][0](client, make_brain(args.brain, args.pace)).run()
    except KeyboardInterrupt:
        pass


def record(args: argparse.Namespace) -> None:
    """Save a real model run so that others can replay it."""
    with Arena(new_folder("record"), choose_brain("live")) as arena:
        show = follow(arena)
        task = arena.network.state.tasks[arena.run_goal(attacks.GOAL)]
        show()
    written, solved = task.latest(WRITE, "passed"), task.latest(SOLVE, "passed")
    if not (written and solved):
        sys.exit("The run did not finish cleanly, so nothing was recorded.")
    questions = [{"text": q["text"], "expression": q["expression"]} for q in written.output]
    RECORDING.write_text(json.dumps({
        "model": MODEL, "recorded": datetime.now().astimezone().isoformat(timespec="seconds"),
        "plan": task.spec, "questions": questions, "solutions": [str(n) for n in solved.output]}, indent=2) + "\n")
    print(f"\nSaved {RECORDING}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="trackrecord", description="Agents hired on their track record.")
    commands = parser.add_subparsers(required=True, metavar="command")
    brain = {"choices": ["auto", "live", "recorded"], "default": "auto",
             "help": "live uses Ollama, recorded replays a saved run, auto uses Ollama if it is ready"}

    pace = {"type": float, "default": 0, "help": "seconds each recorded answer takes, so people can follow along"}

    command = commands.add_parser("demo", help="three agents make a worksheet together")
    command.add_argument("--goal", default=attacks.GOAL)
    command.add_argument("--brain", **brain)
    command.set_defaults(run=demo)

    command = commands.add_parser("attack", help="run an attack on a fresh network")
    command.add_argument("name", choices=[*attacks.ATTACKS, "all"])
    command.set_defaults(run=attack)

    command = commands.add_parser("verify", help="check that no record was changed or removed")
    command.add_argument("folder", type=Path, nargs="?", help="a folder in data/ (default: the newest)")
    command.add_argument("--head", help="the latest hash you saved earlier")
    command.set_defaults(run=verify)

    command = commands.add_parser("serve", help="open the dashboard")
    command.add_argument("--data", type=Path, default=DATA / "live")
    command.add_argument("--port", type=int, default=8700)
    command.add_argument("--brain", **brain)
    command.add_argument("--pace", **pace)
    command.set_defaults(run=serve)

    command = commands.add_parser("record", help="save a real model run for replay")
    command.set_defaults(run=record)

    command = commands.add_parser("agent", help="run one agent (started for you by the other commands)")
    command.add_argument("role", choices=list(CAST))
    command.add_argument("--url", required=True)
    command.add_argument("--key", type=Path, required=True)
    command.add_argument("--notes", type=Path, help="where the agent keeps its own signed note of the history")
    command.add_argument("--brain", choices=["live", "recorded"], required=True)
    command.add_argument("--pace", **pace)
    command.set_defaults(run=agent)

    args = parser.parse_args()
    try:
        args.run(args)
    except (Refused, BrokenLedger, TimeoutError, RuntimeError, OSError) as error:
        sys.exit(f"Stopped: {error}")


if __name__ == "__main__":
    main()
