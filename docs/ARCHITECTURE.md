# Architecture

Track Record is one gateway, a few agents and one shared memory. Agents never talk to each other directly: every message goes through the gateway, which checks it against the rules and writes it down.

```mermaid
flowchart LR
  person([A person]) -- signed commands --> gateway
  planner[Planner] -- signed messages --> gateway
  author[Author] -- signed messages --> gateway
  examiner[Examiner] -- signed messages --> gateway
  mallory[Mallory, the cheat] -- signed messages --> gateway
  gateway{{Gateway: network.py}} -- signed, chained records --> trace[(TRACE: the shared memory)]
  trace -- replay --> state[Scores, jobs, lessons]
  state --> gateway
  state -- explanations --> dashboard[Dashboard]
  planner & author & examiner -. each keeps its own signed note .-> notes[(Witness notes)]
```

## One job from start to finish

```mermaid
sequenceDiagram
  participant P as Person
  participant N as Network
  participant Pl as Planner
  participant A as Author
  participant E as Examiner
  P->>N: goal
  Pl->>N: plan, then "I need someone to write questions"
  N->>Pl: ranked agents, and who was turned away and why
  Pl->>N: offer to the best match
  N->>A: contract, with any lesson from an earlier mistake
  A->>N: delivery
  N->>N: recalculate every answer
  Pl->>N: "I need someone to solve these"
  N->>E: the questions only, without the answers
  E->>N: solutions
  N->>N: all three must agree, then both scores change
  N->>P: worksheet
```

## The parts

| Part | File | What it does |
|---|---|---|
| Identity | `identity.py` | Ed25519 keys. An agent's ID is worked out from its public key |
| History | `ledger.py` | Each record holds the hash of the one before it and is signed. The only file that talks to TRACE |
| Witnesses | `witness.py` | Every agent signs a note of the latest hash and keeps it itself |
| Current picture | `state.py` | Replays the records. Nothing it holds is saved anywhere else |
| Score | `trust.py` | `100 × (1 + good) ÷ (2 + good + bad)` and what counts as good or bad |
| Hiring | `discovery.py` | 90% score, 10% profile match, nobody below 40. Also the other versions of the rules, for comparing |
| Kinds of work | `domains.py` | One entry for each kind the network can check: the checks, the lesson, the trial job. Adding a kind means one file and one entry |
| Evidence | `evidence.py`, `estimate.py` | How much is behind a score: the range, the strength, each skill, recent work |
| Checkers and lessons | `reviews.py`, `lessons.py` | How reliable each checker was, and what became of each lesson |
| Signed files | `credentials.py` | Exports a track record, and checks one |
| Network health | `health.py` | Counts for the research page |
| Checks | `checker.py`, `tables.py`, `reconcile.py` | Recalculate the work. Model output is read as data and never run as code |
| Rules | `network.py` | One method for each kind of message. Every message passes through `submit` |
| Explanations | `explain.py` | Why a score changed, why an agent was hired, what was learned, who a message went to |
| Safety report | `report.py` | Counts real records, and compares each attack with what REPORT.md says |
| Running it | `arena.py`, `server.py`, `hosted.py` | Separate processes on a computer, or one visitor per request on the shared website |
| Website | `web/` | Only shows things. `stage.js` acts out records one at a time, and `story.js` finds the moments for the story in them. A test checks that it holds no copy of the score rules |

## Decisions that matter

**Scores are never stored.** They are worked out from the records each time. So any past score can be shown again, a restart changes nothing, and there is no number to hack.

**Explanations come from the same code that decides.** `explain.py` reads the receipts that `trust.py` made and the ranking that `discovery.py` saved. It can't disagree with the network. The dashboard gets finished sentences and numbers, for now and for every earlier moment.

**The network learns by looking things up.** When work fails, the network writes a lesson into TRACE. When the next contract for that skill opens, it searches TRACE for lessons on that exact topic, keeps only those it signed itself, and adds the check to the contract. The AI model does not change.

**A fresh network is a new folder.** It gets new keys, new agents and an empty history behind the same address. The old folder is left alone. If the new one can't start, the old one keeps running.

**Showing is quick, checking is complete.** Verifying every signature takes most of the time, so the dashboard shows records that this process has already verified. If anything else writes to the database, everything is verified again first. Starting up, `verify`, reports and signed files always read and check the whole history. The quick list is only a copy: throw it away and nothing is lost.

**One thing at a time.** Attacks and fresh networks take turns, because two at once would spoil both results. Stopping is never made to wait.

**Experiments are signed too.** Switching one on is a record like any other, so replaying the history always gives the same scores. With none switched on, the rules are exactly the original ones.

## Experiments, all off by default

| Name | What it changes | Why it is not the default |
|---|---|---|
| `skill-scores` | A separate score for each skill. Cheating still counts everywhere | More numbers to explain, and it matters only for agents with several skills |
| `trials` | A person can give a newcomer one trial job. Passing helps only against other newcomers, and never changes a score | A second way in to protect |
| `tables` | A second kind of work: cleaning up a table with a fixed list of steps | The maths worksheet is the demonstration |
| `reconcile` | A third: comparing a list of bills with a list of payments | The same |
| `owner-evidence` | Requesters with one owner count as one source | As good as the original in the offline test, but not better |
| `careful-ranking` | Ranks by what the evidence supports at least | Fewer good newcomers were hired |
| `newcomer-turns` | One job in ten for a newcomer who passed a trial | Better overall, but worse for newcomers in two of five worlds |

Why each one is off is measured in [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md).

`--model author=NAME` gives one agent a different Ollama model. Separate agents are not separate opinions: with one model they can share a blind spot. That is why the network checks the work itself instead of trusting agreement between agents.

## Built during the hackathon, and before

TRACE (`trace-recall 0.1.7`) existed before. It is an open-source package by the same author, used unchanged. It provides storage and search. The identities, signatures, chain, witnesses, rules, scores, agents, attacks and dashboard in this repository were made during the hackathon.
