"""Every kind of work the network knows, and how it checks it.

A domain names one capability, says what an agent must be allowed to do, and gives a function that finds problems in
finished work. The network, the scores, hiring and lessons are the same for all of them. To add a kind of work that
the network can check by itself, add one entry here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from trackrecord import checker, reconcile, tables

WRITE, SOLVE, PLAN = "write-maths-questions", "solve-maths-questions", "plan-worksheets"
TABLE, RECONCILE = "clean-tables", "reconcile-lists"
TRIAL_SPEC = {"grade": 7, "topic": "percentages", "count": 8}  # the same small job for every newcomer


@dataclass(frozen=True)
class Domain:
    skill: str
    label: str
    category: str
    permission: str
    aliases: tuple[str, ...]  # other names people use. They help readers and never decide who is hired
    verified_by: str
    checks: tuple[str, ...] = ()
    problems: Callable[[object, dict], list[dict]] | None = None  # (work, contract terms) -> reasons to refuse it
    passed: str = ""
    lesson: Callable[[list[dict]], dict | None] = lambda _problems: None
    trial: Callable[[], dict] | None = None  # the terms of a small job for a newcomer, if the check needs nobody else


def _show_working(problems: list[dict]) -> dict | None:
    if any(p["code"] == "wrong_answer" for p in problems):
        return {"check": checker.SHOW_WORKING, "failure": "wrong_answer",
                "text": "Show the working for every answer. An earlier delivery had wrong answers.",
                "summary": "Lesson for future contracts: show the working for every answer"}
    return None


def _job_terms(name: str) -> dict:
    return {"spec": {"table": name}, "ask": JOBS[name].ask, "rows": JOBS[name].rows}


JOBS = {**tables.JOBS, **reconcile.JOBS}  # jobs that come with their own data
JOB_SKILLS = {**dict.fromkeys(tables.JOBS, TABLE), **dict.fromkeys(reconcile.JOBS, RECONCILE)}
JOB_EXPERIMENTS = {TABLE: "tables", RECONCILE: "reconcile"}

DOMAINS = {domain.skill: domain for domain in (
    Domain(PLAN, "Planning worksheets", "planning", "hire", ("planner",), "Nothing yet, so it earns no score of its own"),
    Domain(WRITE, "Writing maths questions", "mathematics", "write", ("maths generation", "question writer"),
           "Recalculating every answer, then a blind solver", checker.BASE_CHECKS,
           lambda work, terms: checker.question_problems(work, terms["spec"]["count"], terms["checks"]),
           "Every answer in the trial job was recalculated and is correct", _show_working, lambda: {"spec": TRIAL_SPEC}),
    Domain(SOLVE, "Solving maths questions", "mathematics", "examine", ("maths verification", "examiner"),
           "Comparing with the recalculated answers", ("matches_answers",)),
    Domain(TABLE, "Cleaning up tables", "data", "write", ("data transformation",),
           "Working the table out again, also on tables the agent never saw", tables.CHECKS,
           lambda work, terms: tables.table_problems(work, terms["spec"]["table"]),
           "The table was worked out again and matches, and its steps also work on tables the agent never saw",
           trial=lambda: _job_terms("section-averages")),
    Domain(RECONCILE, "Comparing two lists", "data", "write", ("data reconciliation",), "Comparing the lists again",
           reconcile.CHECKS, lambda work, terms: reconcile.problems(work, terms["spec"]["table"]),
           "The two lists were compared again, with the same result", trial=lambda: _job_terms("fee-payments")),
)}
SKILL_PERMISSIONS = {skill: domain.permission for skill, domain in DOMAINS.items()}
