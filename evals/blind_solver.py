"""How well does the live solver catch questions whose wording doesn't match the answer key?

Recalculating can't catch these, because the key agrees with its own calculation.
Half the recorded questions get one number changed in the wording only.
Run: uv run python evals/blind_solver.py   (needs Ollama)
"""

import json
import re
import sys

from trackrecord.brains import MODEL, RECORDING, OllamaBrain, ollama_ready
from trackrecord.checker import calculate, same

ROUNDS = 2


def main() -> None:
    if not ollama_ready():
        sys.exit(f"Start Ollama with {MODEL} first.")
    questions = json.loads(RECORDING.read_text())["questions"]
    caught = altered = false_alarms = untouched = 0
    for round_number in range(ROUNDS):
        texts, changed = [], []
        for n, question in enumerate(questions):
            change = n % 2 == round_number % 2
            text = question["text"]
            if change:
                # Add 10 to the first number, so the question still reads naturally.
                text = re.sub(r"\d+", lambda m: str(int(m[0]) + 10), text, count=1)
            texts.append(text)
            changed.append(change)
        solutions = OllamaBrain().solve(texts)
        for question, text, solution, change in zip(questions, texts, solutions, changed):
            disagrees = not same(calculate(solution), calculate(question["expression"]))
            altered, untouched = altered + change, untouched + (not change)
            caught, false_alarms = caught + (change and disagrees), false_alarms + (not change and disagrees)
            if disagrees != change:
                print(f"{'MISSED' if change else 'FALSE ALARM'}: {text} -> {solution}")
    print(f"Caught {caught} of {altered} altered questions, with {false_alarms} false alarms in {untouched} others")


if __name__ == "__main__":
    main()
