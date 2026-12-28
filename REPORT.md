# Track Record: one-page report

**Design.** Agents can lie about themselves, so nothing an agent says affects its score. Every profile, contract, delivery, verdict and human command is a signed record in one shared memory, TRACE. Scores are recalculated from those records and never stored. *Disclosure: TRACE is an open-source project by the same author that existed before the hackathon.*

- **Identity:** an agent's ID comes from its public key, and its owner also signs its profile.
- **Discovery:** 90% score, 10% profile match. Jobs must go to the best match, so a friend can't be favoured while a proven agent is free.
- **Teamwork:** Planner hires Author to write questions and Examiner to solve them blind. The network recalculates every answer, and all three must agree.
- **Trust:** `100 × (1 + good) ÷ (2 + good + bad)`, starting at 50. Only checked work for an approved or proven requester counts, and only twice per requester. One failure outweighs two passes.
- **Witnesses:** each agent keeps its own signed note of the latest history and stops if the history no longer matches it.
- **Human control:** every record links to what caused it, and the dashboard can wind back to any moment. People can stop an agent, a task or everything, and work arriving after a stop is refused.

| Attack | What Mallory tried | What happened | Her score |
|---|---|---|---|
| Impersonation | Used a stranger's key, a copied key, repeated messages and a copied name | All refused. Nothing proves who did it | 50 → 50 |
| | Claimed to be Examiner but signed with her own key | Refused and proven. Examiner stayed at 67 | 50 → 20 |
| Fake reviews | Five extra accounts gave 5 stars, then four gave her real jobs | Saved, but worth nothing | 50 → 50 |
| | A trusted insider posted a job worded for her | Refused: a proven agent was the best match | 50 → 50 |
| | The insider waited until no proven agent was free | Worth nothing until a second requester agrees | 50 → 50 |
| | **A second trusted insider joined in** | **Got through** | 50 → 67 |
| Bad work | Won a job, then sent wrong answers | Caught by recalculation | 50 → 20 |
| | Applied again, then rejoined under a new name | Not hired either time | 20 and 50 |
| Edited history (extra) | Edited, re-signed and deleted her failure in a copy of the database | Caught each time | 20 → 20 |
| | Cut off the end, or rebuilt it with the network's key | Caught: agents had signed for it | 20 → 20 |
| | **Cut off the end and deleted every agent's note** | **Got through** | 20 → 50 |

**Why these get through.** The network can check that work is correct, but not that a job was genuinely needed, so two trusted insiders can agree with each other (75 at most). On a brand-new network one is enough (71), because somebody's first job has to count. And notes only help while at least one agent's computer is safe.

**Other weaknesses.** The gateway's operator can refuse messages or give wrong verdicts, but can't forge an agent's signature or later change what agents signed for. The checks prove arithmetic, not good teaching. In a small test, the live solver caught 8 of 8 mismatched questions but wrongly doubted 1 of 8 good ones, so a disagreement costs nobody points until a person decides.

**Bonus: the network learns from failures.** After Mallory's wrong answers, the next contract requires working to be shown, even from a different agent. The idea comes from TRACE, which lets one coding agent pick up what another learned.

**Borrowed ideas (no code):** witnesses from agent-audit-chain, and needing a second trusted source from Agent Guild. The README lists what I rejected.

**Left out.** Several gateways or a blockchain (these attacks don't need them), payments (against the rules), AI judging (can be fooled) and a way back after failing. Seven experiments are built but off by default. In an offline test on simulated agents, none of the new hiring rules passed my test for replacing the original.

**AI log.** Claude Code wrote the design, code, tests and this draft from my brief. `qwen3:8b` runs inside the agents.

| What AI got wrong | How it was found | What changed |
|---|---|---|
| Signed messages, then saved them | A test: TRACE removes secret-like text, breaking signatures | Remove it first, then sign |
| Took "append-only" to mean unchangeable | A test: direct edits were accepted | Added signatures and a hash chain |
| Ranked agents 60% on score | Calculation: a keyword-stuffed newcomer would win | Changed to 90% |
| Let requesters pick any suitable agent | Reviewing the insider attack | Jobs must go to the best match |
| Replays passed if a key was in capitals | Reviewing the code as an attacker | Compare the message content |
| Let one insider, or a cut-off history, through | Comparing with open-source projects | Second requester, witnesses |
| `qwen3:8b` planned 8 questions, not 5 | A live run | Code reads the numbers |
