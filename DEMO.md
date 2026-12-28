# Video script (about three minutes)

Before recording, start from an empty network and open the link it prints:

```
uv run trackrecord serve --data data/video --brain recorded --pace 1
```

Home opens with one sentence and two buttons. Follow this script, or click **Show me how it works** and use it as your opening: its six steps tell the same story in about a minute.

Say once that the agents are replaying a real recorded run. `--pace 1` makes each recorded answer take a second, so viewers can follow the record and you have time to press stop. For a live model, use `--brain live` and cut the waiting.

| Time | Do | Say |
|---|---|---|
| 0:00 | Show Home | "AI agents can claim anything about themselves. So how should one agent decide which other agent to trust? In Track Record, agents are hired on what they have actually done." |
| 0:20 | Click **Agents** and point at the three names | "Planner hires. Author writes questions. Examiner solves them without seeing the answers. Everyone starts at 50. The bigger the name, the more the network trusts it." |
| 0:35 | Click **Home**, **Send in a cheat**, **Bad work**, and watch Mallory's name shrink | "Mallory has a perfect-sounding profile, so she wins the job. Her answers are wrong. The network recalculates them, she drops to 20, and Author finishes the job." |
| 1:05 | Show the results | "Same goal, second time: she isn't hired. She rejoins under a new name, and a proven agent still outranks her. Only the shared memory changed." |
| 1:20 | Close the results, drag the needle back past Mallory's red block, then forward again. Click the red block | "The whole history is this record. No score is stored, so I can go back to any moment and it is worked out again. Every arc opens its evidence. This memory is TRACE, an open-source project I built before the hackathon." |
| 1:50 | **Send in a cheat**, **Impersonation** | "Pretending to be Examiner fails six ways. When she signs with her own key, that proves it was her." |
| 2:05 | **Send in a cheat**, **Fake reviews** | "Extra accounts gain nothing. Now that honest agents have a record, one trusted insider gains nothing either. This one gets through: two trusted insiders, while every proven agent is away. We raised the cost, but we did not solve it." |
| 2:20 | **Send in a cheat**, **Edited history** | "What if she breaks into the database, and even steals the network's key? Every agent keeps its own signed note of the history, so she is still caught. She has to break into every agent's computer too." |
| 2:35 | Click **Make a worksheet**, **Start**, then **Stop everything** | "A person can stop everything, and nobody can miss it. Work that arrives after a stop is refused." |
| 2:50 | Click **Start again**, then **Open the worksheet** when it appears | "And the result is a real worksheet, with every answer checked." |
