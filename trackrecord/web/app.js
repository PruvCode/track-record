// The dashboard. Agents choose their own names and text, so everything is shown with
// textContent and never as HTML.
const token = location.hash.slice(1);
const $ = (id) => document.getElementById(id);
let state = null, records = [], found = null, view = "key";

// Small helpers

function el(tag, options = {}, ...children) {
  const node = Object.assign(document.createElement(tag), options);
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}

function svg(tag, attributes, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

function button(label, onclick, className = "button") {
  return el("button", { type: "button", textContent: label, className, onclick });
}

const text = (tag, textContent, className = "") => el(tag, { textContent, className });
const recordAt = (seq) => records.find((record) => record.seq === seq);

// On the shared website, every visitor has a network of their own. This browser keeps it, sealed so that it
// can't be read or edited here, and sends it along with each request. One request at a time, so none is lost.
const hosted = "hosted" in document.documentElement.dataset;
let room = null, queue = Promise.resolve();
try { room = localStorage.getItem("room"); } catch { /* private browsing */ }

function keepRoom(next) {
  room = next;
  try { if (next) localStorage.setItem("room", next); else localStorage.removeItem("room"); } catch { /* kept until the page closes */ }
}

async function visit(path, body) {
  const response = await fetch("/api/room", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path, body, room }),
  });
  if (response.status === 410) { keepRoom(null); location.reload(); }
  if (!response.ok) return response;
  const reply = await response.json();
  if (reply.room) keepRoom(reply.room);
  return new Response(reply.body, { status: reply.status, headers: { "Content-Type": reply.type } });
}

function send(path, body) {
  if (hosted) return queue = queue.catch(() => {}).then(() => visit(path, body));
  return fetch(path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "X-Operator-Token": token },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

async function api(path, body) {
  const response = await send(path, body);
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.reason || error.detail || "The network did not answer.");
  }
  return response;
}

const say = (message) => { if ($("message").textContent !== message) $("message").textContent = message; };

async function attempt(action) {
  try { say(""); await action(); } catch (error) { say(error.message); }
}

const command = (kind, data) => attempt(async () => {
  wind(null);
  finished = null;
  await api("/api/operator", { kind, data });
  await refresh();
});

// The cast: every name is as big as its score

const rows = new Map();

function splitAgents() {
  const busy = new Set(state.tasks.flatMap((task) => task.contracts.flatMap((c) => [c.requester, c.worker])));
  const hired = (agent, n) => n < 3 || busy.has(agent.id) || agent.receipts.length;
  return [state.agents.filter(hired), state.agents.filter((agent, n) => !hired(agent, n))];
}

// ``at`` is the record being looked back at, or null for now. Nothing extra is loaded to go back in
// time: a score is worked out from the records before it, so every past score is already known
let at = null;
const scoreAt = (agent, seq) => agent.receipts.filter((receipt) => receipt.record <= seq).at(-1)?.score ?? 50;
const joinedAt = (agent) => records.find((r) => r.kind === "profile" && r.envelope.body.agent === agent.id)?.seq ?? 1;

function drawNames() {
  const [cast, bench] = splitAgents(), list = $("names");
  for (const agent of cast) {
    if (!rows.has(agent.id)) {
      const name = button(agent.name, () => showAgent(agent.id), /^[AVWY]/.test(agent.name) ? "name slanted" : "name"), side = el("div", { className: "side" });
      const row = el("li", {}, name, side);
      row.onpointerenter = () => { hovered = agent.id; drawDisc(); };
      row.onpointerleave = () => { hovered = null; drawDisc(); };
      rows.set(agent.id, { row, name, side });
      list.append(row);
    }
    const { row, name, side } = rows.get(agent.id), alone = agent.stopped && !state.network_stopped;
    const past = at !== null, score = past ? scoreAt(agent, at) : agent.score;
    row.className = past && joinedAt(agent) > at ? "absent" : !past && (alone || agent.removed) ? "gone" : "";
    name.classList.toggle("low", score < 40);
    side.replaceChildren(text("b", `Trust ${score}`), text("span", role(agent, score)), ...(past ? [] : agent.removed ? [text("span", "Removed")] : state.network_stopped ? []
      : [button(agent.stopped ? "Restart" : "Stop", () => command(agent.stopped ? "resume" : "stop", { target: agent.id }), "")]));
  }
  $("bench").replaceChildren(...(bench.length ? ["Waiting for a first job", ...bench.map((agent) => button(agent.name, () => showAgent(agent.id), ""))] : []));

  $("bench").className = at === null ? "" : "absent";

  // The largest type that fits both the column and the height
  const narrow = matchMedia("(max-width: 820px)").matches, wide = list.clientWidth - (narrow ? 130 : 165);
  const tall = narrow ? 420 : list.clientHeight - 16;
  const height = (seq) => cast.reduce((sum, agent) => sum + Math.max(scoreAt(agent, seq), 40), 0);
  const total = Math.max(height(Infinity), at === null ? 0 : height(at));
  const unit = Math.max(0.4, Math.min(2.4, tall / total / 0.94, ...cast.map((agent) => wide / (Math.max(agent.score, 72) * agent.name.length * 0.52))));
  for (const agent of cast) rows.get(agent.id).name.style.fontSize = `${(scoreAt(agent, at ?? Infinity) * unit).toFixed(1)}px`;
  // Settle the first sizes before switching the animation on, so only later changes of score move
  if (!list.classList.contains("placed")) { void list.offsetHeight; list.classList.add("placed"); }
}

