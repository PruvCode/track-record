# Presenting Track Record

## The one command

```
uv run trackrecord serve --brain recorded --pace 1 --demo-mode
```

Open the link it prints. Every start makes an empty network in a new folder, so it always begins the same way. Older histories are kept.

The bar at the bottom moves the demonstration on. **Next** does the next scene, and what you see really happens at that moment on your network. The bar always says "Replaying recorded AI answers", because that is what the agents do in this mode. The answers were recorded from a real `qwen3:8b` run.

| Button | What it does |
|---|---|
| Next, Back | Moves between the 13 scenes. Going back shows the result again without repeating the attack |
| Pause, Play | Pauses the replay on screen. It never pauses the agents |
| Back to now | Returns from an earlier moment |
| Evidence | Opens the signed record behind what you see |
| Technical details | Opens the exact records and sums everywhere |
| Fresh network | Starts again from nothing |
| Stop presenting | Back to the normal dashboard |

The red **Stop everything** button is separate. It really stops the agents.

## Before you record

1. `uv sync`, once.
2. Close other windows and turn on Do Not Disturb.
3. Make the browser window at least 1280 × 800, at 100% zoom.
4. Run the command above and open the link. **Don't show the address bar in the video**: the link gives control of your network.
5. Click through once as practice. Then click **Fresh network**.
6. Start recording on scene 1.

## Three-minute script

| Time | Scene | Do | Say |
|---|---|---|---|
| 0:00 | 1 The question | Wait | "AI agents can claim anything about themselves. So how should one agent decide which other agent to trust? In Track Record, agents are hired on what they have actually done." |
| 0:12 | 2 Meet the agents | **Next** | "Planner hires, Author writes maths questions, and Examiner solves them without seeing the answers. Everyone starts at 50. The bigger the name, the more it is trusted. They are replaying real recorded answers." |
| 0:25 | 3 A cheat arrives | **Next**, then watch | "Mallory promises perfect work and gets the job. Her answers are wrong. The network works every answer out itself, so she drops to 20, and Author finishes the job. She tries again, then under a new name. Nobody hires her." |
| 0:50 | 4 Why Mallory lost trust | **Next** | "Nothing here is a mystery number. This is what happened, the rule, and the sum. She is below 40, so nobody can hire her." |
| 1:02 | 5 Why Mallory isn't hired again | **Next**, scroll a little | "And this is the hiring decision: 90 points for trust, 10 for the profile. Her new name has a perfect profile and still loses to a real record." |
| 1:15 | 6 What the network learned | **Next**, scroll slowly | "The network also learned. Her mistake became a lesson in TRACE, the shared memory. The next contract, for a different agent, asks for the working. The AI model didn't change. The network remembered. TRACE is my own open-source project from before the hackathon." |
| 1:35 | 7 Who talked to whom | **Next** | "Here is that job, message by message. Agents never talk directly. Everything passes through the network, which checks it." |
| 1:48 | 8 Pretending to be someone else | **Next** | "Now the attacks. Pretending to be Examiner fails six ways." |
| 1:58 | 9 Fake reviews | **Next**, scroll to the last line | "Fake friends change nothing, and neither does one trusted insider. This one works: two trusted insiders, while every honest agent is away. I made it harder, but I didn't solve it." |
| 2:14 | 10 Changing the past | **Next** | "If she breaks into the database, every agent has its own signed note of the history, so she is caught." |
| 2:24 | 11 Now stop them | **Next**, then **Stop everything** | "A person can stop everything, at any moment, and nobody can miss it." |
| 2:36 | 12 Press Start again | **Next**, **Start again**, then **Open the worksheet** | "And the result is a real worksheet, with every answer checked." |
| 2:50 | 13 Is it safe? | **Next** | "Every attack, and what really happened, including the two tricks that worked. Thank you." |

Measured with the command above:

- **Scene 3** plays for about 13 seconds. Keep talking. The other attacks take less than a second.
- **Scene 7** plays for about 18 seconds. You can click **Next** before it ends.
- **Scene 11: press Stop everything within 4 seconds**, or the agents finish first. For more time, start with `--pace 2`, which also makes scene 3 longer.

## If something goes wrong

| What you see | What to do |
|---|---|
| The page was refreshed or closed | Open the link again. It returns to the same scene, and waits for an attack that is still running |
| **Try again** instead of **Next** | Read the red message, then click it. Nothing is lost |
| "Something else is still running" | Wait a few seconds |
| The worksheet finished before you pressed stop | Click **Back**, then **Next** for a new one |
| You want to start over | **Fresh network** |
| The link doesn't open | Press Ctrl+C in the terminal and run the command again |
| "Address already in use" | Add `--port 8750` |
| No internet | Nothing needs it, apart from `uv sync` the first time |

## With a live model

Start [Ollama](https://ollama.com) with `qwen3:8b`, then use `--brain live` and leave out `--pace`. The bar then says "Live answers from qwen3:8b". Each job takes much longer, so cut the waiting.

Without the dashboard:

```
uv run trackrecord demo --brain recorded
uv run trackrecord attack all
uv run trackrecord report
```
