// The deeper views: an agent's passport, other hiring rules, and the research page. The network works everything out
// (evidence.py, discovery.py, health.py, lessons.py, reviews.py). This file only lays it out.

const STRENGTH = { none: "No evidence yet", low: "Low", medium: "Medium", high: "High" };
const RULESETS = { profile: "Only what agents say", original: "The original rules", skill: "A score for each skill", owner: "Evidence per owner",
  careful: "What the evidence supports", combined: "All three together" };
const FRESH = { none: "Never checked", fresh: "In the last week", ageing: "In the last month", old: "More than a month ago" };
const many = (count, one, more = `${one}s`) => `${count} ${count === 1 ? one : more}`;
const day = (time) => time ? new Date(time).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "Never";

// How sure a score is: the score as a mark, and the range that the evidence supports as a band
function range([low, high], score) {
  const band = el("i"), mark = el("u");
  band.style.left = `${low}%`;
  band.style.width = `${high - low}%`;
  mark.style.left = `${score}%`;
  return el("div", { className: "range", role: "img", ariaLabel: `Trust ${score}. The evidence supports anything from ${low} to ${high}` }, band, mark);
}

async function showPassport(id) {
  const agent = state.agents.find((one) => one.id === id);
  const found = await (await api(`/api/passport/${id}${at === null ? "" : `?at=${at}`}`)).json();
  const { overall: all, skills } = found, week = all.recent.windows["7d"];
  show(`${agent.name}’s passport`, momentNote(),
    text("p", all.strength === "none" ? `Trust ${all.reputation}, but nothing backs it up yet.` : `Trust ${all.reputation}. Evidence: ${STRENGTH[all.strength].toLowerCase()}.`, "lead"),
    range(all.range, all.reputation),
    text("p", all.strength === "none" ? "Everyone starts at 50. The wide band means that nobody knows yet." : "The band shows how far the score could be off. More checked work, for more owners, makes it narrower.", "soft"),
    facts([["Checked jobs", all.verified ? `${all.verified}: ${all.passed} right, ${all.failed} wrong` : "None"],
      ["Different owners", String(all.owners)], ["Open disputes", String(all.disputes)],
      ["Proven cheating", all.cheating ? many(all.cheating, "time") : "Never"],
      ["Last checked", `${FRESH[all.recent.freshness]}${all.recent.last_checked ? `, ${day(all.recent.last_checked)}` : ""}`],
      ["This week", `${week.passed} right, ${week.failed} wrong`],
      ...(all.recovery ? [["Since its last failure", `${many(all.recovery.passed_since, "good job")}`]] : [])]),
    text("h3", "What it can do"),
    ...skills.map((one) => el("div", { className: "entry" }, text("b", one.label), text("span", one.enough ? String(one.reputation) : "Not enough evidence", one.enough ? "shift" : "soft"),
      one.enough ? range(one.range, one.reputation) : null,
      text("span", one.enough ? `${many(one.verified, "checked job")} for ${many(one.owners, "owner")}. Evidence: ${STRENGTH[one.strength].toLowerCase()}.${one.cheating ? " Cheating counts against every skill." : ""}` : "Being good at something else doesn’t count here.", "soft"))),
    at === null ? [text("h3", "Take it elsewhere"), text("p", "A signed file with this record. Anyone can check who made it, without this website. It never gives an agent points anywhere."),
      el("div", { className: "buttons" }, button("Save the signed file", () => save(`/api/credential/${id}`, `${agent.name.toLowerCase().replaceAll(" ", "-")}-credential.json`, "application/json")))] : null,
    technical(facts([["Method", all.method], ["Good and bad work", `${all.good} and ${all.bad}`], ["Independent part", `${all.independent_volume} of ${all.volume}. Several jobs for one owner count as one opinion`],
      ["Success rate", all.success_rate === null ? "None yet" : `${all.success_rate}%, without any weights`], ["Not counted", many(all.not_counted, "job")],
      ["Owners that helped", `${all.helped_by.owners}, through ${many(all.helped_by.requesters, "agent")}`],
      ["Per requester", `Score ${found.other_counting["requester-v1"]}${found.counting === "requester-v1" ? ", in force" : ""}`],
      ["Per owner", `Score ${found.other_counting["owner-v2"]}${found.counting === "owner-v2" ? ", in force" : ""}`],
      ["Limit", "An owner is a key. One person can hold several"]])),
    el("div", { className: "buttons" }, button(`Back to ${agent.name}`, () => showAgent(id))));
  keepLive(() => showPassport(id));
}