// The record: a ring for each agent, an arc for each job, and a needle at the latest event

const SWEEP = 326;  // degrees used by the history. The rest leaves room for names
let needle = 0, span = 0, hovered = null, picked = null, turning = false;

function turn() {
  if (turning) return;
  span ||= state.records;
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let before = performance.now();
  const step = (now) => {
    const share = 1 - Math.exp(-(now - before) / 220);
    before = now;
    const near = (value, goal) => still || Math.abs(goal - value) < 0.05 ? goal : value + (goal - value) * share;
    needle = near(needle, at ?? state.records); span = near(span, state.records);
    drawDisc();
    turning = needle !== (at ?? state.records) || span !== state.records;
    if (turning) requestAnimationFrame(step);
  };
  turning = true;
  step(before);
}

function drawDisc() {
  const [cast] = splitAgents(), gap = Math.min(92, 316 / cast.length);
  const angle = (seq) => SWEEP * Math.min(seq, needle) / Math.max(span, 30);
  const radius = new Map(cast.map((agent, n) => [agent.id, 484 - gap * (n + 0.5)]));
  const weight = (score) => Math.max(2, gap * 0.92 * score / 100);
  const point = (r, turn) => `${(r * Math.sin(turn * Math.PI / 180)).toFixed(2)} ${(-r * Math.cos(turn * Math.PI / 180)).toFixed(2)}`;
  const arc = (className, r, from, to, width) => svg("path", { class: className, "stroke-width": width.toFixed(1),
    d: `M${point(r, from)}A${r} ${r} 0 ${to - from > 180 ? 1 : 0} 1 ${point(r, Math.max(to, from + 0.1))}` });
  const spoke = (className, from, to, turn) => svg("path", { class: className, d: `M${point(from, turn)}L${point(to, turn)}` });
  const clickable = (node, seq) => {
    node.append(svg("title", {}, recordAt(seq) ? plain(recordAt(seq)) : ""));
    node.onclick = () => showRecord(seq);
    return node;
  };

  // A job ends with the record that judged or closed it
  const contracts = state.tasks.flatMap((task) => task.contracts).filter((contract) => contract.id < needle);
  const ends = new Map(records.filter((r) => ["verdict", "closed"].includes(r.kind)).map((r) => [r.data.contract, r]));
  const judged = new Set([...ends.values()].map((record) => record.seq));
  const size = Math.min(21, gap * 0.62);

  const rings = cast.map((agent) => {
    const r = radius.get(agent.id), parts = [svg("circle", { class: "guide", r })];
    let from = joinedAt(agent), score = 50;
    for (const receipt of [...agent.receipts, { record: Infinity, score: 0 }]) {
      if (from < needle) parts.push(arc(score < 40 ? "groove fallen" : "groove", r, angle(from), angle(receipt.record), weight(score)));
      if (receipt.record > needle) break;
      from = receipt.record;
      score = receipt.score;
    }
    for (const { id, worker } of contracts.filter((contract) => contract.worker === agent.id)) {
      const end = ends.get(id), seen = end && end.seq <= needle;
      const cost = agent.receipts.find((receipt) => receipt.record === end?.seq)?.change < 0;
      const result = !seen ? "" : cost ? "failed" : end.data.result === "passed" ? "passed" : "";
      parts.push(clickable(arc(`job ${result}`, radius.get(worker), angle(id), angle(end?.seq ?? Infinity), weight(scoreAt(agent, id - 1))), end?.seq ?? id));
    }
    for (const receipt of agent.receipts.filter((one) => one.change < 0 && !judged.has(one.record) && one.record <= needle)) {
      parts.push(clickable(arc("job failed", r, angle(receipt.record) - 2, angle(receipt.record) + 2, gap * 0.92), receipt.record));
    }
    parts.push(svg("text", { x: -9, y: -r + size * 0.36, "font-size": size }, agent.name));
    return svg("g", { class: agent.id === hovered ? "ring on" : "ring" }, ...parts);
  });
  const hires = contracts.map(({ id, requester, worker }) => spoke("hire", radius.get(requester), radius.get(worker), angle(id)));
  $("disc").setAttribute("class", hovered && radius.has(hovered) ? "dim" : "");
  $("rings").replaceChildren(svg("circle", { class: "plate", r: 500 }), ...rings, ...hires,
    ...(picked ? [spoke("pick", 150, 500, angle(picked))] : []));
  $("arm").setAttribute("transform", `rotate(${angle(needle).toFixed(2)})`);
  $("count").textContent = Math.round(needle);
}

