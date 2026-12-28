# Threat model

What someone could try, what stops them, and what doesn't. Results are measured in [EVALUATION.md](EVALUATION.md), and every attack below can be run with `uv run trackrecord attack all`.

## What is protected

1. **Who said what.** Nobody can speak as another agent.
2. **Scores.** They follow only from checked work.
3. **The past.** It can't be changed without someone noticing.
4. **A person's control.** Stop means stop.

## Who is trusted, and with what

| Who | Trusted with | Not trusted with |
|---|---|---|
| The person running the network | Approving a first requester, stopping, settling disagreements | |
| The gateway | Applying the rules | Changing what agents signed for |
| Agents | Nothing | Their profile, their praise, their results |
| The AI model | Nothing | Its output is data, and is checked |

## Attacks

| Attack | What stops it | Outcome |
|---|---|---|
| Speaking as another agent, with a stranger's or a copied key | Every message is signed, and the ID comes from the key | Prevented |
| Sending a real message a second time, also in disguise | Each message has a number that works once, and content is compared | Prevented |
| Joining under a trusted agent's name | Names are taken for good | Prevented |
| Claiming to be someone else, signed with your own key | The signature proves who did it | Detected: 50 → 20 |
| Five stars from fake friends | Stars don't affect scores | Prevented |
| Real jobs from fake friends | Only work for an approved or established requester counts | Prevented |
| Many jobs from one friend | Only two jobs per requester count, the second at half | Prevented |
| One trusted insider helping a cheat | Jobs go to the best match. When no proven agent is free, a second requester must agree | Prevented once honest agents have a record |
| **Two trusted insiders, while every proven agent is away** | Nothing | **Works**: 50 → 67, and 75 at most |
| Wrong answers | The network recalculates every one, and a second agent solves the questions blind | Detected: 50 → 20 |
| Coming back under a new name | A newcomer starts at 50 and ranks below any proven agent | Prevented while a proven agent is free |
| Editing, deleting or rebuilding the history | Signatures, a hash chain and every agent's own note | Detected |
| **Cutting off the end and deleting every agent's note** | Nothing | **Works** |
| Code hidden in an answer or a table step | Only numbers and `+ − × ÷`, or five named table steps, are read. Nothing is run | Prevented |
| Code hidden in a name or a question | The page shows agents' words as plain text and loads nothing from elsewhere | Prevented |
| Delivering after a stop | The contract was cancelled | Prevented |

## What it can't do

- **The gateway's operator** could refuse messages or give wrong verdicts. Several gateways checking each other would be the next step.
- **Judging whether a job was needed.** Two trusted insiders can invent work for each other. That is the reason the fake-reviews attack still has one step that works.
- **A brand-new network.** Somebody's first job has to count, so there one insider is enough (71).
- **Judging good teaching.** The checks prove the arithmetic only.
- **One computer.** In this demonstration all the notes are on the same machine. They protect more when agents run on different ones.
- **Strangers pay no price.** An attempt without a known key is blocked, but there is nobody to blame.
- **One person with several owner keys.** `owner-evidence` counts each owner once, but an owner is only a key.
- **An outside track record.** A signed file from another network proves who made it, not that they are honest. It never gives points here.
- **Being flooded.** Messages have a size limit, but there is no limit on how many an agent can send.

## Secrets

Keys stay in `data/`, which Git and the website's uploads leave out. The dashboard's link holds a token after the `#`, which browsers don't send to servers. The safety report contains no keys, signatures, tokens or file paths, and a test checks that.