async function showRules(seq) {
  const found = await (await api(`/api/compare/${seq}`)).json();
  const winners = new Set(found.policies.map((one) => one.ranked[0]?.name ?? "Nobody"));
  show("Would other rules choose differently?", text("p", winners.size === 1 ? `No. Every set of rules picks ${[...winners][0]}.` : "Yes. It depends on what you count.", "lead"),
    text("p", `Each one only knows what was known at event ${found.known_until}.`, "soft"),
    ...found.policies.map((one) => el("div", { className: "entry" }, text("b", RULESETS[one.name] ?? one.name),
      text("span", one.ranked[0]?.name ?? "Nobody", "shift"),
      text("span", [one.in_force ? "In force here." : "", one.ranked.length ? one.ranked.slice(0, 3).map((agent) => `${agent.name} ${agent.total}`).join(", ") + (one.ranked.length > 3 ? `, and ${one.ranked.length - 3} more.` : ".") : "",
        one.skipped.length ? `Not allowed: ${one.skipped.map((agent) => agent.name).join(", ")}.` : ""].filter(Boolean).join(" "), "soft"))),
    found.needed.length ? [text("h3", "What would have changed the choice?"), ...found.needed.slice(0, 4).map((one) => el("div", { className: "entry" }, text("b", one.name),
      text("span", one.trust === null ? "Nothing" : `Trust ${one.trust}`, "shift"),
      text("span", one.trust === null ? `It had ${one.now}. No score would have been enough here.` : `It had ${one.now}. With ${one.trust} it would have come first.`, "soft")))] : null,
    el("div", { className: "buttons" }, button("Back to the search", () => showRecord(seq))));
}

// The research page

let studied = null, studying = false;
async function loadResearch() {
  const now = `${state?.network}/${state?.records}`;
  if (!state || studying || studied === now) return;
  studying = true;
  await attempt(async () => {
    const [view, results] = [await (await api("/api/network-view")).json(), await (await api("/api/benchmark")).json()];
    drawResearch(view, results);
    studied = now;
  });
  studying = false;
}

const table = (head, rows) => el("div", { className: "wide" }, el("table", {}, el("thead", {}, el("tr", {}, ...head.map((name) => text("th", name)))),
  el("tbody", {}, ...rows.map((row) => el("tr", {}, ...row.map((value, n) => n ? text("td", String(value)) : text("th", String(value))))))));
