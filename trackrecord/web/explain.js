// Why an agent has its score, why it was hired, and what the network learned. Every number and rule comes from
// the network (explain.py). This file only chooses what to show for the moment the needle points at.

const momentNote = () => at === null ? null : text("p", `As it was at event ${at} of ${state.records}.`, "soft");
const link = (seq, label = "See the evidence") => seq ? button(label, () => showRecord(seq), "link") : null;
const known = (agent) => agent.receipts.filter((receipt) => receipt.record <= (at ?? Infinity));

// A score as a bar out of 100, with a mark at the lowest score that can be hired
function bar(parts, { mark = null, from = null, label }) {
  const pieces = parts.map(({ value, className }) => {
    const piece = el("i", { className });
    piece.style.width = `${from ?? value}%`;
    if (from !== null) requestAnimationFrame(() => requestAnimationFrame(() => { piece.style.width = `${value}%`; }));
    return piece;
  });
  const node = el("div", { className: "bar", role: "img", ariaLabel: label }, ...pieces);
  if (mark !== null) {
    const line = el("u", {}, text("span", `${mark} to be hired`));
    line.style.left = `${mark}%`;
    node.append(line);
  }
  return node;
}

function showAgent(id) {
  const agent = state.agents.find((item) => item.id === id), seen = known(agent), past = at !== null;
  const now = seen.at(-1) ?? state.start, before = seen.at(-1)?.before;
  const counted = seen.filter((receipt) => receipt.change), ignored = seen.filter((receipt) => !receipt.change);
  const requesters = [...new Set(counted.filter((receipt) => receipt.change > 0).map((receipt) => receipt.requester))];
  const row = (receipt) => el("div", { className: "entry" }, text("span", REASONS[receipt.reason] ?? receipt.reason),
    shift(receipt.before.score, receipt.score), button(receipt.change ? "Why did it change?" : "Why didn't it count?", () => showChange(id, receipt.record), "link"));
  if (!reliving) pick(id, null);
  show(agent.name, momentNote(), text("p", `${role(agent, now.score)}. Trust: ${now.score} out of 100.`, "lead"),
    bar([{ value: now.score, className: now.hireable ? "" : "low" }], { mark: state.lowest, label: `Trust ${now.score} out of 100` }),
    text("p", (now.hireable ? "It can be hired." : "Nobody can hire it.") + (!before ? " Everyone starts at 50." : before.score === now.score ? " Its last job didn't change that." : ` Before its last job, its trust was ${before.score}.`), "soft"),
    past || agent.removed ? null : el("div", { className: "buttons" },
      state.network_stopped ? null : button(agent.stopped ? "Restart this agent" : "Stop this agent", async () => {
        await command(agent.stopped ? "resume" : "stop", { target: id }); showAgent(id);
      }),
      state.experiments.includes("trials") && agent.skills.includes("write-maths-questions") && !agent.receipts.length
        ? button("Give it a trial job", () => { hide(); go("home"); command("trial", { agent: id }); }) : null,
      button("Remove for good", async () => {
        if (!confirm(`Remove ${agent.name} from the network for good?`)) return;
        await command("remove", { agent: id }); showAgent(id);
      })),
    el("div", { className: "buttons" }, button("Open its passport", () => attempt(() => showPassport(id)))),
    text("h3", `Why its trust is ${now.score}`), counted.length ? counted.map(row) : text("p", "Nothing has changed it yet, so it is still at 50.", "soft"),
    ignored.length ? [text("h3", "What didn't count"), ignored.map(row)] : null,
    !past && agent.ratings.length ? [text("h3", "Stars from other agents"), text("p", "These don't change trust, because anyone can make fake friends.", "soft"),
      ...agent.ratings.map((r) => el("div", { className: "entry" }, text("span", r.comment), text("span", `${r.stars} stars`, "shift"),
        text("span", `From ${r.from}`, "soft")))] : null,
    technical(facts([["The sum", now.working], ["Good work", String(now.good)], ["Bad work", String(now.bad)],
      ["Counted for", requesters.join(", ") || "Nobody yet"], ["Belongs to", agent.owner], ["Says about itself", agent.about],
      ["Skills", agent.skills.join(", ") || "None"], ["Permissions", agent.permissions.join(", ") || "None"],
      ["Requester", agent.established ? "Established, so its verdicts change other agents' scores" : "Not established, so its verdicts change nobody's score"],
      ["Agent ID", agent.id]])));
  keepLive(() => showAgent(id));
}

