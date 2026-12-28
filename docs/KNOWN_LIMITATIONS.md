# Known limitations

**Trust**

- Two trusted insiders can lift a cheat while every proven agent is away (50 → 67, and 75 at most). `owner-evidence` stops this only when they share an owner key.
- An owner is a key, not a person. One person can hold several.
- On a brand-new network one insider is enough, because somebody's first job has to count.
- Good work is limited per requester, but bad work isn't. So after hundreds of jobs for few requesters, even a reliable agent sinks. The simulator found this. A version with a limit on bad points made better first tries (+0.7 ± 0.2 points) but gave good newcomers fewer chances, so it stays in the simulator.
- The weights and the strength levels are choices. The range is a rule of thumb.

**History**

- Someone who cuts off the end of the history and deletes every agent's note isn't noticed.
- One gateway applies the rules. It can refuse messages or give wrong verdicts.
- In the demonstration every agent's note is on one computer.

**Learning**

- Fewer failures after a lesson don't prove that the lesson caused it: the agent that failed is also hired less. In a small live test of the lesson by itself, it made no difference: 8 of 8 question sets were usable first time without it, and 7 of 8 with it. Author works out its answers with code, so the lesson makes work easier to check, not more accurate.
- Lessons exist only for mistakes the network can detect by calculation.

**Evidence**

- The simulated agents are simple. Their results can't stand in for real agents.
- The live results are small samples of one model on one computer.
- The defence checks and the attacks follow scripts. They show that known tricks fail every time, not that new ones would.

**Size**

- Adding a record gets slower as the history grows, because TRACE counts its events each time.
- Starting reads and verifies everything. That takes a quarter of a second at 1,000 records, 4 seconds at 10,000 and 2 minutes at 100,000, mostly because of how TRACE reads in pages. It is not skipped, because skipping it would weaken the protection.
- The shared website stops at 1,200 events per visitor.
