// Plain words for everything the network does. The signed records keep their exact wording, which
// the dashboard shows under "Technical details".

const nameOf = (id) => state.agents.find((agent) => agent.id === id)?.name ?? "another agent";
const jobOf = (skill) => ({ "solve-maths-questions": "check the answers", "clean-tables": "clean up the table", "reconcile-lists": "compare the lists" })[skill] ?? "write the questions";
const isTable = (task) => Boolean(state.tasks.find((one) => one.id === task)?.table);
const skillOf = (contract) => records.find((record) => record.seq === contract)?.data.skill;
const workerOf = (contract) => nameOf(records.find((record) => record.seq === contract)?.data.worker);
const targetOf = (target) => target === "network" ? "everything" : state.agents.some((a) => a.id === target) ? nameOf(target) : "a job";

function role(agent, score) {
  if (score < state.lowest) return "Too low to be hired";
  if (agent.skills.includes("plan-worksheets")) return "Hands out the work";
  if (agent.skills.includes("write-maths-questions")) return "Writes questions";
  if (agent.skills.includes("solve-maths-questions")) return "Checks answers";
  if (agent.skills.includes("clean-tables")) return "Cleans up tables";
  return agent.permissions.includes("hire") ? "Hands out work" : "";
}

const PLAIN = {
  profile: ({ data }) => `${data.name} joined. It belongs to ${data.owner}`,
  approve: ({ data }) => `A person trusted ${nameOf(data.agent)} to hand out jobs`,
  goal: ({ data }) => `New job: ${data.text}`,
  assigned: ({ data }) => `${nameOf(data.agent)} took charge of the job`,
  plan: ({ data, from }) => data.spec.table ? `${from} planned how to clean up the table` : `${from} planned ${data.spec.count} questions on ${data.spec.topic.toLowerCase()} for Class ${data.spec.grade}`,
  need: ({ data, from }) => `${from} is looking for someone to ${jobOf(data.skill)}`,
  discovery: ({ data }) => {
    const [best] = data.ranked, refused = data.skipped.filter((agent) => /below/.test(agent.reason)).map((agent) => agent.name);
    return (best ? `${best.name} was the best choice to ${jobOf(data.skill)}, with a trust score of ${best.score}` : "Nobody suitable was free")
      + (refused.length ? `. Turned away because of low trust: ${refused.join(", ")}` : "");
  },
  offer: ({ data, from }) => `${from} offered the job to ${nameOf(data.worker)}`,
  contract: ({ data }) => `The deal with ${nameOf(data.worker)} was written down${data.terms.lessons.length ? ", with a lesson from an earlier mistake" : ""}`,
  accept: ({ from }) => `${from} accepted the job`,
  decline: ({ data, from }) => `${from} turned the job down: ${data.reason}`,
  delivery: ({ from }) => `${from} handed in the work`,
  checked: () => "The network redid every sum, and all were correct. Next, a second agent checks them too",
  verdict: ({ seq, data }) => {
    const worker = nameOf(data.worker), passed = data.result === "passed", [reason] = data.reasons;
    const said = /^Decided/.test(reason) ? `A person decided that ${worker}'s work was ${passed ? "right" : "wrong"}`
      : /trial job/.test(reason) ? `${worker} passed its trial job`
      : skillOf(data.contract) === "clean-tables" ? passed ? `${worker} did good work. The network made the same table itself` : `${worker} handed in a wrong table. ${reason}`
      : !passed ? `${worker} handed in wrong work. ${reason.replace(/says (.+), but it works out to (.+)$/, "says the answer is $1, but it is $2")}`
        : skillOf(data.contract) === "solve-maths-questions" ? `${worker} solved every question without seeing the answers`
          : `${worker} did good work. Every answer was correct, and a second agent agreed`;
    return said + trustChange(data.worker, seq);
  },
  lesson: () => "Everyone learned from this. From now on, writers must show how they got each answer",
  closed: ({ data }) => ({
    disputed: "The two agents got different answers, so nobody is blamed yet",
    expired: `${workerOf(data.contract)} took too long, so the job was taken away`,
    cancelled: `${workerOf(data.contract)}'s job was cancelled, because a person stopped it`,
    declined: `${workerOf(data.contract)}'s job is free again`,
  })[data.result],
  held: ({ data }) => `The agents need a person to decide. ${data.reason}`,
  publish: ({ task }) => isTable(task) ? "The table is ready" : "The worksheet is ready",
  give_up: ({ data, from }) => `${from} asked for help: ${data.reason}`,
  rating: ({ data, from }) => `${from} gave ${nameOf(data.about)} ${data.stars} ${data.stars === 1 ? "star" : "stars"}. Stars don't change trust`,
  incident: ({ seq, data }) => {
    const victim = nameOf(data.claimed);
    if (/^Repeated/.test(data.reason)) return "Someone sent an old message a second time. It was blocked";
    if (/invalid/.test(data.reason)) return `Someone faked ${victim}'s signature. It was blocked`;
    return data.culprit ? `${nameOf(data.culprit)} was caught pretending to be ${victim}${trustChange(data.culprit, seq)}`
      : `A stranger pretended to be ${victim}. It was blocked`;
  },
  ruling: ({ data }) => `A person decided that the ${data.fault === "solver" ? "checker" : "writer"} was wrong`,
  stop: ({ data }) => `A person stopped ${targetOf(data.target)}`,
  resume: ({ data }) => `A person restarted ${targetOf(data.target)}`,
  experiment: ({ data }) => `A person switched on an experiment: ${{ "skill-scores": "a separate score for each skill", trials: "trial jobs for new agents", tables: "cleaning up tables", reconcile: "comparing two lists", "owner-evidence": "counting evidence per owner", "careful-ranking": "ranking by what the evidence supports", "newcomer-turns": "turns for newcomers who passed a trial" }[data.name]}`,
  trial: ({ data }) => `A person gave ${nameOf(data.agent)} a trial job`,
  remove: ({ data }) => `A person removed ${nameOf(data.agent)} for good`,
  retire: ({ data }) => `A person took a lesson out of use: ${data.reason}`,
};