// Going back in time: drag the needle, use the arrow keys on it, or play the history from the start

let playing = 0;

function wind(seq) {
  clearTimeout(playing);
  playing = 0;
  if (state && seq !== at) moveTo(seq);
  drawPlayer();
}

function moveTo(seq) {
  if (at === null) hide();
  at = seq === null || seq >= state.records ? null : Math.max(1, seq);
  drawNames(); drawMoment(); turn();
}

function playback(until = Infinity) {
  if (playing) { wind(at); return; }
  const pause = (r) => LOUD.has(r?.kind) ? 1000 : KEY_MOMENTS.has(r?.kind) ? 350 : 50;
  const hurry = Math.min(1, 35000 / records.reduce((sum, r) => sum + pause(r), 0));  // never longer than 35 seconds
  const next = () => {
    if (at === null || at >= until) { wind(at); return; }
    playing = setTimeout(() => { moveTo(at + 1); next(); if (guide) drawGuide(); }, pause(recordAt(at)) * hurry);
  };
  if (at === null) { moveTo(1); playing = setTimeout(next, 1200); }  // let the needle travel back first
  else next();
  drawPlayer();
}

function drawPlayer() {
  $("play").textContent = playing ? "Pause" : at === null ? "Play the story" : "Play";
  $("now").hidden = at === null || Boolean(playing);
  if (guide) drawGuide();
}

function drawMoment() {
  const past = at !== null, seq = at ?? state.records;
  const latest = past ? records.findLast((r) => r.seq <= at && KEY_MOMENTS.has(r.kind)) ?? recordAt(at) : null;
  // While the agents are busy, say what they are doing. Otherwise, say what this page is
  const busy = !past && !guide && (attacking || state.tasks.some((task) => task.status === "open" && !task.stopped)) && !state.network_stopped;
  const news = busy ? records.findLast((r) => KEY_MOMENTS.has(r.kind) && r.kind !== "lesson") : latest;
  const done = finished && !past && !busy && !guide;
  $("headline").textContent = !guide && news ? plain(news) : done ? finished.text
    : state.network_stopped ? "You stopped everything. The agents can't do anything until you let them."
      : "AI agents hire each other here. The bigger the name, the more it can be trusted.";
  $("headline").classList.toggle("low", !guide && Boolean(news) && isBad(news));
  $("moment").textContent = past && !guide ? `Event ${at} of ${state.records}, ${new Date(recordAt(at)?.at).toLocaleTimeString()}`
    : busy ? "Happening now. Watch the names and the circle." : "";
  $("key").hidden = Boolean($("moment").textContent);
  $("next").hidden = !done;
  if (done) $("next").textContent = finished.label;
  $("arm").setAttribute("aria-valuemax", state.records);
  $("arm").setAttribute("aria-valuenow", seq);
  $("arm").setAttribute("aria-valuetext", past && recordAt(at) ? `Event ${at}: ${plain(recordAt(at))}` : `Now, event ${seq}`);
}

let grip = 0, pulled = 0;  // where the pointer was, and how far round it has pulled the needle

