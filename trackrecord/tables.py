"""An experiment: a second kind of work that can be checked, cleaning up small tables.

An agent answers with a list of allowed steps and the table they produce. The
steps are data, never code, and only the operations below exist. Checking has
the same shape as ``checker.question_problems``: a list of reasons, and an empty
list means the work passes.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

CHECKS = ("steps_give_the_table", "table_is_right", "steps_work_on_unseen_tables")
MAX_STEPS = 8
COMPARE = {"at least": lambda a, b: a >= b, "at most": lambda a, b: a <= b, "equal to": lambda a, b: a == b}
OPERATIONS = ("remove repeats", "keep", "sort", "average", "total")

Rows = list[dict]


def _column(rows: Rows, name: object) -> str:
    if not isinstance(name, str) or any(name not in row for row in rows):
        raise ValueError(f"there is no column called {str(name)[:30]!r}")
    return name


def run(steps: object, rows: Rows) -> Rows:
    """Apply allowed steps in order. Anything else is refused."""
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError(f"expected 1 to {MAX_STEPS} steps")
    for step in steps:
        if not isinstance(step, dict) or step.get("do") not in OPERATIONS:
            raise ValueError(f"the only steps allowed are: {', '.join(OPERATIONS)}")
        rows = _apply(step, rows)
    return rows


def _apply(step: dict, rows: Rows) -> Rows:
    column = _column(rows, step.get("column"))
    if step["do"] == "remove repeats":
        first: dict = {}
        for row in rows:
            first.setdefault(row[column], row)
        return list(first.values())
    if step["do"] == "keep":
        compare, value = step.get("compare"), step.get("value")
        if compare not in COMPARE or type(value) not in (int, float, str):
            raise ValueError("keep needs a comparison and a value")
        try:
            return [row for row in rows if COMPARE[compare](row[column], value)]
        except TypeError as error:
            raise ValueError("text can't be compared with a number") from error
    if step["do"] == "sort":
        if step.get("order") not in ("lowest first", "highest first"):
            raise ValueError("sort needs an order")
        return sorted(rows, key=lambda row: row[column], reverse=step["order"] == "highest first")
    group, groups = _column(rows, step.get("group")), {}
    for row in rows:
        if type(row[column]) not in (int, float):
            raise ValueError("only numbers can be added up")
        groups.setdefault(row[group], []).append(row[column])
    return [{group: name, column: round(sum(values) / (len(values) if step["do"] == "average" else 1), 2)}
            for name, values in groups.items()]


@dataclass(frozen=True)
class Job:
    title: str
    ask: str
    rows: Rows
    reference: Callable[[Rows], Rows]  # written separately from ``run``, so one mistake can't hide in both
    unseen: tuple[Rows, ...]  # the agent never sees these


def _students(*rows: tuple) -> Rows:
    return [dict(zip(("roll", "name", "section", "attendance", "marks"), row)) for row in rows]


def _first_entries(rows: Rows) -> Rows:
    seen: set = set()
    return [row for row in rows if not (row["roll"] in seen or seen.add(row["roll"]))]


def _merit_list(rows: Rows) -> Rows:
    allowed = [row for row in _first_entries(rows) if not row["attendance"] < 75]
    order = sorted(range(len(allowed)), key=lambda n: (-allowed[n]["marks"], n))
    return [allowed[n] for n in order]


def _section_averages(rows: Rows) -> Rows:
    rows, result = _first_entries(rows), []
    for section in dict.fromkeys(row["section"] for row in rows):
        marks = [row["marks"] for row in rows if row["section"] == section]
        result.append({"section": section, "marks": round(sum(marks) / len(marks), 2)})
    return result


# Made-up students
_REGISTER = _students(
    (1, "Aarav", "A", 92, 78), (2, "Diya", "B", 75, 91), (3, "Kabir", "A", 74, 95), (4, "Meera", "B", 88, 64),
    (2, "Diya", "B", 75, 91), (5, "Rohan", "A", 81, 78), (6, "Sara", "B", 60, 83), (7, "Vihaan", "A", 97, 88),
    (4, "Meera", "B", 88, 64), (8, "Zoya", "B", 79, 70))
_UNSEEN = (
    _students((1, "Isha", "C", 75, 50), (2, "Neel", "D", 74, 99), (1, "Isha", "C", 75, 50), (3, "Omar", "C", 100, 50)),
    _students((9, "Tara", "D", 80, 40), (8, "Uma", "C", 80, 60), (7, "Yash", "D", 10, 100)),
)
JOBS = {
    "merit-list": Job(
        "Merit list", "Remove repeated students (same roll), keep those with attendance of at least 75, "
                      "and sort by marks with the highest first",
        _REGISTER, _merit_list, _UNSEEN),
    "section-averages": Job(
        "Section averages", "Remove repeated students (same roll), then give the average marks for each section",
        _REGISTER, _section_averages, _UNSEEN),
}


def table_problems(output: object, name: str) -> list[dict]:
    """Return every reason the table can't be accepted. An empty list means it passes."""
    job = JOBS[name]
    if not (isinstance(output, list) and len(output) == 1 and isinstance(output[0], dict)
            and set(output[0]) == {"steps", "rows"}):
        return [{"code": "bad_shape", "text": "Expected the steps and the finished table"}]
    steps, rows = output[0]["steps"], output[0]["rows"]
    try:
        made = run(steps, job.rows)
    except ValueError as error:
        return [{"code": "bad_steps", "text": f"The steps can't be run: {error}"}]
    problems, right = [], job.reference(job.rows)
    if rows != made:
        problems.append({"code": "not_from_steps", "text": "The table is not what its own steps produce"})
    if rows != right:
        problems.append({"code": "wrong_table", "text": _difference(rows, right)})
    for number, unseen in enumerate(job.unseen, 1):
        try:
            works = run(steps, unseen) == job.reference(unseen)
        except ValueError:
            works = False
        if not works:
            problems.append({"code": "fails_unseen", "text": f"The steps give a wrong table on test table {number}"})
    return problems


def _difference(rows: object, right: Rows) -> str:
    if not isinstance(rows, list) or len(rows) != len(right):
        return f"The table has {len(rows) if isinstance(rows, list) else 'no'} rows, but it should have {len(right)}"
    number = next(n for n, (mine, theirs) in enumerate(zip(rows, right), 1) if mine != theirs)
    return f"Row {number} of the table is wrong"