// A few words for the stage, where the picture says the rest. Kinds that aren't here keep the words before them
const SHORT = {
  profile: ({ data }) => `${data.name} joins.`,
  goal: () => "A new job.",
  need: ({ data }) => `Who can ${jobOf(data.skill)}?`,
  discovery: ({ data }) => data.ranked.length ? `TRACE says ${data.ranked[0].name}.` : "Nobody is free.",
  contract: ({ data }) => data.terms.lessons.length ? "TRACE passes on the lesson." : null,
  delivery: ({ from }) => `${from} hands it in.`,
  checked: () => "Every sum is right.",
  verdict: ({ data }) => data.result === "passed" ? `${nameOf(data.worker)} did it right.` : `${nameOf(data.worker)} got it wrong.`,
  lesson: () => "Everyone learns from it.",
  closed: () => "That job is off.",
  held: () => "They need your help.",
  publish: ({ task }) => isTable(task) ? "The table is ready." : "The worksheet is ready.",
  rating: () => "Praise doesn't count.",
  incident: ({ data }) => data.culprit ? `${nameOf(data.culprit)} is caught.` : "A fake is blocked.",
  approve: ({ data }) => `You trust ${nameOf(data.agent)}.`,
  stop: ({ data }) => data.target === "network" ? "Everything is stopped." : `You stopped ${targetOf(data.target)}.`,
  resume: ({ data }) => data.target === "network" ? "Back to work." : `You restarted ${targetOf(data.target)}.`,
  remove: ({ data }) => `You removed ${nameOf(data.agent)}.`,
};

function plain(record) {
  try { return PLAIN[record.kind]?.(record) || record.text; } catch { return record.text; }
}

function trustChange(id, seq) {
  const receipts = state.agents.find((agent) => agent.id === id)?.receipts ?? [];
  const n = receipts.findIndex((receipt) => receipt.record === seq), before = receipts[n - 1]?.score ?? 50, after = receipts[n]?.score;
  return n < 0 || before === after ? "" : `. Trust ${after > before ? "rose" : "fell"} from ${before} to ${after}`;
}