function pointerAngle(event) {
  const box = $("disc").getBoundingClientRect();
  return Math.atan2(event.clientX - box.x - box.width / 2, box.y + box.height / 2 - event.clientY) * 180 / Math.PI;
}

$("arm").onpointerdown = (event) => {
  event.preventDefault();
  if (!state) return;
  grip = pointerAngle(event);
  pulled = SWEEP * (at ?? state.records) / Math.max(span, 30);
  $("arm").focus({ preventScroll: true });
  $("arm").setPointerCapture(event.pointerId);
};
$("arm").onpointermove = (event) => {
  if (!state || !$("arm").hasPointerCapture(event.pointerId)) return;
  // Follow the turn rather than the position, so the needle can't jump across the gap at the top
  const angle = pointerAngle(event);
  pulled += (angle - grip + 540) % 360 - 180;
  grip = angle;
  const seq = Math.round(pulled / SWEEP * Math.max(span, 30));
  wind(seq >= state.records ? null : Math.max(1, seq));
};
$("arm").onkeydown = (event) => {
  const now = at ?? state?.records, moves = { ArrowLeft: now - 1, ArrowDown: now - 1, ArrowRight: now + 1, ArrowUp: now + 1,
    PageDown: now - 10, PageUp: now + 10, Home: 1, End: Infinity };
  if (!state || !(event.key in moves)) return;
  event.preventDefault();
  wind(moves[event.key] >= state.records ? null : Math.max(1, moves[event.key]));
};
$("play").onclick = () => { if (state) { endGuide(); playback(); } };
$("now").onclick = () => wind(null);

// Tasks

const WRITE = "write-maths-questions", SOLVE = "solve-maths-questions";
const STEPS = ["Planned", "Writer hired", "Answers checked", "Second check", "Ready"];

function progress(task) {
  const latest = (skill) => task.contracts.filter((c) => c.skill === skill).at(-1)?.status;
  const writer = latest(WRITE);
  if (task.status === "done") return 5;
  if (writer === "passed") return 4;
  if (writer === "delivered") return 3;
  if (["offered", "accepted"].includes(writer)) return 2;
  return task.planned ? 1 : 0;
}

function drawTasks() {
  if (!state.tasks.length) {
    $("tasks").replaceChildren(text("p", "None yet. Give the agents a job, and they will find each other.", "empty"));
    return;
  }
  $("tasks").replaceChildren(...[...state.tasks].reverse().slice(0, 5).map((task, n) => {
    const reached = progress(task), open = task.status === "open";
    const status = open && (task.stopped || state.network_stopped) ? "Stopped by you" : { open: "In progress", done: "Finished", held: "Waiting for you" }[task.status];
    return el("article", { className: "task" }, text("h3", task.goal),
      el("p", { className: "status" }, text("b", status), task.why ? `. ${task.why}` : `. ${task.owner} is in charge`),
      n ? null : el("ol", { className: "steps" }, ...STEPS.map((label, step) =>
        el("li", { textContent: label, className: step < reached ? "done" : step === reached && open ? "now" : "",
          ariaLabel: `${label}: ${step < reached ? "done" : "not yet"}` }))),
      el("div", { className: "buttons" },
        task.status === "done" ? button("Open worksheet", () => openWorksheet(task.id), "button") : null,
        open ? button(task.stopped ? "Restart job" : "Stop job", () => command(task.stopped ? "resume" : "stop", { target: task.id })) : null,
        task.disputed ? button("The writer was wrong", () => command("ruling", { task: task.id, fault: "writer" })) : null,
        task.disputed ? button("The checker was wrong", () => command("ruling", { task: task.id, fault: "solver" })) : null,
        task.status === "held" ? button("Try again", () => command("resume", { target: task.id })) : null));
  }));
}

function openWorksheet(task) {
  const tab = window.open("", "_blank");
  attempt(async () => {
    try { tab.location = URL.createObjectURL(await (await api(`/api/worksheet/${task}`)).blob()); }
    catch (error) { tab?.close(); throw error; }
  });
}

// The feed

const KEY_MOMENTS = new Set(["goal", "discovery", "verdict", "closed", "lesson", "incident", "held", "publish",
  "ruling", "stop", "resume", "remove", "approve"]);
const LOUD = new Set(["verdict", "publish", "incident", "held", "stop", "remove"]);
const WARNINGS = new Set(["incident", "stop", "remove", "held"]);
const isBad = (record) => WARNINGS.has(record?.kind) || record?.data.result === "failed";