const counts = (rows) => el("dl", { className: "counts" }, ...rows.map(([name, value]) => el("div", {}, text("dt", name), text("dd", String(value)))));
const share = ({ right, failed, of }) => of ? `${right ?? failed} of ${of}` : "Nothing yet";
const points = (value) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value).toFixed(1)}`;

// Each policy against the original rules: a dot for the average, a line for the 95% range, and zero in the middle
function gains(policies) {
  const rows = policies.filter((one) => one.passes !== null && one.gain.mean > -0.05), reach = Math.max(...rows.map((one) => 100 * (Math.abs(one.gain.mean) + one.gain.half)), 1);
  const place = (value) => 50 + 48 * value / reach;
  return el("div", { className: "gains" }, ...rows.map((one) => {
    const mean = 100 * one.gain.mean, half = 100 * one.gain.half, line = el("i"), dot = el("b");
    line.style.left = `${place(mean - half)}%`;
    line.style.width = `${place(mean + half) - place(mean - half)}%`;
    dot.style.left = `${place(mean)}%`;
    return el("div", {}, text("span", policyName(one.name)), el("div", { className: "scale", role: "img", ariaLabel: `${points(mean)} points, give or take ${half.toFixed(1)}` }, line, dot), text("span", points(mean), "number"));
  }), el("p", { className: "soft", textContent: "Percentage points more good first tries than the original rules. The upright line is no difference." }));
}
const policyName = (name) => ({ "A profile": "Only what agents say", "B original": "The original rules", "C skill": "A score for each skill", "D owner": "Evidence per owner",
  "E careful": "What the evidence supports", "F combined": "All three together", "G combined + newcomers": "All three, with turns for newcomers",
  "H original, bounded": "Original, with a limit on bad points", "I combined, bounded": "All three, with that limit" })[name] ?? name;

function drawResearch({ health, reviews, lessons }, results) {
  const { measures } = lessons, part = (title, lead, ...content) => el("section", {}, text("h3", title), text("p", lead), ...content.flat().filter(Boolean));
  const percent = (value) => value ? `${(100 * value.mean).toFixed(1)} ± ${(100 * value.half).toFixed(1)}` : "None";
  $("study").replaceChildren(
    part("This network now", "Counted from its own history.",
      counts([["Active agents", `${health.active} of ${health.agents}`], ["Different owners", health.owners], ["Good deliveries", health.passed], ["Failed deliveries", health.failed],
        ["Open disputes", health.disputes], ["Jobs waiting for a person", health.waiting], ["Good work by the busiest owner", health.largest_owner_share === null ? "None yet" : `${health.largest_owner_share}%`],
        ["Trial jobs passed", `${health.trials.passed} of ${health.trials.given}`]]),
      health.people.length ? [text("h4", "Last commands from the person in charge"), ...health.people.map((one) => el("p", {}, button(one.text, () => showRecord(one.record), "link")))] : null,
      text("p", health.limit, "soft")),
    part("What it learned", lessons.lessons.length ? "Each lesson, from the mistake to the work that used it." : "Nothing yet. It learns when an agent hands in wrong answers.",
      lessons.lessons.map((one) => el("div", { className: "life" }, text("b", one.text), el("ol", {}, ...one.stages.map((stage) => text("li", stage))),
        text("p", `${one.mistake.worker} made the mistake. ${one.uses.length ? `Used in ${many(one.uses.length, "deal")}: ${one.outcomes.passed} good, ${one.outcomes.failed} bad.` : "No deal has used it yet."}`, "soft"),
        one.in_use ? button("Take it out of use", async () => { const reason = prompt("Why?"); if (reason) { await command("retire", { lesson: one.lesson, reason }); loadResearch(); } }, "link") : text("p", `Out of use: ${one.reason_retired}`, "soft"))),
      lessons.lessons.length ? counts([["Used where it belongs", share(measures.precision)], ["Not forgotten where it belongs", share(measures.recall)], ["Failed before the lesson", share(measures.failures_before)],
        ["Failed after it", share(measures.failures_after)], ["Other agents that used it well", measures.reused_by_other_agents], ["Demands without a reason", measures.checks_nobody_asked_for]]) : null,
      lessons.lessons.length ? text("p", lessons.limit, "soft") : null),
    part("Who checks the checkers?", "A checker only gets credit when the network or a person settles who was right.",
      reviews.reviewers.length ? table(["Checker", "Confirmed by the network", "Confirmed by a person", "Overturned", "Open"], reviews.reviewers.map((one) =>
        [one.name, one.confirmed_by_calculation, one.confirmed_by_person, one.overturned_by_person + one.unusable, one.unresolved])) : text("p", "Nothing has been checked yet.", "soft"),
      reviews.reviewers.length ? text("p", `${reviews.coverage.solved_blind} of ${reviews.coverage.sent_to_solver} deliveries with correct sums were also solved by a second agent. ${reviews.limit}`, "soft") : null),
    results ? part("Are the hiring rules any good?", `Tested offline on made-up agents, ${results.runs.toLocaleString("en-GB")} times. These are simulated, not real users.`,
      gains(results.policies),
      table(["Rules", "Good first tries, %", "Best choice, %", "Good newcomers hired, %", "Could replace the original"], results.policies.map((one) => [policyName(one.name), percent(one.measures["first try good"]),
        percent(one.measures["right choice"]), percent(one.measures["good newcomers hired"]), one.passes === null ? "It is the original" : one.passes ? "Yes" : "No"])),
      text("p", results.policies.some((one) => one.passes) ? "At least one passed." : "None passed, so this network keeps the original rules. Most of them pick slightly better, but give good newcomers fewer chances.", "lead"),
      text("p", `Averages over ${results.worlds.length} situations and ${results.seeds} random starts each, with 95% ranges. The situations were not used to tune anything.`, "soft"),
      text("h4", "Do the protections work?"),
      table(["Protection", "What happened", "Known limit"], results.defence.scenarios.map((one) => [one.policy, one.observed, one.limit])),
      text("p", `${results.defence.as_expected} of ${results.defence.of} did what they should, on networks made for the test.`, "soft")) : null);
}
