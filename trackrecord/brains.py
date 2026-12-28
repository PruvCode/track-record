"""Where agents get their answers from: a local model, or a recording of a real run."""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

from trackrecord import tables

OLLAMA = "http://localhost:11434"
MODEL = "qwen3:8b"
RECORDING = Path(__file__).parent / "recording.json"
TABLE_RECORDING = Path(__file__).parent / "recording_tables.json"
TEXT, INTEGER = {"type": "string"}, {"type": "integer"}


class ModelError(RuntimeError):
    """The model gave no usable answer."""


def _object(**fields: dict) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields)}


def _items(count: int, **fields: dict) -> dict:
    return _object(items={"type": "array", "minItems": count, "maxItems": count, "items": _object(**fields)})


class OllamaBrain:
    def __init__(self, model: str = MODEL, *, alone: bool = True):
        self.label = model
        # When agents use different models, each is unloaded after its answer, so a 16 GB computer holds only one.
        self._keep = {} if alone else {"keep_alive": 0}

    def _ask(self, prompt: str, schema: dict) -> dict:
        try:
            reply = httpx.post(f"{OLLAMA}/api/chat", timeout=150, json={
                "model": self.label, "think": False, "stream": False, "format": schema, **self._keep,
                "options": {"temperature": 0.4, "num_predict": 3000},
                "messages": [{"role": "user", "content": prompt}],
            }).raise_for_status().json()
            return json.loads(reply["message"]["content"])
        except (httpx.HTTPError, ValueError, KeyError) as error:
            raise ModelError(f"model call failed: {error}") from error

    def plan(self, goal: str) -> dict:
        return self._ask(
            "Read this teacher's request for a maths worksheet. Give the class number as grade, the topic in a few "
            f"words, and the number of questions as count (8 if not stated).\n\nRequest: {goal}",
            _object(grade=INTEGER, topic=TEXT, count=INTEGER))

    def write(self, spec: dict, lessons: list[str]) -> list[dict]:
        extra = "\nLessons from earlier work:\n" + "\n".join(f"- {lesson}" for lesson in lessons) if lessons else ""
        reply = self._ask(
            f"Write {spec['count']} different word problems on {spec['topic']} for Class {spec['grade']}. Set them in "
            "everyday India, with made-up Indian names and prices in rupees (write ₹). Each must have exactly one numeric answer and give every number needed. For each, also give the "
            "calculation as an expression using only numbers, + - * / and brackets. Write 20% of 50 as 20/100*50. "
            f"Do not put the answer in the question.{extra}",
            _items(spec["count"], text=TEXT, expression=TEXT))
        return reply["items"]

    def solve(self, questions: list[str]) -> list[str]:
        numbered = "\n".join(f"{n}. {text}" for n, text in enumerate(questions, 1))
        reply = self._ask(
            "Solve each problem. For each one, first explain in a sentence what is being asked, then give the "
            "calculation as an expression using only numbers, + - * / and brackets. Write 20% of 50 as 20/100*50.\n\n"
            + numbered, _items(len(questions), thinking=TEXT, expression=TEXT))
        return [item["expression"] for item in reply["items"]]

    def table_steps(self, ask: str, columns: list[str]) -> list[dict]:
        def one_of(*values: str) -> dict:
            return {"type": "string", "enum": list(values)}

        column = one_of(*columns)
        step = {"anyOf": [  # each step has exactly the fields it needs, so the model can't leave one out
            _object(do=one_of("remove repeats"), column=column),
            _object(do=one_of("keep"), column=column, compare=one_of(*tables.COMPARE), value={"type": "number"}),
            _object(do=one_of("sort"), column=column, order=one_of("lowest first", "highest first")),
            _object(do=one_of("average", "total"), column=column, group=column)]}
        return self._ask(
            f"A table has these columns: {', '.join(columns)}. Turn this request into steps, in order.\n\nRequest: {ask}\n\n"
            "remove repeats: give the column that identifies a row. keep: give column, compare and value. "
            "sort: give column and order. average or total: give the number column, and group as the column to group by. "
            "Use only the steps the request asks for.",
            _object(items={"type": "array", "minItems": 1, "maxItems": tables.MAX_STEPS, "items": step}))["items"]


class RecordedBrain:
    """Replays the saved answers from a real model run, so anyone can run the demo without a model."""

    label = f"recorded {MODEL} run"

    def __init__(self, pace: float = 0):
        self._pace = pace  # seconds to wait per answer, so people can follow along
        self._saved = json.loads(RECORDING.read_text())

    def plan(self, goal: str) -> dict:
        time.sleep(self._pace)
        if "percent" not in goal.lower():
            raise ModelError("the recording only covers percentages for Class 7; use --brain live")
        return self._saved["plan"]

    def write(self, spec: dict, lessons: list[str]) -> list[dict]:
        time.sleep(self._pace)
        if (spec["grade"], spec["count"]) != (self._saved["plan"]["grade"], self._saved["plan"]["count"]):
            raise ModelError("the recording only covers 8 percentage questions for Class 7; use --brain live")
        return self._saved["questions"]

    def solve(self, questions: list[str]) -> list[str]:
        time.sleep(self._pace)
        saved = {q["text"]: solution for q, solution in zip(self._saved["questions"], self._saved["solutions"])}
        missing = [text for text in questions if text not in saved]
        if missing:
            raise ModelError("the recording has no answer for these questions")
        return [saved[text] for text in questions]

    def table_steps(self, ask: str, columns: list[str]) -> list[dict]:
        time.sleep(self._pace)
        saved = json.loads(TABLE_RECORDING.read_text())["steps"] if TABLE_RECORDING.exists() else {}
        if ask not in saved:
            raise ModelError("the recording has no answer for this table; use --brain live")
        return saved[ask]


def installed_models() -> set[str]:
    """Models already on this computer. Nothing is ever downloaded."""
    try:
        return {m["name"] for m in httpx.get(f"{OLLAMA}/api/tags", timeout=2).json()["models"]}
    except (httpx.HTTPError, ValueError, KeyError):
        return set()


def ollama_ready() -> bool:
    return MODEL in installed_models()


def make_brain(name: str, pace: float = 0, model: str = MODEL, *, alone: bool = True) -> OllamaBrain | RecordedBrain:
    return OllamaBrain(model, alone=alone) if name == "live" else RecordedBrain(pace)