function drawFeed() {
  const shown = view === "key" ? records.filter((r) => KEY_MOMENTS.has(r.kind)) : records;
  const items = found ?? [...shown].reverse().slice(0, 200);
  const goals = new Map(state.tasks.map((task) => [task.id, task.goal]));
  const groups = [];
  for (const item of items) {
    const record = recordAt(item.seq), task = goals.has(record?.task) ? record.task : "";
    if (groups.at(-1)?.task !== task) groups.push({ task, rows: [] });
    groups.at(-1).rows.push(el("li", { className: `${isBad(record) ? "bad" : ""} ${LOUD.has(record?.kind) ? "big" : ""}` },
      el("button", { type: "button", onclick: () => showRecord(item.seq) },
        text("span", String(item.seq), "seq"), text("span", record ? plain(record) : item.text))));
  }
  $("feed").replaceChildren(...groups.map(({ task, rows }) =>
    el("div", { className: "moment" }, text("h3", goals.get(task) ?? "Not part of a job"), el("ol", {}, ...rows))));
  if (!items.length) {
    $("feed").append(text("p", found ? "Nothing found. Try a name, such as Mallory." : "Nothing yet. Everything the agents do will appear here.", "empty"));
  }
}

// Details

let opener = null;

function show(title, ...content) {
  $("sheet-title").textContent = title;
  $("sheet-body").replaceChildren(...content.flat().filter(Boolean));
  if (!$("sheet").open) { opener = document.activeElement; $("sheet").show(); }
  $("sheet").scrollTop = 0;
  $("close").focus({ preventScroll: true });
}

function pick(agent, seq) { hovered = agent; picked = seq; drawDisc(); }

function hide() {
  if (!$("sheet").open) return;
  $("sheet").close();
  pick(null, null);
  opener?.focus?.({ preventScroll: true });
}

function facts(entries) {
  return el("dl", { className: "facts" }, ...entries.flatMap(([name, value]) => [text("dt", name), text("dd", value)]));
}

function shift(before, after) {
  const direction = after > before ? "up" : after < before ? "down" : "";
  return text("span", before === after ? `Stays ${after}` : `${before} to ${after}`, `shift ${direction}`);
}

const technical = (...content) => el("details", {}, text("summary", "Technical details"), ...content.flat().filter(Boolean));

function showAgent(id) {
  const agent = state.agents.find((item) => item.id === id);
  let before = 50;
  const history = agent.receipts.map((receipt) => {
    const row = el("div", { className: "entry" }, text("span", REASONS[receipt.reason] ?? receipt.reason), shift(before, receipt.score),
      button("See what happened", () => showRecord(receipt.record), "link"));
    before = receipt.score;
    return row;
  });
  pick(id, null);
  show(agent.name, text("p", `${role(agent, agent.score)}. Trust: ${agent.score} out of 100.`, "lead"),
    facts([["Belongs to", agent.owner], ["Says about itself", agent.about]]),
    agent.removed ? null : el("div", { className: "buttons" },
      state.network_stopped ? null : button(agent.stopped ? "Restart this agent" : "Stop this agent", async () => {
        await command(agent.stopped ? "resume" : "stop", { target: id }); showAgent(id);
      }),
      button("Remove for good", async () => {
        if (!confirm(`Remove ${agent.name} from the network for good?`)) return;
        await command("remove", { agent: id }); showAgent(id);
      })),
    text("h3", `Why its trust is ${agent.score}`), text("p", "Everyone starts at 50.", "soft"), history,
    agent.ratings.length ? [text("h3", "Stars from other agents"), text("p", "These don't change trust, because anyone can make fake friends.", "soft"),
      ...agent.ratings.map((r) => el("div", { className: "entry" }, text("span", r.comment), text("span", `${r.stars} stars`, "shift"),
        text("span", `From ${r.from}`, "soft")))] : null,
    technical(facts([["Skills", agent.skills.join(", ") || "None"], ["Permissions", agent.permissions.join(", ") || "None"],
      ["Requester", agent.established ? "Established, so its verdicts change other agents' scores" : "Not established, so its verdicts change nobody's score"],
      ["Agent ID", agent.id]])));
}

