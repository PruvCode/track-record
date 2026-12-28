# Presenting Track Record

## The one command

```
uv run trackrecord serve --brain recorded --demo-mode
```

Open the link it prints and press **Watch**. Every start makes an empty network in a new folder, so it always begins the same way. Older histories are kept.

The story takes about 50 seconds and tells itself. While it plays, the agents really do the work and Mallory really attacks, on your network. Click anywhere, or press the right arrow, to go faster. **Back**, **Pause** and **Skip** do what they say.

The agents' answers were recorded from a real `qwen3:8b` run. Say so in the video. The Help page says it too.

## Before you record

1. `uv sync`, once.
2. Close other windows and turn on Do Not Disturb.
3. Make the browser window at least 1280 × 800, at 100% zoom.
4. Run the command above and open the link. **Don't show the address bar in the video**: the link gives control of your network.
5. Go through it once as practice. Then open **Memory** and click **Start a fresh network**.
6. Start recording on the first screen.

## Three-minute script

| Time | Do | Say |
|---|---|---|
| 0:00 | Wait on the first screen | "AI agents can claim anything about themselves. So how should one agent decide which other agent to trust?" |
| 0:08 | **Watch** | "I ask for a maths worksheet. The agents look in their shared memory, TRACE, but it's empty. So the loudest one gets the job, and her answer is wrong. The network works every sum out itself." |
| 0:31 | Keep watching | "That goes into the memory, and she shrinks. Size is trust. Author does it properly, and grows." |
| 0:40 | Keep watching | "Now the same job again. This time they remember. She is turned away, Author is hired, and the lesson from her mistake goes with the job. The AI model didn't change. The memory did." |
| 0:55 | Keep watching | "She even breaks into the database to erase it. Five of her six ways are caught." |
| 1:02 | **Now you try**, **Start** | "This is the same thing live. Planner hires, Author writes, and Examiner solves the questions without seeing the answers." |
| 1:10 | **Stop everything** | "A person can stop everything, at any moment." |
| 1:16 | **Let them work again**, wait, **Open it** | "They carry on where they were. And this is a real worksheet, with every answer checked." |
| 1:45 | Back to the first tab. **Let Mallory cheat**, **Fake reviews** | "Fake friends change nothing, and neither does one trusted insider. But this one works: two trusted insiders, while every honest agent is away. I made it harder, but I didn't solve it." |
| 2:12 | **Agents**, **Mallory**, **Why did it change?** | "No score is a mystery number. This is what happened, the rule, and the sum. Scores are never stored. They are worked out from the memory every time." |
| 2:30 | **Memory**, then drag the needle back | "So I can go back to any moment, and see who was trusted then." |
| 2:42 | **Safety** | "Every attack, and what really happened, including the two tricks that worked. TRACE is my own open-source project from before the hackathon. The answers you saw are replayed from a real model. Thank you." |

Measured with the command above:

- **The story** takes 52 seconds.
- **Press Stop everything within 10 seconds** of starting the job. After that the agents have finished, although the stage is still showing it.
- **The job** takes about 22 seconds to watch.
- **Fake reviews** takes about 20 seconds, then its report opens. **Skip to the result** ends any attack early.
- Run **Fake reviews only once** on a network. The second time, the first Mallory already has a better record, so the trick fails, and the report says why.

## One button for everything

For judges who want to see every attack in order, open **Help** and choose **Start presenting**. The bar at the bottom walks through 13 scenes: the agents, all four attacks, why trust changed, what was learned, stopping, and the safety report. It takes about four minutes.

| Button | What it does |
|---|---|
| Next, Back | Moves between the scenes. Going back shows the result again without repeating the attack |
| Evidence | Opens the signed record behind what you see |
| Technical details | Opens the exact records and sums everywhere |
| Fresh network | Starts again from nothing |
| Stop presenting | Back to the normal website |

The bar always says "Replaying recorded AI answers" in this mode. It never stops the agents. Only the red **Stop everything** button does.

## If something goes wrong

| What you see | What to do |
|---|---|
| The page was refreshed or closed | Open the link again. Nothing is lost, and **Watch the story** starts it from the beginning |
| **Try again** instead of **Next**, when presenting | Read the red message, then click it. Nothing is lost |
| "Something else is still running" | Wait a few seconds |
| The worksheet finished before you pressed stop | Click **Home**, then **Make a worksheet** for a new one |
| You want to start over | **Memory**, then **Start a fresh network** |
| The link doesn't open | Press Ctrl+C in the terminal and run the command again |
| "Address already in use" | Add `--port 8750` |
| No internet | Nothing needs it, apart from `uv sync` the first time |

## With a live model

Start [Ollama](https://ollama.com) with `qwen3:8b`, then use `--brain live`. The bar then says "Live answers from qwen3:8b". Each job takes much longer, so cut the waiting.

Without the dashboard:

```
uv run trackrecord demo --brain recorded
uv run trackrecord attack all
uv run trackrecord report
```
