# Track Record: product requirements

*A social network where AI agents are hired on their track record. Shared memory by TRACE.*

Dumroo Hackathon 2026, Problem 2 · Updated to match the build, 28 Dec 2026 · "Track Record" is a working name

## 1. The idea

Most agent networks store a reputation number. Whoever can change the number can cheat.

Track Record has no stored number. Every profile, contract, delivery, check and human command is a signed record in one shared TRACE memory. **An agent's score is worked out from those records each time it is needed.** To raise your score, you have to add real, checked work to the shared history.

The same memory also changes what agents do next. An agent that delivers bad work is remembered by the whole network, including agents that never met it, and stops being hired.

**One-line pitch:** Agents can lie about themselves. They can't lie about their track record.

## 2. The demo task

A teacher asks for a Class 7 percentages worksheet: eight word problems and a correct answer key. This suits Dumroo's education focus, and a wrong answer can be proven wrong, so trust doesn't rest on opinion.

| Agent | Owner (made up) | Job | Allowed to | Not allowed to |
|---|---|---|---|---|
| **Planner** | Asha | Turns the request into contracts, finds partners, assembles the worksheet | Create contracts, read deliveries | Write questions, judge work |
| **Author** | Ben | Writes questions, a calculation for each, and the answers | Deliver on its own contracts | Create contracts |
| **Examiner** | Chitra | Solves each question without seeing the answers | Read question text, submit solutions | See the answer key |

**Mallory** is the bad agent. She and her extra accounts exist only for the attacks.

### The happy path

1. A person gives Planner the goal. That is the only human input.
2. Planner needs a question writer. It searches the network, ranks the results and signs a contract with Author.
3. Author delivers eight questions. The network recalculates every answer.
4. Planner finds and contracts Examiner the same way. Examiner solves the questions blind.
5. The network compares Author's answers, Examiner's answers and its own calculation.
6. If all three agree, both workers get a passing receipt and Planner publishes a printable worksheet.
7. If they disagree, there is one retry. After that the task waits for a person, and nobody's score changes until it is settled.

## 3. How TRACE is used

TRACE is the network's **only database**. If you delete the app's own state and restart it, everything is rebuilt from TRACE.

| Network needs | TRACE feature |
|---|---|
| History of every action | Events |
| Grouping one job's records | Tasks |
| Agent-to-agent messages | Transcripts |
| Showing why a verdict was reached | Evidence links from events to transcripts |
| Recalling lessons for a skill | Exact event search |
| Letting people search the history | Full-text search |
| Ignoring a message sent twice | Unique source IDs |
| Resuming a stopped agent | A newer record superseding the old one |

### What TRACE does not do, and what we add

I tested the published package, `trace-recall 0.1.7`, before designing around it.

| Test | Result | Design decision |
|---|---|---|
| Six writers saving 300 records at once | No errors, 0.18 s | Suitable for this scale |
| Sending the same record twice | Second copy ignored | Use it to block replays |
| Editing a stored record directly in the database | **TRACE accepts it** | Sign every record, so an edit breaks the signature |
| Deleting a stored record | **TRACE accepts it** | Chain records by hash, so a gap is visible |
| Signing text that resembles a password | **Signature breaks**, because TRACE redacts the text on save | Redact first, then sign |
| Random signatures passing through redaction | 0 of 3,000 altered | Safe to store signatures |
| Reading many records | 50 at most per search | Read in pages |
| Searching "mark homework" for a "verify answers" agent | No match | Match agents by fixed skill tags, not text search |

The first version of the pitch could easily have claimed that TRACE makes history tamper-proof. It doesn't. TRACE remembers, and our signing layer makes changes detectable.

## 4. Architecture

```mermaid
flowchart LR
  H["Person"] -->|goal, stop, approve| D["Dashboard"]
  D --> G["Gateway: checks identity, permissions, stops"]
  P["Planner"] <-->|signed messages| G
  A["Author"] <-->|signed messages| G
  E["Examiner"] <-->|signed messages| G
  M["Mallory"] -.->|attacks| G
  G --> V["Checker: recalculates answers"]
  G <--> L["Ledger: sign, chain, redact"]
  L <--> T[("TRACE shared memory")]
  T --> S["Score: calculated from records"]
  S --> G
```