function showRecord(seq) {
  const record = recordAt(seq);
  if (!record) return;
  const list = (title, items) => items.length ? [text("h3", title), ...items.map((item) =>
    el("button", { type: "button", className: "cause", onclick: () => showRecord(item.seq) },
      text("span", String(item.seq)), text("span", plain(item))))] : [];
  const ranking = record.kind !== "discovery" ? [] : [text("h3", "How the agents compared"),
    text("p", "Trust decides almost everything. What an agent says about itself counts for very little.", "soft"),
    ...record.data.ranked.map((r, n) => el("div", { className: "entry" }, text("span", n ? r.name : `${r.name}, the best choice`),
      text("span", `Trust ${r.score}`, "shift"))),
    ...record.data.skipped.map((r) => el("div", { className: "entry" }, text("span", r.name), text("span", "Not allowed", "shift down"),
      text("span", /below/.test(r.reason) ? `Trust is ${r.score}, and the lowest allowed is 40` : r.reason, "soft")))];
  pick(null, seq);
  show(`Event ${seq}`, text("p", plain(record), "lead"),
    text("p", `Written down by ${record.from === "Network" ? "the network" : record.from === "Operator" ? "a person" : record.from}, ${new Date(record.at).toLocaleString()}`, "soft"),
    ranking, list("What led to this", record.because.map(recordAt).filter(Boolean)),
    list("What happened next because of it", records.filter((item) => item.because.includes(seq))),
    technical(text("p", record.text), record.kind === "discovery" ? record.data.ranked.map((r) =>
      text("p", `${r.name}: ${r.total} points, from score ${r.score} (90%) and profile match ${r.match}% (10%)`, "soft")) : null,
      text("p", `Record ${seq}, signed by ${record.from}`, "soft"),
      text("pre", JSON.stringify({ hash: record.hash, message: record.envelope }, null, 2))));
}

function showReport(name, report) {
  const words = ATTACKS[report.attack];
  pick(null, report.record ?? null);
  show(name, text("p", words.summary, "lead"), text("h3", "What Mallory tried"),
    report.steps.map((step, n) => el("div", { className: "entry" }, text("span", words.steps[n]),
      text("span", step.got_through ? "It worked" : step.after < step.before ? "Caught" : words.blocked, step.got_through ? "shift down" : "shift"),
      text("span", step.before === step.after ? `Mallory's trust stayed at ${step.after}` : `Mallory's trust went from ${step.before} to ${step.after}`, "soft"))),
    technical(text("p", report.summary), report.steps.map((step) => [text("h3", step.tried), text("p", step.response, "soft")]).flat()));
}

// Keeping up with the network

async function refresh() {
  const next = await (await api("/api/state")).json();
  if (state && JSON.stringify(next) === JSON.stringify(state)) return;
  const last = records.at(-1)?.seq ?? 0;
  if (next.records > last) {
    const fresh = await (await api(`/api/records?after=${last}`)).json();
    records.push(...fresh.filter((record) => record.seq > (records.at(-1)?.seq ?? 0)));
  }
  const ended = state && next.tasks.find((task) => task.status !== "open" && state.tasks.some((old) => old.id === task.id && old.status === "open"));
  if (ended?.status === "done") finished = { text: "Done. The agents made a worksheet, and every answer was checked.", label: "Open the worksheet", go: () => openWorksheet(ended.id) };
  if (ended?.status === "held") finished = { text: "The agents couldn't agree, so they need you to decide.", label: "See the job", go: () => $("tasks-title").scrollIntoView({ block: "start" }) };
  state = next;
  $("model").textContent = `The agents use ${/^recorded/.test(state.model) ? "a " : ""}${state.model}.`;
  $("stop-all").textContent = state.network_stopped ? "Restart everything" : "Stop everything";
  document.documentElement.classList.toggle("halted", state.network_stopped);
  draw();
  if (!welcomed) { welcomed = true; welcome(); }
}

let welcomed = false;
function welcome() {
  let seen = null;
  try { seen = localStorage.getItem("seen-guide"); } catch { /* private browsing */ }
  if (!seen) goTo(0);
}

function draw() { drawNames(); drawMoment(); turn(); drawTasks(); drawFeed(); if (guide) drawGuide(); }

async function attack(name) {
  hide();
  wind(null);
  const buttons = document.querySelectorAll("[data-attack]");
  buttons.forEach((node) => { node.disabled = true; });
  attacking = true;
  finished = null;
  try {
    const report = await (await api(`/api/attacks/${name}`, {})).json();
    await refresh();
    return report;
  } finally {
    attacking = false;
    finished = null;
    buttons.forEach((node) => { node.disabled = false; });
    drawMoment();
  }
}

