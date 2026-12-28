"""Checks work by recalculating it. No AI model and no opinion is involved."""

from __future__ import annotations

import ast
import operator

TOLERANCE = 0.01
MAX_EXPRESSION = 200
MAX_NUMBER = 1e12
BASE_CHECKS = ("right_count", "no_repeats", "answers_recalculated")
SHOW_WORKING = "show_working"

_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def calculate(expression: object) -> float:
    """Evaluate + - * / and brackets. Anything else is refused, so agents can't run code here."""
    if not isinstance(expression, str) or not expression.strip() or len(expression) > MAX_EXPRESSION:
        raise ValueError("calculation is missing or too long")
    try:
        result = _evaluate(ast.parse(expression.strip(), mode="eval").body)
    except (SyntaxError, ZeroDivisionError, RecursionError, MemoryError) as error:
        raise ValueError(f"cannot calculate {expression!r}") from error
    return round(result, 2)


def _evaluate(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        value = node.value
    elif isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        value = _OPERATORS[type(node.op)](_evaluate(node.left), _evaluate(node.right))
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = -_evaluate(node.operand)
    else:
        raise ValueError("only numbers, brackets and + - * / are allowed")
    if not is_number(value):
        raise ValueError("number is too large")
    return value


def same(first: object, second: object) -> bool:
    return is_number(first) and is_number(second) and abs(first - second) <= TOLERANCE


def is_number(value: object) -> bool:
    return type(value) in (int, float) and abs(value) <= MAX_NUMBER


def question_problems(questions: object, count: int, checks: list[str]) -> list[dict]:
    """Return every reason the questions can't be accepted. An empty list means they pass."""
    if not isinstance(questions, list) or len(questions) != count:
        return [{"code": "wrong_count", "text": f"Expected {count} questions"}]
    problems, seen = [], set()
    for number, question in enumerate(questions, 1):
        question = question if isinstance(question, dict) else {}
        text = question.get("text")
        if not isinstance(text, str) or not 15 <= len(text) <= 600:
            problems.append({"code": "bad_text", "text": f"Question {number} has no usable text"})
            continue
        key = " ".join(text.lower().split())
        if key in seen:
            problems.append({"code": "repeated", "text": f"Question {number} repeats an earlier one"})
        seen.add(key)
        try:
            correct = calculate(question.get("expression"))
        except ValueError as error:
            problems.append({"code": "bad_calculation", "text": f"Question {number}: {error}"})
            continue
        answer = question.get("answer")
        if not same(answer, correct):
            said = f"{answer:g}" if is_number(answer) else "something that is not a usable number"
            problems.append({"code": "wrong_answer", "text":
                             f"Question {number} says {said}, but it works out to {correct:g}"})
        if SHOW_WORKING in checks and f"= {correct:g}" not in str(question.get("working", "")):
            problems.append({"code": "no_working", "text": f"Question {number} does not show its working"})
    return problems


def disagreements(solutions: object, questions: list[dict]) -> list[int] | None:
    """Question numbers where the blind solver disagrees. None means the reply was unusable."""
    if not isinstance(solutions, list) or len(solutions) != len(questions):
        return None
    if not all(is_number(value) for value in solutions):
        return None
    return [number for number, (solution, question) in enumerate(zip(solutions, questions), 1)
            if not same(solution, calculate(question["expression"]))]