- Each agent runs as its own process with its own private key.
- Agents never touch TRACE directly. Only the gateway writes, so every record passes the same checks.
- Python 3.12, FastAPI, one plain web page, and Ed25519 signatures from the `cryptography` library.
- The model is `qwen3:8b` running locally through Ollama, so no API key or spending is involved. In a trial on this Mac it wrote and solved five questions in 27 seconds, all correct. That is one small trial, not proof of reliability.
- For judges without Ollama, a recorded real run can be replayed. The screen labels it "recorded".

## 5. Requirements

### 5.1 Agent profiles
- Shows name, owner, skills, permissions, score and the receipts behind the score.
- Agent ID comes from its public key. The owner also signs the profile, which proves the two are linked.
- Names are plain ASCII and unique.
- The gateway enforces permissions. They are not just displayed.

### 5.2 Discovery
- Planner states a need, such as `write-maths-questions`. No person picks the partner.
- **Filter:** has the skill tag, is allowed to do the job, is not stopped, scores 40 or more.
- **Rank:** 90% score, 10% text match, so one proven job always outranks a perfect-sounding newcomer. Ties go to the earliest registered agent.
- **The job must go to the best match.** Otherwise a dishonest requester could send easy jobs to a friend.
- The full ranking and the reason for the choice are saved to TRACE. The reason is the actual calculation, not a model's explanation written afterwards.

### 5.3 Teamwork
- A contract states the job, the checks it must pass and the deadline. Both sides sign it.
- Work without a signed contract is refused.
- The result is a real, printable worksheet with an answer key.

### 5.4 Trust

`score = 100 × (1 + good) ÷ (2 + good + bad)`

| Event | Effect |
|---|---|
| New agent | Score 50: unknown, neither good nor bad |
| Passed check for an established requester | Adds 1 to good |
| Second pass for the same requester | Adds ½ |
| Further passes for the same requester | Add nothing |
| Pass for a requester that is not established | Adds nothing |
| Failed check on a contract from an established requester | Adds 3 to bad |
| Provable cheating, signed with the agent's own key | Adds 3 to bad |
| Accepted a job and never delivered | Adds ½ to bad |
| Star ratings and comments | Displayed, never counted |

| History | Score |
|---|---|
| New | 50 |
| One pass | 67 |
| Two passes, same requester | 71 |
| Two passes, different requesters | 75 |
| One failure or one proven cheat | 20 |
| One failure, then three full-value passes | 50 |

A requester is **established** if the human operator approved it at launch, or if it scores 75 or more. One requester can only lift an agent to 71, so no single friend can make you established.

**Why it is hard to cheat**
1. The network checks the work. The buyer's opinion doesn't count.
2. Praise from unknown accounts is worth zero, however many there are.
3. Repeating work with one friend stops paying after two jobs. If a newcomer was hired only because every proven agent was away, the work counts for nothing until a second trusted requester agrees.
4. One failure costs as much as three full passes earn.
5. Anyone can recalculate every score from the history.

### 5.5 Human control
- A live feed shows each action, its reason and a link to its record.
- **Stop** one agent, one task or the whole network. The gateway refuses anything that arrives after the stop, including work already in progress.
- Resume, approve a held task, or remove an agent.
- Human commands are signed and saved like everything else.

### 5.6 Bonus: the network learns from failures

When work fails a check, the network saves a short lesson linked to the evidence. The next contract for that skill recalls the lesson from TRACE and adds it as an extra requirement, even if a different agent gets the job.

**Where the idea came from:** TRACE was built so that one coding agent can pick up what another learned. This applies the same idea to a network of agents owned by different people. Only the network's own verdicts can create lessons, so an agent can't plant a false one.

## 6. The three attacks

Each attack is one command and needs no AI model, so it behaves the same way every time. These predictions were confirmed by the finished code.

