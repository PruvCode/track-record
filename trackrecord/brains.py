"""Where agents get their answers from: a local model, or a recording of a real run."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import httpx

OLLAMA = "http://localhost:11434"
MODEL = "qwen3:8b"
RECORDING = Path(__file__).parent / "recording.json"
TEXT, INTEGER = {"type": "string"}, {"type": "integer"}


class ModelError(RuntimeError):
    """The model gave no usable answer."""


def _object(**fields: dict) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields)}


def _items(count: int, **fields: dict) -> dict:
    return _object(items={"type": "array", "minItems": count, "maxItems": count, "items": _object(**fields)})


class OllamaBrain:
    label = MODEL

    def _ask(self, prompt: str, schema: dict) -> dict:
        try:
            reply = httpx.post(f"{OLLAMA}/api/chat", timeout=150, json={
                "model": MODEL, "think": False, "stream": False, "format": schema,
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


def ollama_ready() -> bool:
    try:
        models = httpx.get(f"{OLLAMA}/api/tags", timeout=2).json()["models"]
        return any(re.fullmatch(re.escape(MODEL), m["name"]) for m in models)
    except (httpx.HTTPError, ValueError, KeyError):
        return False


def make_brain(name: str, pace: float = 0) -> OllamaBrain | RecordedBrain:
    return OllamaBrain() if name == "live" else RecordedBrain(pace)