// The guide: a short story for first-time visitors, told with what really happened here

let guide = null, attacking = false, finished = null;
const latestFail = () => state.agents.flatMap((agent) => agent.receipts.filter((r) => r.change < 0).map((r) => ({ ...r, name: agent.name })))
  .sort((a, b) => a.record - b.record).at(-1);
const passNear = (seq) => {
  // Only the three honest agents. A cheat's friends can also earn passes, and those aren't an example to follow
  const passes = state.agents.slice(0, 3).flatMap((agent) => agent.receipts.filter((r) => r.change > 0)).map((r) => r.record).sort((a, b) => a - b);
  return passes.find((record) => record > seq) ?? passes.at(-1);
};

const STORY = [
  () => ({ look: "names", title: "These are AI agents", text: "An AI agent is a computer program that can do a job by itself. "
    + "Here, Planner hands out the work, Author writes maths questions, and Examiner checks the answers." }),
  () => ({ look: "names", title: "The bigger the name, the more you can trust it", text: "Everyone starts at 50 out of 100. "
    + "Good work makes a name grow. Cheating makes it shrink, and an agent below 40 can't get hired." }),
  () => ({ look: "record", title: "The circle remembers everything", text: "It's a diary all the agents share, called TRACE. Each ring is one agent. "
    + "Time runs clockwise from the top. " + (state.tasks.length ? `${matchMedia("(prefers-color-scheme: dark)").matches && !state.network_stopped ? "Black" : "White"} blocks are good work. Red is cheating or wrong work.` : "It's almost empty, because nobody has had a job yet.") }),
  () => {
    const fail = latestFail();
    if (attacking) return { title: "Watch what happens", text: plain(records.findLast((r) => KEY_MOMENTS.has(r.kind)) ?? records.at(-1)), busy: true };
    if (guide.shown && playing) return { title: `Watch ${fail?.name ?? "Mallory"}'s name`, text: plain(recordAt(at) ?? records.at(-1)), busy: true };
    if (guide.shown && fail) return { title: `${fail.name} got caught`, text: `${plain(recordAt(fail.record))}. See how small the name is now.` };
    return { title: "Now meet a cheat", text: "Mallory is an agent that lies to get ahead. Let's see if the others fall for it.",
      next: fail ? "Show me" : "Send in Mallory", action: () => catchMallory(fail) };
  },
  () => {
    const pass = passNear(latestFail()?.record ?? 0);
    if (!pass) return { title: "Good work is remembered too", text: "When an agent's work is checked and correct, its name grows. That's how it gets hired again." };
    return { at: pass, title: "Honest work gets rewarded", text: `${plain(recordAt(pass))}. That's how an agent gets hired again.` };
  },
  () => ({ title: "You're in charge", text: "The red button stops every agent at once. Click any name or block to see why something happened. "
    + "Now give the agents a job, or send in a cheat yourself.", next: "Start exploring" }),
];

async function catchMallory(fail) {
  if (!fail) {
    // A newcomer only wins the first job while no writer has proven itself
    const proven = state.agents.some((agent) => agent.skills.includes(WRITE) && agent.score > 50);
    await attempt(async () => { const run = attack(proven ? "impersonation" : "bad-work"); drawGuide(); await run; });
    if (!guide || !latestFail()) { if (guide) drawGuide(); return; }
  }
  guide.shown = true;
  const { record } = latestFail();
  wind(Math.max(1, record - 8));
  playback(record);
  drawGuide();
}

function goTo(step) {
  if (step >= STORY.length) { endGuide(); return; }
  hide();
  finished = null;
  guide = { step, shown: false };
  document.documentElement.classList.add("guiding");
  $("goal-form").hidden = document.querySelector(".desk fieldset").hidden = true;
  $("guide").hidden = false;
  const { look, at: moment } = STORY[step]();
  wind(moment ?? null);
  document.querySelector(".poster").dataset.look = look ?? "";
  if (matchMedia("(max-width: 820px)").matches) document.querySelector(look === "names" ? ".poster" : ".record").scrollIntoView({ block: "start" });
  drawGuide();
  drawMoment();
}

