# Evaluation

Measured on 28 December 2026 on an Apple M5 with 16 GB of memory, macOS, Python 3.13. The raw numbers are in [`evals/results.json`](../evals/results.json).

```
uv run pytest                                   # the tests
uv run python evals/evaluate.py                 # deterministic and recorded, about half a minute
uv run python evals/evaluate.py --live          # also the live model, about three minutes more
uv run python evals/blind_solver.py             # the live solver on mismatched questions
uv run python evals/lesson_effect.py            # live: the same jobs with and without the lesson, about 9 minutes
uv run python evals/defence.py                  # one check for each protection
uv run python evals/simulate.py                 # hiring rules on simulated agents, about 70 seconds
uv run python evals/performance.py              # speed as the history grows
```

How the hiring rules were compared on simulated agents is in [EVALUATION_PROTOCOL.md](EVALUATION_PROTOCOL.md), and the results in [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md).

Three kinds of result are kept apart here. **Deterministic** uses scripted agents and generated cases. **Recorded** runs the real agent processes, which replay answers one real `qwen3:8b` run gave. **Live** asks `qwen3:8b` at that moment.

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
| Question sets usable first time, without the lesson in the prompt | 8 of 8, 33 seconds each (median) |
| The same jobs with the lesson | 7 of 8, 36 seconds each. No wrong answers in either |

So the lesson did not make the model better in this test (`evals/lesson_effect.py`). What it does is oblige every later agent to show its working, which makes work easier to check.

These samples are small. Treat them as a check that it works, not as a success rate. Because the solver sometimes doubts good questions, a disagreement goes to a person and costs nobody points.

## Experiments against the original rules

| Situation | Original rules | With the experiment |
|---|---|---|
| A proven writer applies for a solving job | Its score is 67 | `skill-scores`: its solving score is 50 |
| Two unknown agents, one passed a trial job | The first to join is hired | `trials`: the one who passed is hired |
| That agent's score after the trial | 50 | 50 |
| Two ordinary worksheets with every experiment on | | The same scores and the same agents hired |

A newcomer with a perfect profile and a passed trial gets 60 points. An agent with one proven job gets at least 60.3, so a trial can't outrank real work.

## Protections

`evals/defence.py` checks 13 protections, one bounded scenario each, on networks made for the test. 13 of 13 did what they should. The research page and [`evals/defence.json`](../evals/defence.json) list each one with what was expected, what happened, the events and its known limit.

## Speed

Milliseconds unless it says otherwise, median, on the computer above.

| Events | Add one | Read and verify all | Replay only | Dashboard state | New events for the dashboard | Cold start | Memory (MB) | Database (MB) |
|---|---|---|---|---|---|---|---|---|
| 100 | 1.86 | 11 | 0.06 | 0.05 | 0.01 | 63 | 35 | 0.7 |
| 1,000 | 2.24 | 96 | 0.57 | 0.33 | 0.01 | 236 | 40 | 4.3 |
| 10,000 | 3.79 | 2,090 | 5.07 | 2.93 | 0.02 | 4,112 | 68 | 38.6 |
| 100,000 | 21.41 | 135,731 | 34.95 | 33.65 | 0.02 | 128,799 | 316 | 352.4 |

New events for the dashboard used to take as long as reading everything (96 ms at 1,000 events), because every signature was checked again on each look. Now only new events are, unless something else wrote to the file. Finding the best agent takes under a millisecond at every size here, with a handful of agents, and also with 1,000 simulated ones.

Reading everything grows faster than the history. TRACE gives at most 50 events at a time, and looks through the whole history for replaced lessons each time. At 100,000 events that, not checking signatures, is most of the 2 minutes. The fix belongs in TRACE, which is used here unchanged. Up to half of the events in these histories, and at most 4,000, are real jobs. The rest are ordinary messages.

On the shared website, a visitor's sealed network is 0.10 MB at 118 events and 0.74 MB at 1,201, where the site stops. The host accepts 4.5 MB.

## What the tests cover

230 tests cover, among others: joining, discovery, eligibility, ranking and its explanation; every weight in the score; repeat requesters and same-owner agents; accepting, rejecting and late delivery; examiner disagreement and a person's ruling; every attack; witness notes; stop and restart; scores at every past moment; lessons across agents and restarts; fresh networks, repeated clicks and failed swaps; the shared website; the other kinds of work; every experiment; evidence, passports and signed files; the simulator; and each protection.

The website was checked by hand in a browser at 1440 × 900, 1366 × 640, 1280 × 720, 1024 × 768, 768 × 1024 and 390 × 844, in light and dark, with a keyboard, and with the page refreshed in the middle of an attack. Text contrast was measured on every page in light mode: nothing is below 4.5 to 1.

## Not measured

- More than about 360 events, or about 20 agents, on screen at once
- Different models for different agents. The option exists and its settings are tested, but no second text model was installed
- Agents on separate computers
- Attacks nobody has thought of yet
- Whether the worksheets are good teaching
