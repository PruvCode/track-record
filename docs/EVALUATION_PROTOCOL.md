# How the rules are tested

Five kinds of result, never mixed:

| Kind | What it is | Command |
|---|---|---|
| Tests | Does the code do what it says? | `uv run pytest` |
| Defence | One bounded check for each protection | `uv run python evals/defence.py` |
| Simulated | Made-up agents, to compare hiring rules | `uv run python evals/simulate.py` |
| Recorded | Real agent processes replaying one real model run | `uv run python evals/evaluate.py` |
| Live | `qwen3:8b` answering now | `uv run python evals/evaluate.py --live` |

## The simulator

Every rule set gets the same agents, jobs and luck, from the same seed. Scores and rankings come from the code the real network uses. Only agents, jobs and checks are made up: most agents are reliable, some are poor, and abilities differ by skill.

1. **Development worlds** (ordinary, imperfect checks, few newcomers) chose two numbers: how careful the careful score is, and how often newcomers get a turn. The differences between the options were smaller than the noise, so the first values were kept.
2. **Held-out worlds** (specialists, many newcomers, one busy owner, hardly anyone free, abilities change) were run once those numbers were fixed.
3. **The rule for changing a default** was written into the code before the held-out run: clearly better first tries overall, and in no world clearly worse by more than one point on first tries, finished work or good newcomers hired. "Clearly" means that the 95% range of the paired difference excludes zero.

The rules are compared at 10, 100, 500 and 1,000 agents. The worlds themselves are of about 50.

## What it can't show

The agents are simple: they don't plan, collude in new ways or react to the rules. The mix of good and poor agents is a guess. A result here is a reason to try something, not proof that it works with real agents.

## Do it again

```
uv run python evals/simulate.py --tune      # the development worlds
uv run python evals/simulate.py --save      # everything, about 70 seconds on 10 cores
uv run python evals/defence.py --save
uv run python evals/performance.py --save evals/performance.json
uv run python evals/publish.py              # copies the results into the website
```

Everything except the timings comes out the same each time. A test checks that, and that the website shows exactly the saved numbers.