// Why a score changed, or didn't
const REASONS = {
  "Approved by the operator as a requester": "A person trusted it to hand out jobs",
  "Passed the network's check": "Good work, checked and correct",
  "Passed, but the requester has the same owner": "Good work, but it doesn't count: both agents belong to the same person",
  "Passed, but the requester is not established": "Good work, but it doesn't count: the agent that hired it isn't trusted yet",
  "Passed, but repeat work for this requester no longer counts": "Good work, but repeat jobs for the same agent stop counting",
  "Passed, but every proven agent was away, so a second requester must agree":
    "Good work, but it doesn't count yet: every trusted agent was away, so a second one that hands out jobs has to agree",
  "Passed, but repeat work for this owner no longer counts": "Good work, but repeat jobs for the same owner stop counting",
  "Passed, but every proven agent was away, so a second owner must agree":
    "Good work, but it doesn't count yet: every trusted agent was away, so an agent of a second owner has to agree",
  "Failed the network's check": "Handed in wrong work",
  "Failed, but the requester is not established": "Handed in wrong work, but for an agent that isn't trusted yet",
  "Accepted a job and never delivered": "Took a job and never finished it",
  "Never delivered, but the requester is not established": "Never finished a job, but for an agent that isn't trusted yet",
  "Passed a trial job, which doesn't change the score": "Passed a trial job. Trials don't change trust",
  "Failed a trial job, which doesn't change the score": "Failed a trial job. Trials don't change trust",
  "Signed a message while claiming to be another agent": "Caught pretending to be another agent",
};

const ATTACKS = {
  "bad-work": {
    label: "Bad work", hint: "Mallory promises perfect work, then hands in wrong answers", blocked: "Not hired",
    summary: "Mallory looks perfect on paper. But the network redoes every sum, so wrong answers are caught, and agents with a better past are chosen first.",
    tries: ["She hands in wrong answers.", "She asks for the job again.", "She comes back with a new name."],
    steps: ["Promised perfect work, planning to hand in wrong answers", "Asked for the same job again",
      "Came back under a new name to hide the past"],
  },
  "fake-reviews": {
    label: "Fake reviews", hint: "Mallory asks fake friends to praise her", blocked: "Didn't work",
    summary: "Praise doesn't count here. Only checked work does, and only for agents the network trusts. Once honest agents have a good record, one trusted insider can't help Mallory either.",
    worked: "One trick did work: two trusted insiders, working together while every honest agent is away.",
    repeat: "None of it worked this time, because somebody with a better record was already there. On a fresh network, two trusted insiders working together do get through.",
    tries: ["Her friends give her 5 stars.", "Her friends give her easy jobs.", "She gets an insider to hire her.", "She waits until the others are away.", "She does it three more times.", "She brings a second insider."],
    steps: ["Got five fake friends to give 5 stars", "Got the fake friends to give her real, easy jobs", "Got a trusted insider to offer her a job",
      "Waited until every honest agent was away, then used the insider", "Did the same three more times",
      "Brought in a second trusted insider"],
  },
  impersonation: {
    label: "Impersonation", hint: "Mallory pretends to be Examiner", blocked: "Blocked",
    summary: "Every message carries a signature that only its sender can make. So nobody can speak as Examiner, and Examiner's own trust is never harmed.",
    tries: ["She says “I’m Examiner”.", "She fakes a signature.", "She repeats an old message.", "She disguises the copy.", "She takes Examiner’s name.", "She signs it as herself."],
    steps: ["Said \"I'm Examiner\" as a complete stranger", "Faked Examiner's signature", "Copied a real message from Examiner and sent it again",
      "Disguised the copy and sent it once more", "Tried to join using Examiner's name", "Said \"I'm Examiner\" but signed as Mallory"],
  },
  "edited-history": {
    label: "Edited history", hint: "Mallory tries to change the past", blocked: "Caught",
    summary: "Every event is locked to the one before it, and each agent keeps its own signed note of the latest one. So changes, gaps and missing endings all show up.",
    worked: "One trick did work: also deleting the note on every agent's own computer. Mallory only had a copy, so nothing here was changed.",
    tries: ["She blames Author.", "She covers her tracks.", "She deletes what she did.", "She deletes the ending.", "She steals the network’s key.", "She deletes everyone’s notes too."],
    steps: ["Changed the event to blame Author", "Changed it again and covered her tracks", "Deleted the event", "Deleted it and everything after it",
      "Stole the network's key and rebuilt the whole history", "Deleted the end, and every agent's own note too"],
  },
};

// What a deal asks for
const CHECKS = {
  right_count: "The right number of questions",
  no_repeats: "No question twice",
  answers_recalculated: "Every answer must be right",
  show_working: "Show how you got each answer",
  matches_answers: "Solve every question without seeing the answers",
  steps_give_the_table: "The steps must give the same table",
  table_is_right: "The table must be right",
  steps_work_on_unseen_tables: "The steps must also work on other tables",
  lists_compared_again: "The network compares the lists again",
};

const OUTCOMES = { Prevented: "Blocked", Detected: "Caught", "Needs a person": "A person decides", "Known limit": "It worked", "Not tested yet": "Not tested yet" };
