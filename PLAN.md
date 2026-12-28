# Track Record: plan of action

**Deadline: 28 Dec, 7:00 PM IST.** This plan was written at 11:20 PM on 27 Dec, with about 19 hours 40 minutes left. The target is to submit by 5:00 PM, leaving two hours spare.

The times are latest finish times. Each stage ends with something that works, so there is always a version that can be submitted.

## Build order

| # | Stage | Done when | Finish by |
|---|---|---|---|
| 1 | **Ledger.** Keys, redact, sign, chain, save to TRACE, verify | Editing or deleting an earlier record is caught by a test | 1:00 AM |
| 2 | **Trust.** Profiles, permissions, score calculated from records | Every row of the PRD score table is a passing test | 2:00 AM |
| | *Sleep* | | 8:30 AM |
| 3 | **Teamwork.** Gateway, discovery, contracts, checker, three agents | One command produces a worksheet with no human picking | 11:00 AM |
| 4 | **Attacks.** One command each, with a before-and-after report | All three run on a clean copy without an AI model | 12:30 PM |
| 5 | **Dashboard.** Feed, profiles, rankings, stop buttons, evidence links | Stop blocks work already in progress | 2:30 PM |
| 6 | **Bonus.** Lessons from failures | A lesson from one agent appears in another's contract | 3:15 PM |
| 7 | **Submission.** README, one-page report, AI log, video | A clean copy works using only the README | 4:30 PM |
| 8 | **Final check and submit** | No keys or private data in the files | 5:00 PM |

**If time runs short, cut in this order:** the bonus, dashboard styling, the recorded replay. Never cut the attacks, the stop button or the tests.

## Files

```
trackrecord/
  ledger.py      sign, chain, redact; the only file that talks to TRACE
  trust.py       score rules
  registry.py    profiles, permissions, discovery
  checker.py     recalculates answers safely
  gateway.py     API, contracts, stop controls
  agents.py      Planner, Author, Examiner
  attacks.py     Mallory
  cli.py         demo, attack, verify, serve
  web/           dashboard
tests/
README.md  REPORT.md  AI_LOG.md
```

## Commands for the judges

```
uv sync
uv run trackrecord demo
uv run trackrecord attack impersonation
uv run trackrecord attack fake-reviews
uv run trackrecord attack bad-work
uv run trackrecord verify
uv run trackrecord serve
```

## Who does what

**Claude:** code, tests, attack runs, first drafts of the README and report.

**You:**
- Approve the idea and the name.
- Read each stage as it lands. Finalists must explain the code and change it live, so this matters as much as the build.
- Record the video in your own voice.
- Submit the entry.

## Demo video, three minutes

| Time | Show |
|---|---|
| 0:00 | The problem: agents can lie about themselves |
| 0:20 | Three agents find each other and make a worksheet |
| 1:00 | Bad work: Mallory is hired, caught, and skipped on the second run |
| 1:40 | Impersonation and fake reviews, including the insider weakness |
| 2:20 | Click a score to open its evidence in TRACE, then press stop |
| 2:45 | What we left out, and why |

## Risks

| Risk | Response |
|---|---|
| The local model writes a bad question | One retry, then a person decides. Recorded real run as a backup |
| TRACE's Python functions change | Pin version 0.1.7 and keep all calls in one file |
| Judges don't have Ollama | Attacks don't need it, and the recorded run covers the demo |
| The entry looks like an advert for TRACE | State the connection early and lead with the agents |

## Preparing for the live call

Practise these likely requests:
1. Change the failure penalty from 3 to 5.
2. Add a new skill and an agent that offers it.
3. Raise the minimum score for being hired.
4. Add a fourth attack.

## AI log, first entries

| Used AI for | What went wrong | What changed |
|---|---|---|
| Researching TRACE and drafting this design | The obvious plan was to sign a message and save it. A test showed that TRACE's redaction can break the signature | Redact first, then sign |
| Same | TRACE's history was described as append-only. A test showed that direct edits and deletions are accepted | Added signatures and a hash chain |
| Designing the score | Shrinking rewards for repeat jobs still let one helper lift a cheat to 85 over 50 jobs | Only the first two jobs per requester count, which limits it to 71 |