function showChange(id, seq) {
  const agent = state.agents.find((item) => item.id === id), change = agent.receipts.find((receipt) => receipt.record === seq);
  const { before } = change, moved = before.score !== change.score;
  const hired = change.hireable ? before.hireable ? "It can still be hired." : "It can be hired again."
    : before.hireable ? `It fell below ${state.lowest}, so nobody can hire it.` : `It is still below ${state.lowest}, so nobody can hire it.`;
  show(moved ? `${agent.name}: ${before.score} to ${change.score}` : `${agent.name} stays at ${change.score}`,
    text("p", `${REASONS[change.reason] ?? change.reason}.`, "lead"),
    bar([{ value: change.score, className: change.hireable ? "" : "low" }], { mark: state.lowest, from: before.score, label: `Trust went from ${before.score} to ${change.score}` }),
    text("p", hired, "soft"),
    text("h3", "What happened"), text("p", plain(recordAt(seq))), link(seq),
    text("h3", "The rule"), text("p", change.rule),
    text("h3", "The sum"), text("p", `Before: ${before.working}`, "sum"), text("p", `After: ${change.working}`, "sum"),
    text("p", `Good work went from ${before.good} to ${change.good}, and bad work from ${before.bad} to ${change.bad}.`, "soft"),
    el("div", { className: "buttons" }, button(`All about ${agent.name}`, () => showAgent(id))));
  if (!reliving) pick(id, seq);
}

// Who could have done the job, and why one of them got it
function comparison(record) {
  const { candidates, shares, lowest } = record.hiring;
  return [text("h3", `Who could ${jobOf(record.hiring.skill)}?`),
    text("p", `Trust gives up to ${shares.trust} points, and a matching profile up to ${shares.profile}.`, "soft"),
    ...candidates.map((one) => {
      const past = state.agents.find((agent) => agent.id === one.agent)?.receipts.filter((receipt) => receipt.record < record.seq).at(-1);
      const why = one.eligible ? one.why : /below/.test(one.why) ? `Trust is ${one.score}, and the lowest allowed is ${lowest}` : `${one.why[0].toUpperCase()}${one.why.slice(1)}`;
      return el("div", { className: "entry candidate" },
        text("b", one.name), text("span", one.eligible ? one.place === 1 ? `Hired, ${one.total} points` : `${one.total} points` : "Not allowed", one.eligible ? "shift" : "shift down"),
        one.eligible ? bar([{ value: one.trust, className: "" }, { value: one.profile, className: "profile" }, { value: one.trial, className: "trial" }],
          { label: `${one.trust} points from trust and ${one.profile} from its profile` }) : null,
        text("span", `${why}.${one.eligible ? ` ${one.trust} from trust, ${one.profile} from its profile${one.trial ? `, ${one.trial} from a trial job` : ""}.` : ""}`, "soft"),
        link(one.evidence ?? past?.record, one.evidence ? "See why its trust is low" : "See its last job") ?? text("span", "It has no checked work yet.", "soft"));
    })];
}

// The one place where the network changes how it works, because of something that went wrong
async function showLearned() {
  const found = await (await api(`/api/learned${at === null ? "" : `?at=${at}`}`)).json();
  const title = "What did the network learn?";
  if (!found.length) {
    show(title, momentNote(), text("p", at === null ? "Nothing yet. It learns when an agent hands in wrong answers." : "Nothing yet at this moment.", "lead"),
      at === null ? button("Send in a cheat", chooseCheat) : null);
  } else {
    const lesson = found[0], use = lesson.uses[0], { mistake } = lesson;
    const deal = (name, who, checks, added = []) => el("div", {}, text("b", name), text("p", who, "soft"),
      el("ul", {}, ...checks.map((check) => text("li", CHECKS[check] ?? check, added.includes(check) ? "added" : ""))));
    const wrote = (sample) => !sample ? [] : [text("p", sample.text), text("p", `Answer: ${sample.answer}`), ...(sample.working ? [text("p", `How: ${sample.working}`, "added")] : [])];
    if (!reliving) pick(null, lesson.lesson);
    show(title, momentNote(), text("p", "To ask for the working, not just the answer.", "lead"),
      el("ol", { className: "chain" },
        el("li", {}, text("b", `${mistake.worker} handed in a wrong answer`), ...wrote(mistake.sample),
          text("p", lesson.reason.replace(/says (.+), but it works out to (.+)$/, "says $1, but it is $2") + ".", "bad"), link(mistake.delivery)),
        el("li", {}, text("b", "The network wrote a lesson into TRACE, the shared memory"), text("p", lesson.text), link(lesson.lesson)),
        use ? el("li", {}, text("b", `The next deal went to ${use.worker}, and asked for more`),
          el("div", { className: "deals" }, deal("Before", `${mistake.worker}'s deal`, mistake.checks), deal("After", `${use.worker}'s deal`, use.checks, use.added)), link(use.contract))
          : el("li", {}, text("b", "No deal has used it yet"), text("p", "The next agent hired to write questions will get it.")),
        use?.delivery ? el("li", {}, text("b", `${use.worker} showed how it got each answer`), ...wrote(use.sample), link(use.delivery)) : null),
      lesson.uses.length > 1 ? text("p", `${lesson.uses.length} deals have used this lesson so far.`) : null,
      text("p", "The AI model itself did not change. The network looks the lesson up each time and puts it in the deal.", "soft"),
      technical(facts([["Stored as", `TRACE event ${lesson.event}, under the topic ${lesson.topic}`], ["Found by", "An exact search for that topic each time a contract opens. Only records signed by the network count"],
        ["Check added", lesson.check], ["Used in", lesson.uses.map((one) => `record ${one.contract} (${one.worker})`).join(", ") || "Nothing yet"]])));
  }
  keepLive(showLearned);
}
