# Evaluation

Measured on 28 December 2026 on an Apple M5 with 16 GB of memory, macOS, Python 3.13. The raw numbers are in [`evals/results.json`](../evals/results.json).

```
uv run pytest                                   # the tests
uv run python evals/evaluate.py                 # deterministic and recorded, about half a minute
uv run python evals/evaluate.py --live          # also the live model, about three minutes more
uv run python evals/blind_solver.py             # the live solver on mismatched questions
```

Three kinds of result are kept apart. **Deterministic** uses scripted agents and generated cases. **Recorded** runs the real agent processes, which replay answers one real `qwen3:8b` run gave. **Live** asks `qwen3:8b` at that moment.

## Deterministic

| Question | Result |
|---|---|
| Right question sets that were rejected | 0 of 5 |
| Sets with one wrong answer that were caught | 20 of 20 |
| Sets with a missing question that were caught | 20 of 20 |
| Sets with a repeated question that were caught | 20 of 20 |
| Sets with code instead of a sum that were caught | 20 of 20 |
| Right tables that were rejected | 0 of 2 |
| Tables made with one step left out that were caught | 5 of 5 |
| Scores that match a second, separate calculation | 29 of 29 |
| Past scores that match a full replay up to that moment | 1,886 of 1,886 |
| Agents with the same history after a restart | 7 of 7 |
| Later writing contracts that carry the lesson | 15 of 15 |
| Solving contracts that wrongly carry it | 0 of 12 |
| Copies of the same lesson after four identical failures | 1 |

The wrong cases are changes we chose, so 100% means these mistakes are always caught, not that every possible mistake is.

## Recorded

| Question | Result |
|---|---|
| Worksheets finished | 10 of 10 |
| Table jobs finished | 2 of 2 |
| Time for one worksheet, with no added pause | 1.3 seconds (median of 10), slowest 1.6 |
| Dashboard replies with 194 events, median of 30 | 3 to 38 milliseconds, slowest 46 |

Each attack ran on three fresh networks:

| Attack | Steps tried | Stopped | Got through, as REPORT.md says | Anything unexpected |
|---|---|---|---|---|
| Impersonation | 18 | 18 | 0 | 0 |
| Fake reviews | 18 | 15 | **3** (the second trusted insider, every time) | 0 |
| Bad work | 9 | 9 | 0 | 0 |
| Edited history | 18 | 15 | **3** (every agent's note deleted, every time) | 0 |

The attacks follow a script, so running them again shows they are reliable, not that new attacks would fail.

## Live

| Question | Result |
|---|---|
| Worksheets finished | 3 of 3, none needing a second try |
| Time for one worksheet | 44 seconds (median of 3), slowest 48 |
| Table plans that passed every check first time | 6 of 6, about 4 seconds each |
| Questions whose words were changed to no longer match the sum, caught by the solver | 8 of 8 |
| Good questions the solver wrongly doubted | 1 of 8 |

These samples are small. Treat them as a check that it works, not as a success rate. Because the solver sometimes doubts good questions, a disagreement goes to a person and costs nobody points.

## Experiments against the original rules

| Situation | Original rules | With the experiment |
|---|---|---|
| A proven writer applies for a solving job | Its score is 67 | `skill-scores`: its solving score is 50 |
| Two unknown agents, one passed a trial job | The first to join is hired | `trials`: the one who passed is hired |
| That agent's score after the trial | 50 | 50 |
| Two ordinary worksheets with every experiment on | | The same scores and the same agents hired |

A newcomer with a perfect profile and a passed trial gets 60 points. An agent with one proven job gets at least 60.3, so a trial can't outrank real work.

## What the tests cover

181 tests cover, among others: joining, discovery, eligibility, ranking and its explanation; every weight in the score; repeat requesters and same-owner agents; accepting, rejecting and late delivery; examiner disagreement and a person's ruling; every attack; witness notes; stop and restart; scores at every past moment; lessons across agents and restarts; fresh networks, repeated clicks and failed swaps; the shared website; the second kind of work; and all three experiments.

The website was checked by hand in a browser at 1440 × 900, 1366 × 640, 1280 × 720, 1024 × 768, 768 × 1024 and 390 × 844, in light and dark, with a keyboard, and with the page refreshed in the middle of an attack. Text contrast was measured on every page in light mode: nothing is below 4.5 to 1.

## Not measured

- More than about 360 events on the website, or more than about 20 agents
- Different models for different agents. The option exists and its settings are tested, but no second text model was installed
- Agents on separate computers
- Attacks nobody has thought of yet
- Whether the worksheets are good teaching
