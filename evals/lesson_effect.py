"""Does the lesson itself change what the live model writes? The same jobs, with and without it, taking turns.

Author works out its answers with code, not with the model, so the lesson was never expected to make answers more accurate.
This checks only whether adding it to the prompt helps or harms the questions. Run: uv run python evals/lesson_effect.py (needs Ollama)
"""

import json
import statistics
import sys
import time
from pathlib import Path

from trackrecord.agents import Author
from trackrecord.brains import MODEL, ModelError, OllamaBrain, ollama_ready
from trackrecord.checker import SHOW_WORKING, question_problems
from trackrecord.domains import DOMAINS, WRITE

TOPICS = ("percentages", "fractions", "area and perimeter", "simple interest", "averages", "ratios", "profit and loss", "speed and distance")
LESSON = DOMAINS[WRITE].lesson([{"code": "wrong_answer", "text": ""}])


def main() -> None:
    if not ollama_ready():
        sys.exit(f"Start Ollama with {MODEL} first.")
    brain, rows = OllamaBrain(), {"without": [], "with": []}
    for n, topic in enumerate(TOPICS):
        for arm in ("without", "with") if n % 2 else ("with", "without"):
            checks, lessons = ([SHOW_WORKING], [LESSON["text"]]) if arm == "with" else ([], [])
            began = time.monotonic()
            try:
                wrote = [Author._finish(question, checks) for question in brain.write({"grade": 7, "topic": topic, "count": 5}, lessons)]
                problems = [one["code"] for one in question_problems(wrote, 5, checks)]
            except ModelError:
                problems = ["no_reply"]
            rows[arm].append({"topic": topic, "problems": problems, "seconds": round(time.monotonic() - began, 1)})
            print(arm, topic, problems or "fine", flush=True)
    result = {"model": MODEL, "lesson": LESSON["text"], "sets": len(TOPICS),
              **{arm: {"usable first time": sum(not row["problems"] for row in found), "wrong answers": sum(row["problems"].count("wrong_answer") for row in found),
                       "median seconds": statistics.median(row["seconds"] for row in found), "rows": found} for arm, found in rows.items()}}
    Path(__file__).with_name("lesson_effect.json").write_text(json.dumps(result, indent=1) + "\n")
    print({arm: {k: v for k, v in result[arm].items() if k != "rows"} for arm in rows})


if __name__ == "__main__":
    main()
