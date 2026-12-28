// The dashboard. Agents choose their own names and text, so everything is shown with
// textContent and never as HTML.
const token = location.hash.slice(1);
const $ = (id) => document.getElementById(id);
let guide = null, state = null, records = [], found = null;

// Small helpers

function el(tag, options = {}, ...children) {
  const node = Object.assign(document.createElement(tag), options);
  node.append(...children.flat().filter((child) => child !== null && child !== undefined));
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

// Nothing should wait forever. An attack or a fresh network can take a while, and everything else is quick
const patience = (path) => AbortSignal.timeout(/attacks|fresh/.test(path) ? 180000 : 20000);

async function visit(path, body) {
  const response = await fetch("/api/room", {
    signal: patience(path),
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
    signal: patience(path), method: body === undefined ? "GET" : "POST",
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

const say = (words) => { const message = words && words[0].toUpperCase() + words.slice(1); if ($("message").textContent !== message) $("message").textContent = message; };

async function attempt(action) {
  try { say(""); await action(); return true; }
  catch (error) { say(error.name === "TimeoutError" ? "That took too long. Nothing was lost, so try again." : error.message); return false; }
}

// A second click while the first is still on its way does nothing. A different command, such as a stop, always goes through
const sending = new Set();
async function command(kind, data) {
  const what = JSON.stringify([kind, data]);
  if (sending.has(what)) return;
  sending.add(what);
  await attempt(async () => {
    wind(null);
    finished = null;
    await api("/api/operator", { kind, data });
    await refresh();
  });
  sending.delete(what);
}

// Four pages share one disc, and each page says one thing

function go(view, visited = false) {
  hide();
  if (guide && view !== "home") endGuide();
  const root = document.documentElement;
  if (!visited && root.dataset.view !== view) history.pushState(null, "", `/${view === "home" ? "" : `?${view}`}${location.hash}`);
  root.dataset.view = view;
  document.querySelectorAll("nav [data-go]").forEach((node) => node.setAttribute("aria-current", node.dataset.go === view ? "page" : "false"));
  scrollTo(0, 0);
  if (state) draw();
  if (view === "safety") loadReport();
}
const pageInAddress = () => ["agents", "history", "safety", "help"].find((view) => location.search === `?${view}`) ?? "home";
for (const node of document.querySelectorAll("[data-go]")) node.onclick = () => go(node.dataset.go);
addEventListener("popstate", () => go(pageInAddress(), true));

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
  // Home tells one story at a time, so it shows the honest agents and the latest cheat. Agents shows everyone
  const [hired, bench] = splitAgents(), list = $("names"), home = document.documentElement.dataset.view === "home";
  const cheater = state.agents.findLast((agent, n) => n > 2 && /^Mallory/.test(agent.name) && joinedAt(agent) <= (at ?? Infinity));
  const cast = home ? [...state.agents.slice(0, 3), ...(cheater ? [cheater] : [])] : hired;
  for (const [id, { row }] of rows) row.hidden = !cast.some((agent) => agent.id === id);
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
    name.classList.toggle("low", score < state.lowest);
    side.replaceChildren(text("b", `Trust ${score}`), text("span", past ? role(agent, score) : agent.removed ? "Removed" : alone ? "Stopped by you" : role(agent, score)));
  }
  $("bench").replaceChildren(...(bench.length ? ["Waiting for a first job", ...bench.map((agent) => button(agent.name, () => showAgent(agent.id), ""))] : []));

  $("bench").className = at === null ? "" : "absent";

  // The largest type that fits both the column and the height
  const narrow = matchMedia("(max-width: 820px)").matches, wide = list.clientWidth - 165;
  const tall = narrow ? 380 : list.clientHeight - 28 - 14 * cast.length;
  const height = (seq) => cast.reduce((sum, agent) => sum + Math.max(scoreAt(agent, seq), 40), 0);
  const total = Math.max(height(Infinity), at === null ? 0 : height(at));
  const unit = Math.min(Math.max(home ? 0.4 : 0.9, Math.min(2, tall / total / 0.94)), ...cast.map((agent) => wide / (Math.max(agent.score, 72) * agent.name.length * 0.52)));
  for (const agent of cast) rows.get(agent.id).name.style.fontSize = `${Math.max(15, scoreAt(agent, at ?? Infinity) * unit).toFixed(1)}px`;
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
  const contracts = state.tasks.flatMap((task) => task.contracts).filter((contract) => contract.id < needle && radius.has(contract.worker));
  const ends = new Map(records.filter((r) => ["verdict", "closed"].includes(r.kind)).map((r) => [r.data.contract, r]));
  const judged = new Set([...ends.values()].map((record) => record.seq));
  const size = Math.min(21, gap * 0.62);

  const rings = cast.map((agent) => {
    const r = radius.get(agent.id), parts = [svg("circle", { class: "guide", r })];
    let from = joinedAt(agent), score = 50;
    for (const receipt of [...agent.receipts, { record: Infinity, score: 0 }]) {
      if (from < needle) parts.push(arc(score < state.lowest ? "groove fallen" : "groove", r, angle(from), angle(receipt.record), weight(score)));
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
  const hires = contracts.filter((contract) => radius.has(contract.requester)).map(({ id, requester, worker }) => spoke("hire", radius.get(requester), radius.get(worker), angle(id)));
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
  if (at === null && !live) hide();
  if (["help", "safety"].includes(document.documentElement.dataset.view) && seq !== null) go("home");
  at = seq === null || seq >= state.records ? null : Math.max(1, seq);
  drawHome(); drawNames(); turn(); drawTalk(); relive();
}

// ``ending`` is what to show when the story has been told, such as the result of an attack
let ending = null;
function endStory() {
  const show = ending;
  ending = null;
  wind(null);
  show?.();
}

function playback(until = Infinity, longest = 40000) {
  if (playing) { wind(at); return; }
  hide();
  const pause = (r) => LOUD.has(r?.kind) ? 1800 : TOLD.has(r?.kind) ? 1200 : talking ? 900 : 60;  // time to read the sentence
  const left = records.filter((r) => r.seq > (at ?? 0) && r.seq <= until).reduce((sum, r) => sum + pause(r), 0), hurry = Math.min(1, longest / left);
  const next = () => {
    if (at === null || at >= until) { wind(at); if (at === null) endStory(); return; }
    playing = setTimeout(() => { moveTo(at + 1); next(); }, (guide && KEY_MOMENTS.has(recordAt(at)?.kind) ? 2200 : pause(recordAt(at))) * hurry);
  };
  if (at === null) { ending = null; moveTo(1); playing = setTimeout(next, 1200); }  // let the needle travel back first
  else next();
  drawPlayer();
}

function drawPlayer() {
  $("play").textContent = playing ? "Pause" : at === null ? "Play the story" : "Play";
  $("play").hidden = !state?.tasks.length || Boolean(guide);
  $("now").hidden = at === null || Boolean(playing) || Boolean(guide);
  if (state) drawHome();
  drawPresenter();
}

// Home: one sentence about what is happening, and at most two things to do next

let actions = [], attacking = null, finished = null;
const working = () => !state.network_stopped && state.tasks.some((task) => task.status === "open" && !task.stopped);
// The first sentence is the headline. The rest explains it
const sentence = (record) => { const [title, ...rest] = plain(record).split(/\. (?=[A-Z])/); return { title, text: rest.join(". ") }; };
const cheat = { label: "Send in a cheat", go: chooseCheat }, makeWorksheet = { label: "Make a worksheet", go: giveJob };

function story() {
  if (guide) return STORY[guide.step]();
  if (at !== null) {
    const latest = talking ? recordAt(at) : records.findLast((r) => r.seq <= at && (playing ? TOLD : KEY_MOMENTS).has(r.kind)) ?? recordAt(at);
    return { ...sentence(latest), bad: isBad(latest), names: true, moment: `Event ${at} of ${state.records}`,
      actions: ending ? [{ label: "Skip to the result", go: endStory }] : [] };
  }
  if (state.network_stopped) return { title: "You stopped everything", text: "The agents can't do anything until you let them.",
    actions: [{ label: "Let them work again", go: () => command("resume", { target: "network" }) }] };
  if (attacking) {
    const latest = records.findLast((r) => r.seq > attacking.from && KEY_MOMENTS.has(r.kind) && r.kind !== "lesson");
    return { ...(latest ? sentence(latest) : { title: "Mallory is trying to cheat", text: `${attacking.hint}.` }), bad: isBad(latest), names: true, moment: "Happening now", actions: [] };
  }
  if (working()) {
    const latest = records.findLast((r) => KEY_MOMENTS.has(r.kind) && r.kind !== "lesson");
    return { ...sentence(latest), bad: isBad(latest), moment: "Happening now", steps: true, actions: [] };
  }
  if (finished) return finished;
  return { title: "Three AI agents work together. A\u00a0fourth tries to cheat.",
    text: "They make maths worksheets, and hire each other based on past work. Good work earns trust. Cheating loses it.",
    actions: state.tasks.length ? [makeWorksheet, cheat] : [{ label: "Show me how it works", go: () => goTo(0) }, makeWorksheet] };
}

function drawHome() {
  const { title, text: words = "", bad, moment = "", names, steps, look = "", actions: next = [] } = story();
  const put = (id, value) => { if ($(id).textContent !== value) $(id).textContent = value; };
  put("headline", title); put("detail", words); put("moment", moment);
  $("headline").className = `${bad && !guide ? "low" : ""} ${title.length > 62 || names ? "long" : ""}`;
  const root = document.documentElement;
  root.classList.toggle("with-names", Boolean(names));
  root.dataset.look = guide ? look : "";
  $("legend").hidden = Boolean(names || steps || guide && look !== "record");
  $("steps").hidden = !steps;
  if (steps) {
    const task = state.tasks.at(-1), reached = progress(task);
    $("steps").replaceChildren(...(task.table ? TABLE_STEPS : STEPS).map((label, step) => el("li", { textContent: label, className: step < reached ? "done" : step === reached ? "now" : "",
      ariaLabel: `${label}: ${step < reached ? "done" : "not yet"}` })));
  }
  // Keep the same buttons while their labels stay the same, so the keyboard focus isn't lost
  const labels = (list) => list.map((one) => one.label + Boolean(one.busy)).join();
  const same = labels(actions) === labels(next) && $("actions").children.length === next.length;
  actions = next;
  if (!same) {
    $("actions").replaceChildren(...next.map((one, n) => Object.assign(
      button(one.label, () => actions[n]?.go(), one.quiet ? "link" : n ? "button" : "button main"), { disabled: Boolean(one.busy) })));
  }
  $("arm").setAttribute("aria-valuemax", state.records);
  $("arm").setAttribute("aria-valuenow", at ?? state.records);
  $("arm").setAttribute("aria-valuetext", at !== null && recordAt(at) ? `Event ${at}: ${plain(recordAt(at))}` : `Now, event ${state.records}`);
}

function giveJob() {
  // The shared website replays one recorded job, so there is nothing to type
  if (hosted) { go("home"); command("goal", { text: GOAL }); return; }
  const goal = el("input", { id: "goal", maxLength: 300, required: true, autocomplete: "off", value: GOAL, ariaLabel: "What should the agents make?" });
  const form = el("form", { onsubmit: (event) => { event.preventDefault(); go("home"); command("goal", { text: goal.value }); } },
    goal, el("button", { className: "button main", textContent: "Start" }));
  const tables = state.experiments.includes("tables") ? [text("h3", "Or try the experiment"),
    button("Clean up a class register", () => { go("home"); command("goal", { text: "Make a merit list from the class register", table: "merit-list" }); })] : [];
  show("What should they make?", text("p", "Write it the way you would ask a person.", "lead"), form, tables);
  goal.focus();
}

function chooseCheat() {
  show("How should Mallory cheat?", text("p", "Mallory is a made-up agent who lies to get ahead. Pick a trick and see if it works.", "lead"),
    el("div", { className: "choices" }, ...Object.entries(ATTACKS).map(([name, { label, hint }]) =>
      el("button", { type: "button", onclick: () => attempt(async () => showReport(label, await attack(name))) }, text("b", label), text("span", `${hint}.`)))));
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
  ending = null;
  wind(seq >= state.records ? null : Math.max(1, seq));
};
$("arm").onkeydown = (event) => {
  const now = at ?? state?.records, moves = { ArrowLeft: now - 1, ArrowDown: now - 1, ArrowRight: now + 1, ArrowUp: now + 1,
    PageDown: now - 10, PageUp: now + 10, Home: 1, End: Infinity };
  if (!state || !(event.key in moves)) return;
  event.preventDefault();
  wind(moves[event.key] >= state.records ? null : Math.max(1, moves[event.key]));
};
$("play").onclick = () => { if (state) playback(); };
$("now").onclick = () => { ending = null; wind(null); };

// Jobs

const GOAL = "Class 7 worksheet: 8 word problems on percentages";
const WRITE = "write-maths-questions", SOLVE = "solve-maths-questions";
const STEPS = ["Planned", "Writer hired", "Answers checked", "Checked again", "Ready"];
const TABLE_STEPS = ["Planned", "Worker hired", "Table checked", "Ready"];

function progress(task) {
  if (task.table) return task.status === "done" ? 4 : task.contracts.at(-1)?.status === "passed" ? 3 : task.contracts.length ? 2 : task.planned ? 1 : 0;
  const latest = (skill) => task.contracts.filter((c) => c.skill === skill).at(-1)?.status;
  const writer = latest(WRITE);
  if (task.status === "done") return 5;
  if (writer === "passed") return 4;
  if (writer === "delivered") return 3;
  if (["offered", "accepted"].includes(writer)) return 2;
  return task.planned ? 1 : 0;
}

function jobButtons(task) {
  return el("div", { className: "buttons" },
    task.status === "done" ? button(task.table ? "Open the table" : "Open the worksheet", () => openWorksheet(task.id)) : null,
    task.status === "open" ? button(task.stopped ? "Restart this job" : "Stop this job", () => command(task.stopped ? "resume" : "stop", { target: task.id })) : null,
    task.disputed ? button("The writer was wrong", () => command("ruling", { task: task.id, fault: "writer" })) : null,
    task.disputed ? button("The checker was wrong", () => command("ruling", { task: task.id, fault: "solver" })) : null,
    task.status === "held" ? button("Try again", () => command("resume", { target: task.id })) : null);
}

function openWorksheet(task) {
  const tab = window.open("", "_blank");
  attempt(async () => {
    try { tab.location = URL.createObjectURL(await (await api(`/api/worksheet/${task}`)).blob()); }
    catch (error) { tab?.close(); throw error; }
  });
}

// The history: one line per job, which opens to show what happened

const KEY_MOMENTS = new Set(["goal", "discovery", "verdict", "closed", "lesson", "incident", "held", "publish",
  "ruling", "stop", "resume", "remove", "approve"]);
const LOUD = new Set(["verdict", "publish", "incident", "held", "stop", "remove"]);
const TOLD = new Set([...LOUD, "goal", "profile"]);  // what a playback stops to say
const WARNINGS = new Set(["incident", "stop", "remove", "held"]);
const isBad = (record) => WARNINGS.has(record?.kind) || record?.data.result === "failed";

const opened = new Map();
let every = false;

function drawFeed() {
  const line = (item) => {
    const record = recordAt(item.seq);
    return el("li", { className: isBad(record) ? "bad" : "" }, button(record ? plain(record) : item.text, () => showRecord(item.seq), ""));
  };
  if (found) {
    $("feed").replaceChildren(found.length ? el("ol", {}, ...found.map(line)) : text("p", "Nothing found. Try a name, such as Mallory.", "soft"));
    return;
  }
  const jobs = new Map(state.tasks.map((task) => [task.id, { task, items: [] }])), groups = [];
  for (const record of [...records].reverse().filter((r) => every || KEY_MOMENTS.has(r.kind))) {
    const last = groups.at(-1), group = jobs.get(record.task) ?? (last && !last.task ? last : { items: [] });
    if (!groups.includes(group)) groups.push(group);
    group.items.push(record);
  }
  $("feed").replaceChildren(...groups.map(({ task, items }, n) => {
    const key = task?.id ?? items.at(-1).seq, caught = items.some((r) => r.kind === "incident");
    const status = !task ? caught ? "Someone was caught cheating" : "Agents joining, and what people did"
      : task.status === "open" && (task.stopped || state.network_stopped) ? "Stopped by you"
        : { open: "In progress", done: "Finished", ended: "Trial finished", held: `Waiting for you. ${task.why}` }[task.status];
    const node = el("details", { open: opened.get(key) ?? n === 0 },
      el("summary", {}, text("b", task ? task.goal : "Between jobs"), text("span", status)), task ? jobButtons(task) : null, el("ol", {}, ...items.map(line)));
    node.ontoggle = () => opened.set(key, node.open);
    return node;
  }));
}

// Details

let opener = null, live = null, reliving = false, waiting = 0;

function show(title, ...content) {
  const opened = [...$("sheet-body").querySelectorAll("details")].map((node) => node.open);
  $("sheet-title").textContent = title;
  $("sheet-body").replaceChildren(...content.flat(3).filter(Boolean));
  if (reliving) { $("sheet-body").querySelectorAll("details").forEach((node, n) => { node.open = opened[n] ?? false; }); return; }
  live = null;
  if (technicalOpen) $("sheet-body").querySelectorAll("details").forEach((node) => { node.open = true; });
  if (!$("sheet").open) { opener = document.activeElement; $("sheet").show(); }
  $("sheet").scrollTop = 0;
  $("close").focus({ preventScroll: true });
}

// Some details stay open while the needle moves, and show what was true at that moment
function keepLive(render) { if (!reliving) live = render; }
function relive() {
  clearTimeout(waiting);
  if (live && $("sheet").open) waiting = setTimeout(async () => {
    reliving = true;
    try { await live?.(); } finally { reliving = false; }
  }, hosted ? 350 : 90);
}
let technicalOpen = false;

function pick(agent, seq) { hovered = agent; picked = seq; drawDisc(); }

function hide() {
  if (!$("sheet").open) return;
  $("sheet").close();
  live = null;
  pick(null, null);
  if (opener?.isConnected) opener.focus({ preventScroll: true });
}

function facts(entries) {
  return el("dl", { className: "facts" }, ...entries.flatMap(([name, value]) => [text("dt", name), text("dd", value)]));
}

function shift(before, after) {
  const direction = after > before ? "up" : after < before ? "down" : "";
  return text("span", before === after ? `Stays ${after}` : `${before} to ${after}`, `shift ${direction}`);
}

const technical = (...content) => el("details", {}, text("summary", "Technical details"), ...content.flat().filter(Boolean));

function showRecord(seq) {
  const record = recordAt(seq);
  if (!record) return;
  const list = (title, items) => items.length ? [text("h3", title), ...items.map((item) =>
    el("button", { type: "button", className: "cause", onclick: () => showRecord(item.seq) },
      plain(item)))] : [];
  pick(null, seq);
  show(`Event ${seq}`, text("p", plain(record), "lead"),
    text("p", `Written down by ${record.from === "Network" ? "the network" : record.from === "Operator" ? "a person" : record.from}, ${new Date(record.at).toLocaleString()}`, "soft"),
    record.hiring ? comparison(record) : null,
    record.kind === "lesson" ? button("See what the network learned", showLearned) : null,
    list("What led to this", record.because.map(recordAt).filter(Boolean)),
    list("What happened next because of it", records.filter((item) => item.because.includes(seq))),
    technical(text("p", record.text), record.kind === "discovery" ? record.data.ranked.map((r) =>
      text("p", `${r.name}: ${r.total} points, from score ${r.score} (${record.hiring.shares.trust}%) and profile match ${r.match}% (${record.hiring.shares.profile}%)`, "soft")) : null,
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
    report.attack === "bad-work" ? button("What did the network learn?", showLearned) : null,
    technical(text("p", report.summary), report.steps.map((step) => [text("h3", step.tried), text("p", step.response, "soft")]).flat()));
}

// Keeping up with the network

async function refresh() {
  const next = await (await api("/api/state")).json();
  if (state && JSON.stringify(next) === JSON.stringify(state)) return;
  // Another tab, or a restart, replaced this network. What is on screen belongs to the old one
  if (state && next.network !== state.network) { location.reload(); return; }
  const last = records.at(-1)?.seq ?? 0;
  if (next.records > last) {
    const fresh = await (await api(`/api/records?after=${last}`)).json();
    records.push(...fresh.filter((record) => record.seq > (records.at(-1)?.seq ?? 0)));
  }
  const ended = state && next.tasks.find((task) => task.status !== "open" && state.tasks.some((old) => old.id === task.id && old.status === "open"));
  if (ended?.status === "done") finished = { title: ended.table ? "The table is ready" : "The worksheet is ready",
    text: ended.table ? "The network worked the table out itself, and got the same one." : "The network redid every sum, and a second agent solved every question without seeing the answers.",
    actions: [{ label: ended.table ? "Open the table" : "Open the worksheet", go: () => openWorksheet(ended.id) }, cheat] };
  if (ended?.status === "held") finished = { title: "The agents need you to decide", text: ended.why, actions: [{ label: "See the job", go: () => go("history") }] };
  state = next;
  recover();
  $("scene-model").textContent = /^recorded/.test(state.model) ? "Replaying recorded AI answers" : `Live answers from ${state.model}`;
  $("model").textContent = `The agents use ${/^recorded/.test(state.model) ? "a " : ""}${state.model}.`;
  $("stop-all").textContent = state.network_stopped ? "Start again" : "Stop everything";
  document.documentElement.classList.toggle("halted", state.network_stopped);
  draw();
}

function draw() {
  drawPlayer(); drawNames(); turn(); drawFeed(); drawTalk();
  if (document.documentElement.dataset.view === "safety") loadReport();
}

// An attack goes on when its page is closed or refreshed. The new page follows it, then shows the saved result
function recover() {
  const running = /^attack:(.+)/.exec(state.busy)?.[1];
  if (running && !attacking && ATTACKS[running]) attacking = { from: records.at(-1).seq, hint: ATTACKS[running].hint, found: running };
  if (!running && attacking?.found) {
    const name = attacking.found;
    attacking = null;
    if (presenting && moving) return;  // the scene shows it
    attempt(async () => {
      const report = await (await api(`/api/attacks/${name}`)).json();
      if (!report) throw new Error("That attack didn't finish. Try it again.");
      showReport(ATTACKS[name].label, report);
    });
  }
}

let attackWait = null;
async function attack(name) {
  if (attackWait) throw new Error("Mallory is still busy with the last trick. Wait for it to finish.");
  try { return await (attackWait = runAttack(name)); } finally { attackWait = null; }
}

async function runAttack(name) {
  go("home");
  wind(null);
  finished = null;
  attacking = { from: state.records, hint: ATTACKS[name].hint };
  drawHome();
  try {
    const report = await (await api(`/api/attacks/${name}`, {})).json();
    await refresh();
    // The shared website answers once the attack is over, so play back what happened before showing the result
    if (hosted && !guide) {
      const { from } = attacking;
      attacking = null;
      await new Promise((resolve) => { ending = resolve; wind(from + 1); playback(Infinity, 22000); });
    }
    return report;
  } finally {
    attacking = finished = null;
    drawHome();
  }
}

// The guide: a short story for first-time visitors, told with what really happened here

const latestFail = () => state.agents.flatMap((agent) => agent.receipts.filter((r) => r.change < 0).map((r) => ({ ...r, name: agent.name })))
  .sort((a, b) => a.record - b.record).at(-1);
const passNear = (seq) => {
  // Only the three honest agents. A cheat's friends can also earn passes, and those aren't an example to follow
  const passes = state.agents.slice(0, 3).flatMap((agent) => agent.receipts.filter((r) => r.change > 0)).map((r) => r.record).sort((a, b) => a - b);
  return passes.find((record) => record > seq) ?? passes.at(-1);
};

const dark = () => matchMedia("(prefers-color-scheme: dark)").matches && !state.network_stopped;
const GUIDE_STEPS = [
  () => ({ look: "names", names: true, title: "Meet the agents", text: "An AI agent is a computer program that can do a job by itself. "
    + "Planner hands out the work, Author writes maths questions, and Examiner checks the answers." }),
  () => ({ look: "names", names: true, title: "A bigger name means more trust", text: "Everyone starts at 50 out of 100. "
    + "Good work makes a name grow. Cheating makes it shrink, and nobody hires an agent below 40." }),
  () => ({ look: "record", title: "The circle remembers everything", text: "It's a diary all the agents share, called TRACE. "
    + `Time runs clockwise from the top. ${dark() ? "Black" : "White"} blocks are good work, and red is cheating or wrong work.` }),
  () => {
    const fail = latestFail();
    if (attacking || guide.shown && playing) {
      const latest = attacking ? records.findLast((r) => r.seq > attacking.from && KEY_MOMENTS.has(r.kind)) : records.findLast((r) => r.seq <= (at ?? Infinity) && KEY_MOMENTS.has(r.kind));
      return { names: true, busy: true, title: `Watch ${attacking || !fail ? "Mallory" : fail.name}'s name`, text: latest ? `${plain(latest)}.` : "She promises perfect work." };
    }
    if (guide.shown && fail) return { names: true, title: `${fail.name} got caught`, text: `${plain(recordAt(fail.record))}. See how small the name is now.` };
    return { names: true, title: "Now meet a cheat", text: "Mallory is an agent that lies to get ahead. Let's see if the others fall for it.",
      next: fail ? "Show me" : "Send in Mallory", action: () => catchMallory(fail) };
  },
  () => {
    const pass = passNear(latestFail()?.record ?? 0);
    if (!pass) return { names: true, title: "Good work is remembered too", text: "When an agent's work is checked and correct, its name grows. That's how it gets hired again." };
    return { names: true, at: pass, title: "Honest work gets rewarded", text: `${plain(recordAt(pass))}. That's how an agent gets hired again.` };
  },
  () => ({ look: "", title: "You're in charge", text: "The red button at the top stops every agent at once. Choose any block in the circle to see why it happened." }),
];
const STORY = GUIDE_STEPS.map((step, n) => () => {
  const { next, action, busy, ...rest } = step(), last = n === STORY.length - 1;
  return { ...rest, moment: `${n + 1} of ${STORY.length}`, actions: last ? [{ label: "Make a worksheet", go: () => { endGuide(); giveJob(); } }, { label: "Finish", go: endGuide }]
    : [{ label: busy ? "Working…" : next ?? "Next", busy, go: action ?? (() => goTo(n + 1)) },
      ...(n ? [{ label: "Back", busy, go: () => goTo(n - 1) }] : []), { label: "Skip", quiet: true, go: endGuide }] };
});

async function catchMallory(fail) {
  if (!fail) {
    // A newcomer only wins the first job while no writer has proven itself
    const proven = state.agents.some((agent) => agent.skills.includes(WRITE) && agent.score > 50);
    await attempt(() => attack(proven ? "impersonation" : "bad-work"));
    if (!guide || !latestFail()) return;
  }
  guide.shown = true;
  const { record } = latestFail();
  wind(Math.max(1, record - 8));
  playback(record);
}

function goTo(step) {
  finished = ending = null;
  guide = { step, shown: false };
  go("home");
  wind(GUIDE_STEPS[step]().at ?? null);
}

function endGuide() {
  if (!guide) return;
  guide = null;
  wind(null);
  drawPlayer();
}

$("start-guide").onclick = () => { if (state) goTo(0); };

$("close").onclick = hide;
addEventListener("keydown", (event) => { if (event.key === "Escape") hide(); });
$("stop-all").onclick = () => command(state?.network_stopped ? "resume" : "stop", { target: "network" });
$("verify").onclick = () => attempt(async () => {
  const result = await (await api("/api/verify")).json(), agree = new Intl.ListFormat("en-GB").format(result.witnesses ?? []);
  show("Nothing was changed", text("p", `All ${result.records} events are exactly as they were written, and in order.`, "lead"),
    ...(agree ? [text("h3", "The agents agree"), text("p", `${agree} each keep their own signed note of the history. Every note matches, so nothing was cut off or rewritten behind their backs.`)] : []),
    text("h3", "Want to be extra sure?"), text("p", "Write this code down. If the history is ever changed, the code won't match."), text("pre", result.head),
    technical(text("p", "Checked every Ed25519 signature, the SHA-256 hash chain and each agent's witness note. The code is the hash of the latest record." + (hosted ? "" : " In a terminal: trackrecord verify --head followed by the code."))));
});
$("every").onclick = () => {
  every = !every;
  $("every").setAttribute("aria-pressed", every);
  $("every").textContent = every ? "Show key moments" : "Show every step";
  if (state) drawFeed();
};
for (const node of document.querySelectorAll("[data-words]")) {
  node.onclick = () => {
    $("words").className = `for-${node.dataset.words}`;
    document.querySelectorAll("[data-words]").forEach((one) => one.setAttribute("aria-pressed", one === node));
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
const fit = () => {
  document.documentElement.style.setProperty("--record", `${document.querySelector(".record").offsetWidth}px`);
  $("names").classList.remove("placed");  // a resize should not look like a change of score
  if (state) drawNames();
};
for (const node of [document.querySelector(".record"), $("names")]) new ResizeObserver(fit).observe(node);

// A fresh network starts empty. The old one is kept: in its folder on this computer, or in this browser on the shared website
let previous = null;
try { previous = hosted ? localStorage.getItem("room-before") : null; } catch { /* private browsing */ }
$("bring-back").hidden = !previous;
$("bring-back").onclick = () => { swapRooms(previous); };
$("hosted-note").hidden = !hosted;

function swapRooms(next) {
  try { if (room) localStorage.setItem("room-before", room); } catch { /* no space for a second one */ }
  keepRoom(next);
  location.reload();
}

let refreshing = false;
async function startFresh() {
  if (refreshing) return;
  refreshing = true;
  const done = await attempt(async () => {
    if (attackWait || attacking) throw new Error("Mallory is still busy. Wait for the attack to finish, then try again.");
    rememberScene(presenting ? 0 : null);
    if (hosted) swapRooms(null);
    else { await api("/api/fresh", {}); location.replace(`/${location.hash}`); location.reload(); }
  });
  if (!done) refreshing = false;
}
for (const node of document.querySelectorAll("[data-fresh]")) node.onclick = startFresh;
$("learned").onclick = showLearned;
$("view").onclick = () => toggleTalk();

let offline = false;
async function loop() {
  // On the shared website the agents only work while someone is watching, and nothing changes when they are idle
  const idle = hosted && state && !offline && !working();
  try { if (!idle) await refresh(); if (offline) say(""); offline = false; }
  catch (error) {
    offline = true;
    const unreachable = hosted ? "The website did not answer. Check your internet connection." : "The network is not running. Start it again with trackrecord serve.";
    say(error instanceof TypeError ? unreachable : error.message);
  }
  setTimeout(loop, hosted && offline ? 3000 : 700);
}
go(pageInAddress(), true);
loop();