function drawGuide() {
  const { title, text: words, next, action, busy } = STORY[guide.step]();
  if ($("guide-title").textContent !== title) $("guide-title").textContent = title;
  if ($("guide-text").textContent !== words) $("guide-text").textContent = words;
  $("guide-count").textContent = `${guide.step + 1} of ${STORY.length}`;
  $("guide-next").textContent = busy ? "Working…" : next ?? "Next";
  $("guide-next").disabled = $("guide-back").disabled = Boolean(busy);
  $("guide-next").onclick = action ?? (() => goTo(guide.step + 1));
  $("guide-back").hidden = guide.step === 0;
  $("guide-skip").hidden = guide.step === STORY.length - 1;
}

function endGuide() {
  if (!guide) return;
  guide = null;
  document.documentElement.classList.remove("guiding");
  document.querySelector(".poster").dataset.look = "";
  $("goal-form").hidden = document.querySelector(".desk fieldset").hidden = false;
  $("guide").hidden = true;
  try { localStorage.setItem("seen-guide", "yes"); } catch { /* private browsing: it will show again */ }
  wind(null);
  drawMoment();
}

$("start-guide").onclick = () => { if (state) goTo(0); };
$("guide-back").onclick = () => goTo(guide.step - 1);
$("guide-skip").onclick = endGuide;
$("see-words").onclick = () => $("words").scrollIntoView({ block: "start" });
$("next").onclick = () => finished?.go();

$("close").onclick = hide;
addEventListener("keydown", (event) => { if (event.key === "Escape") hide(); });
$("stop-all").onclick = () => command(state?.network_stopped ? "resume" : "stop", { target: "network" });
$("goal-form").onsubmit = (event) => { event.preventDefault(); command("goal", { text: $("goal").value }); };
$("verify").onclick = () => attempt(async () => {
  const result = await (await api("/api/verify")).json();
  show("Nothing was changed", text("p", `All ${result.records} events are exactly as they were written, and in order.`, "lead"),
    text("h3", "Want to be extra sure?"), text("p", "Write this code down. If someone later cuts off the end of the history, the code won't match."), text("pre", result.head),
    technical(text("p", "Checked every Ed25519 signature and the SHA-256 hash chain. The code is the hash of the latest record." + (hosted ? "" : " In a terminal: trackrecord verify --head followed by the code."))));
});
for (const node of document.querySelectorAll("[data-view]")) {
  node.onclick = () => {
    view = node.dataset.view;
    document.querySelectorAll("[data-view]").forEach((b) => b.setAttribute("aria-pressed", b === node));
    if (state) drawFeed();
  };
}
let typing;
$("search").oninput = () => {
  clearTimeout(typing);
  typing = setTimeout(() => attempt(async () => {
    const query = $("search").value.trim();
    found = query ? await (await api(`/api/search?q=${encodeURIComponent(query)}`)).json() : null;
    drawFeed();
  }), 250);
};
for (const node of document.querySelectorAll("[data-attack]")) {
  const explain = (on) => { $("cheat").textContent = on ? ATTACKS[node.dataset.attack].hint : "Send in a cheat"; };
  node.onpointerenter = node.onfocus = () => explain(true);
  node.onpointerleave = node.onblur = () => explain(false);
  node.onclick = () => attempt(async () => {
    const label = node.textContent;
    node.textContent = "Watch…";
    try { showReport(label, await attack(node.dataset.attack)); } finally { node.textContent = label; }
  });
}
const fit = () => {
  document.documentElement.style.setProperty("--record", `${document.querySelector(".record").offsetWidth}px`);
  $("names").classList.remove("placed");  // a resize should not look like a change of score
  if (state) drawNames();
};
for (const node of [document.querySelector(".record"), $("names")]) new ResizeObserver(fit).observe(node);

if (hosted) {
  $("goal").readOnly = true;
  $("goal-label").textContent = "Give the agents a job (this website has one ready)";
  $("hosted-note").hidden = $("start-over").hidden = false;
  $("start-over").onclick = () => { keepRoom(null); location.reload(); };
}

let offline = false;
async function loop() {
  // On the shared website the agents only work while someone is watching, and nothing changes when they are idle
  const idle = hosted && state && !offline && (state.network_stopped || !state.tasks.some((task) => task.status === "open" && !task.stopped));
  try { if (!idle) await refresh(); if (offline) say(""); offline = false; }
  catch (error) {
    offline = true;
    const unreachable = hosted ? "The website did not answer. Check your internet connection." : "The network is not running. Start it again with trackrecord serve.";
    say(error instanceof TypeError ? unreachable : error.message);
  }
  setTimeout(loop, hosted && offline ? 3000 : 700);
}
loop();