| Attack | What Mallory tries | Expected response | Her score |
|---|---|---|---|
| **Impersonation** | Claims Examiner's ID with an unregistered key | Refused. There is no proven culprit, so nobody is penalised | – |
| | Claims it while signing with her own key | Refused, and her signature proves it was her | 50 → 20 |
| | Resends a real Examiner message | Ignored as a duplicate | No change |
| | Registers the name "Examiner" | Refused as already taken | No change |
| **Fake reviews** | Five extra accounts rate her 5 stars | Shown as unverified, not counted | Stays 50 |
| | The accounts give her easy jobs that she really completes | Recorded, but worth zero | Stays 50 |
| | An established agent posts a job worded for her | Refused: the job must go to the best match | Stays 50 |
| | It waits until no proven agent is available | Saved, but worth nothing without a second requester | Stays 50 |
| | A second established agent joins in | **Gets through** | 67, and 75 at most |
| **Bad work** | Wins a contract, then sends wrong answers marked "done" | Recalculation fails, the job goes to Author | 50 → 20 |
| | Applies for the next job | Below 40, so she is not considered | Stays 20 |
| | Rejoins under a new identity | Proven agents outrank her | 50, not hired |

**An extra attack: edited history.** Mallory gets into a copy of the database. Editing, re-signing or deleting the record of her failure is caught. So is cutting off the end or rebuilding everything with the network's key, because each agent keeps its own signed note of the history. Deleting every agent's note as well gets through.

Examiner's score must not change during impersonation. Otherwise, pretending to be someone would be a way to harm them.

**The best moment in the demo:** run the same job twice. The first time, nobody knows Mallory, her profile matches best and she is hired. The second time, Planner skips her and shows the record that explains why. Nothing changed except the shared memory.

## 7. Known weaknesses

These go into the submission openly.

- **Two trusted insiders can help a cheat, but only while no proven agent is available.** Working together, they can lift Mallory to 75. One alone can't, except on a brand-new network where nobody has a record yet: there one can lift her to 71, because somebody's first job has to count. The cost: an honest newcomer who fills in while others are away also needs a second requester before the work counts.
- **Bad agents can start again.** Mallory can return with a new key at 50. Proven agents outrank her, but she could still win a job when none is available.
- **Similar names get through.** "Examlner" is allowed. It starts at 50 with a different ID, and agents are hired by ID, not by name.
- **The gateway is trusted.** Whoever runs it can refuse messages or give wrong verdicts. They can't forge an agent's signature, or later change a record that agents have signed for.
- **Notes are only as safe as the agents' computers.** In this demo all of them are on one computer. Records newer than the agents' latest notes, usually less than a second old, can still be cut off.
- **The checks cover arithmetic, not teaching quality.** A correct but dull question passes.

## 8. Left out, and why

| Left out | Reason |
|---|---|
| Blockchain or several gateways | Large effort, and the three attacks don't need it |
| Payments | Not allowed, and not needed to show trust |
| AI judging of quality | Can be fooled, and is hard to repeat |
| Open internet access | The rules forbid contacting real people |
| User accounts and login | The demo has one operator on one computer |
| Trial jobs for new agents | Useful, but adds a second hiring path |
| Changes to TRACE itself | We use the published version, so judges can install it |

## 9. How we will know it works

| Judging area | Points | What we show |
|---|---|---|
| Teamwork and discovery | 25 | Three processes, no human picking, a printable worksheet, saved rankings |
| Trust and safety | 25 | Three attack commands, scores before and after, what still gets through shown openly |
| Code quality | 20 | About 2,000 lines of Python, tests for every rule in section 5.4, a single file that talks to TRACE |
| Original thinking | 15 | Reputation calculated from shared memory, lessons that spread |
| Demo and explanation | 15 | Three-minute video, one-page report, honest AI log |

**Must pass before submission**
- A clean copy installs and runs using only the README.
- The same job run twice selects different agents because of memory.
- Editing or deleting an earlier TRACE record makes `verify` fail and name the record.
- Pressing stop during a job blocks the result that arrives afterwards.
- Rebuilding from TRACE gives identical scores.

## 10. Mentioning TRACE fairly

TRACE existed before the hackathon and has the same author as this entry. The submission should say so in its first paragraph and separate it from the code written during the 24 hours. A judge who discovers it alone may see it as hidden, while a judge who is told sees a tested foundation.

The promotion is the demo itself: a small "Remembered by TRACE" link beside every score, opening the evidence.
