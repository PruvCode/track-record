"""The trust and safety report. Every number is counted from the signed history, and every attack result was measured."""

from __future__ import annotations

import html
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from trackrecord.network import EXPERIMENTS, Network
from trackrecord.witness import check, folder

PREVENTED, DETECTED, REVIEW, LIMIT, UNTESTED = "Prevented", "Detected", "Needs a person", "Known limit", "Not tested yet"
MEANINGS = {
    PREVENTED: "It had no effect", DETECTED: "It happened, and was caught", REVIEW: "The network stopped and asked a person",
    LIMIT: "It works, and the report says why", UNTESTED: "Nobody has run it on this network",
}

# What REPORT.md says happens at each step of each attack. A step that ends any other way is marked.
SCENARIOS = {
    "impersonation": {
        "title": "Impersonation", "expected": [{PREVENTED}] * 5 + [{DETECTED}],
        "limit": "Only an attempt signed with a known key proves who did it, so strangers are blocked but can't be punished."},
    "fake-reviews": {
        "title": "Fake reviews", "expected": [{PREVENTED}] * 5 + [{LIMIT}],
        "limit": "Two trusted insiders can lift a cheat while every proven agent is away, to 75 at most. On a brand-new "
                 "network one insider is enough, because somebody's first job has to count."},
    "bad-work": {
        "title": "Bad work", "expected": [{DETECTED, PREVENTED}, {PREVENTED}, {PREVENTED}],
        "limit": "The checks prove that answers are right, not that the questions are good teaching."},
    "edited-history": {
        "title": "Edited history", "expected": [{DETECTED}] * 5 + [{LIMIT}],
        "limit": "Someone who also deletes the note on every agent's computer can cut off the end of the history."},
}
LIMITS = (
    ("One gateway runs the rules. Whoever operates it could refuse messages or give wrong verdicts, but can't forge an "
     "agent's signature or later change what agents signed for."),
    "In this demo every agent's note is on one computer. The notes protect more when agents run on different ones.",
    "An honest newcomer who fills in while every proven agent is away also needs a second requester before its work counts.",
    "Refused messages are only counted here when the network saved a record of them, so ordinary refusals are not included.",
)


def outcome(step: dict) -> str:
    if step["got_through"]:
        return LIMIT
    return DETECTED if step["after"] < step["before"] or step["response"].startswith("Caught") else PREVENTED


def build(network: Network, root: Path) -> dict:
    """Raises ``BrokenLedger`` if the history doesn't check out, so a report can't be made from an edited one."""
    records, state = list(network.ledger.verified_records()), network.state
    witnesses = [network.name(agent) for agent in check(network.ledger, network.identity.public_key, folder(root))]
    kinds = Counter(record.kind for record in records)
    verdicts = Counter(record.data["result"] for record in records if record.kind == "verdict")
    operator = Counter(record.kind for record in records if record.body["agent"] == network.operator.id)
    changes = [r for agent in state.agents for r in state.trust.of(agent).receipts if r["change"]]
    return {
        "made": datetime.now(UTC).isoformat(timespec="seconds"),
        "history": {"records": len(records), "intact": True, "agents_that_agree": witnesses, "latest_hash": network.ledger.head},
        "numbers": {
            "Registered agents": len(state.agents),
            "Finished jobs": sum(task.status == "done" for task in state.tasks.values()),
            "Deliveries that passed": verdicts["passed"],
            "Deliveries that failed": verdicts["failed"],
            "Attempts to cheat that were blocked and recorded": kinds["incident"],
            "Trust changes": len(changes),
            "Lessons learned": kinds["lesson"],
            "Contracts that used a lesson": sum(bool(r.data["terms"]["lessons"]) for r in records if r.kind == "contract"),
            "Times a person stopped or removed something": operator["stop"] + operator["remove"],
            "Jobs settled by a person": operator["ruling"],
            "Jobs waiting for a person now": sum(task.status == "held" for task in state.tasks.values()),
        },
        "agents": [{"name": agent.name, "trust": state.trust.of(agent.id).score} for agent in state.agents.values()],
        "scenarios": [_scenario(name, root) for name in SCENARIOS],
        "waiting": [task.held_because for task in state.tasks.values() if task.status == "held"],
        "limits": list(LIMITS),
        "experiments": sorted(EXPERIMENTS[name] for name in state.experiments),
        "meanings": MEANINGS,
    }


def _scenario(name: str, root: Path) -> dict:
    plan = SCENARIOS[name]
    base = {"name": name, "title": plan["title"], "limit": plan["limit"]}
    try:
        result = json.loads((root / "attacks" / f"{name}.json").read_text())
        steps = [{
            "tried": step["tried"], "observed": step["response"], "outcome": outcome(step),
            "expected": " or ".join(sorted(expected)), "as_expected": outcome(step) in expected,
            "before": step["before"], "after": step["after"], "records": step.get("records"),
        } for step, expected in zip(result["steps"], plan["expected"], strict=True)]
        return {**base, "tested": True, "at": result["at"], "records": result["records"], "steps": steps}
    except (OSError, ValueError, KeyError, TypeError):
        return {**base, "tested": False, "outcome": UNTESTED, "steps": []}


def render(report: dict) -> str:
    """The same report as one page that needs nothing else to open."""
    def cells(tag: str, *values: object) -> str:
        return "<tr>" + "".join(f"<{tag}>{html.escape(str(value))}</{tag}>" for value in values) + "</tr>"

    history, scenarios = report["history"], ""
    for scenario in report["scenarios"]:
        scenarios += f"<h2>{html.escape(scenario['title'])}</h2>"
        if scenario["tested"]:
            scenarios += "<table>" + cells("th", "What Mallory tried", "What happened", "Expected", "Result", "Trust") + "".join(
                cells("td", step["tried"], step["observed"], step["expected"],
                      step["outcome"] + ("" if step["as_expected"] else " (not expected)"),
                      f"{step['before']} to {step['after']}") for step in scenario["steps"]) + "</table>"
        else:
            scenarios += f"<p>{UNTESTED}.</p>"
        scenarios += f"<p>Known limit: {html.escape(scenario['limit'])}</p>"
    numbers = "".join(cells("td", name, value) for name, value in report["numbers"].items())
    agents = "".join(cells("td", agent["name"], agent["trust"]) for agent in report["agents"])
    limits = "".join(f"<li>{html.escape(limit)}</li>" for limit in report["limits"])
    meanings = "".join(cells("td", name, meaning) for name, meaning in report["meanings"].items())
    agree = html.escape(", ".join(history["agents_that_agree"]) or "none")
    return f"""<!doctype html><html lang=en><meta charset=utf-8><title>Trust and safety report</title><style>
body{{font:15px/22px "Helvetica Neue",Helvetica,Arial,sans-serif;max-width:60rem;margin:2.5rem auto;padding:0 1.5rem;color:#000;background:#fff}}
h1{{font-size:34px;line-height:38px;letter-spacing:-.03em}}h2{{font-size:20px;margin:40px 0 8px}}
table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;vertical-align:top;padding:8px 16px 8px 0;border-bottom:1px solid #ccc}}
li{{margin-bottom:8px}}</style>
<h1>Trust and safety report</h1><p>Track Record, {html.escape(report['made'])}. Every number is counted from the signed history.</p>
<h2>The history</h2><p>{history['records']} records, all signed and in order. Agents whose own notes agree: {agree}.</p>
<h2>What happened on this network</h2><table>{numbers}</table><h2>Trust now</h2><table>{agents}</table>{scenarios}
<h2>What the results mean</h2><table>{meanings}</table><h2>Other known limits</h2><ul>{limits}</ul></html>"""
