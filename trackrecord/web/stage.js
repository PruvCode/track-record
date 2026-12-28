// The stage: the agents stand on a giant record, which is TRACE. Work drops into it, and memories rise out of it.
// It acts out real records, one at a time. An agent is as big as its trust, so good work grows and cheating shrinks.

const SHARP = 1400, DEPTH = 310;  // the size of the record, and how much of it shows
const LOOKS = {
  Planner: { colour: "#ffc400", shape: () => svg("rect", { x: -78, y: -182, width: 156, height: 156 }) },
  Author: { colour: "#2f6bff", shape: () => svg("circle", { cy: -108, r: 84 }) },
  Examiner: { colour: "#00a857", eyes: -92, near: 25, shape: () => svg("path", { d: "M-104 -26H104L0 -212Z" }) },
};
const SLY = { colour: "#ff7ac6", mask: true, shape: () => svg("path", { d: "M-80 -26V-206L-34 -160H34L80 -206V-26Z" }) };
const GUEST = { colour: "#9b9b9b", shape: () => svg("path", { d: "M-58 -26V-110A58 58 0 0 1 58 -110V-26Z" }) };
const MOUTHS = { smile: "M-24 0Q0 26 24 0", flat: "M-20 6H20", sad: "M-22 14Q0 -12 22 14", grin: "M-30 -4Q0 34 30 -4Z", oh: "M-9 6A9 9 0 1 0 9 6A9 9 0 1 0 -9 6" };
const isSly = (agent) => /^Mallory/.test(agent?.name);
const looksOf = (agent) => isSly(agent) ? SLY : LOOKS[agent?.name] ?? GUEST;
const agentOf = (id) => state.agents.find((agent) => agent.id === id);

const actors = new Map();  // who is standing on the record now
let wide = true, seen = 0, facing = 0, rate = 1, work = null, bubble = null;
const layer = {};

// Every movement can be hurried along, so Next, Skip and Stop never have to wait for one to end
const moves = new Set();
const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
function hurry() { for (const end of [...moves]) end(); }
// A scene that was left behind stops at its next pause, and never moves anything again
let epoch = 0;
const abandoned = () => new Promise(() => {});
function drop() { epoch += 1; hurry(); }
async function hold(ms) {
  const mine = epoch;
  await new Promise((resolve) => {
    const end = () => { clearTimeout(timer); moves.delete(end); resolve(); }, timer = setTimeout(end, ms / rate);
    moves.add(end);
  });
  if (mine !== epoch) await abandoned();
}
const placed = ({ x = 0, y = 0, size = 1, turn = 0 }) => `translate(${x}px,${y}px) rotate(${turn}deg) scale(${size})`;
async function move(node, to, ms = 500, easing = "cubic-bezier(.3,0,.2,1)") {
  const mine = epoch, from = node.spot ?? {}, next = { ...from, ...to };
  node.spot = next;
  node.style.transform = placed(next);
  node.style.opacity = next.fade ?? 1;
  if (still() || document.hidden) return;
  const glide = node.animate([{ transform: placed(from), opacity: from.fade ?? 1 }, { transform: placed(next), opacity: next.fade ?? 1 }], { duration: ms / rate, easing });
  // Timed by the clock as well, because a window that isn't being painted never finishes its animations
  await new Promise((resolve) => {
    const end = () => { clearTimeout(timer); moves.delete(end); glide.finish(); resolve(); }, timer = setTimeout(end, ms / rate + 20);
    moves.add(end);
  });
  if (mine !== epoch) await abandoned();
}

// The record

const step = () => Math.min(2.6, 340 / Math.max(records.length, 1));
const lands = (x) => SHARP - Math.sqrt(SHARP * SHARP - x * x);  // the top of the record curves away
const round = (r, turn) => `${(r * Math.sin(turn * Math.PI / 180)).toFixed(1)} ${(-r * Math.cos(turn * Math.PI / 180)).toFixed(1)}`;

function press() {
  const from = SHARP - 88, to = SHARP - 138, marks = [];
  for (const record of records) {
    if (record.seq > seen) break;
    const turn = record.seq * step(), kept = KEPT[record.kind]?.(record);
    if (!kept) { marks.push(svg("path", { class: "tick", d: `M${round(from - 20, turn)}L${round(to + 20, turn)}` })); continue; }
    const half = Math.min(1.15, step() * 0.46), fits = Math.min(1, half * from * Math.PI / 90 / 40), node = svg("g", { class: `memory${kept.bad ? " bad" : ""}`, "data-seq": record.seq },
      svg("title", {}, plain(record)),
      svg("path", { fill: kept.colour, d: `M${round(from, turn - half)}L${round(from, turn + half)}L${round(to, turn + half)}L${round(to, turn - half)}Z` }),
      svg("path", { class: "sign", transform: `rotate(${turn}) translate(0 ${-(from + to) / 2}) scale(${fits})`, d: kept.bad ? "M-11 -11L11 11M11 -11L-11 11" : "M-13 1L-4 10L13 -9" }));
    node.onclick = () => showRecord(record.seq);
    marks.push(node);
  }
  layer.marks.replaceChildren(...marks);
}
// What stays visible on the record. Everything else is a thin line, because TRACE keeps every event
const KEPT = {
  verdict: (r) => ({ bad: r.data.result === "failed", colour: r.data.result === "failed" ? "var(--red)" : looksOf(agentOf(r.data.worker)).colour }),
  incident: () => ({ bad: true, colour: "var(--red)" }),
  lesson: () => ({ colour: "var(--arc)" }),
};

async function spin(seq, ms = 900) {
  facing = seq;
  await move(layer.disc, { turn: -seq * step() }, ms, "cubic-bezier(.6,0,.2,1)");
}

// The agents

function figure(agent) {
  const looks = looksOf(agent), eyes = looks.eyes ?? -122, near = looks.near ?? 30;
  const eye = (side) => svg("g", { class: "eye" }, svg("circle", { cx: side * near, cy: eyes, r: 20, fill: "#fff" }), svg("circle", { class: "pupil", cx: side * near, cy: eyes, r: 10, fill: "#000" }));
  const mouth = svg("path", { class: "mouth", transform: `translate(0 ${eyes + 42})`, d: MOUTHS.smile });
  const body = svg("g", { class: "body" }, svg("path", { class: "legs", d: "M-30 -28V0M30 -28V0" }), looks.shape(),
    ...(looks.mask ? [svg("rect", { x: -80, y: eyes - 27, width: 160, height: 54, fill: "#000" })] : []), eye(-1), eye(1),
    svg("path", { class: "asleep", d: `M${-near - 14} ${eyes}H${-near + 14}M${near - 14} ${eyes}H${near + 14}` }), mouth);
  body.setAttribute("fill", looks.colour);
  body.style.animationDelay = `${-Math.random() * 3}s`;
  for (const one of body.querySelectorAll(".eye")) one.style.animationDelay = `${-agent.name.length * 1.3}s`;
  return { body, mouth };
}
// The same figure for the lists on other pages
function portrait(agent) {
  const { body, mouth } = figure(agent);
  if (agent.score < state.lowest) mouth.setAttribute("d", MOUTHS.sad);
  return svg("svg", { class: "portrait", viewBox: "-108 -216 216 218", "aria-hidden": true }, body);
}

function build(agent) {
  const { body, mouth } = figure(agent), size = svg("g", { class: "size" }, body), name = svg("text", { class: "called" }), root = svg("g", { class: "who", tabindex: 0, role: "button" }, size, name);
  root.onclick = () => { if (!telling) showAgent(agent.id); };
  root.onkeydown = (event) => { if (["Enter", " "].includes(event.key)) { event.preventDefault(); event.stopPropagation(); root.onclick(); } };
  layer.cast.append(root);
  return { id: agent.id, root, size, body, name, mouth };
}

// The three honest agents and the latest cheat have a place of their own. Anyone else visits while they matter
function cast(seq, visitors = [], scores = {}) {
  const here = (agent) => agent && joinedAt(agent) <= seq, sly = state.agents.findLast((agent) => isSly(agent) && here(agent));
  const [planner, author, examiner] = state.agents, spots = wide ? [-440, -215, 215, 440, -620, 620] : [-292, -108, 108, 292, -210, 210];
  const guests = visitors.map(agentOf).filter((agent) => here(agent) && ![planner, author, examiner, sly].includes(agent)).slice(0, wide ? 2 : 0);
  const seats = [planner, sly, author, examiner, ...guests].map((agent, n) => [agent, spots[n]]).filter(([agent]) => here(agent));
  for (const [id, actor] of actors) if (!seats.some(([agent]) => agent.id === id)) { actor.root.remove(); actors.delete(id); }
  for (const [agent, x] of seats) {
    const fresh = !actors.has(agent.id), actor = actors.get(agent.id) ?? build(agent);
    actors.set(agent.id, actor);
    const y = lands(x), score = scores[agent.id] ?? scoreAt(agent, seq);
    actor.x = x; actor.y = y;
    // Trust is size. 50 is where everyone starts
    const size = (0.3 + score / 71) * (wide ? 1 : 0.76);
    actor.tall = 190 * size;
    actor.root.setAttribute("transform", `translate(${x} ${y})`);
    actor.root.setAttribute("aria-label", `${agent.name}, trust ${score}. ${role(agent, score)}`);
    actor.root.classList.toggle("out", agent.removed || agent.stopped && !state.network_stopped);
    actor.name.setAttribute("y", wide ? 62 : 48);
    actor.name.replaceChildren(svg("tspan", { "font-weight": 700 }, agent.name), svg("tspan", { dx: 10, class: "points" }, score));
    if (fresh) { actor.size.spot = { size: 0 }; }
    if (actor.size.spot?.size !== size) move(actor.size, { size }, fresh ? 450 : 900, "cubic-bezier(.3,1.6,.5,1)");
  }
}

function feel(id, mouth) { actors.get(id)?.mouth.setAttribute("d", MOUTHS[mouth]); }
function look(x, y = -200) {
  for (const { root, x: from } of actors.values()) root.style.setProperty("--look", `translate(${(Math.sign(x - from) * Math.min(8, Math.abs(x - from) / 20)).toFixed(1)}px,${y < -260 ? -6 : y > 0 ? 7 : 0}px)`);
}
function gesture(id, name) {
  const actor = actors.get(id);
  if (!actor || still()) return;
  const paths = { jump: ["translateY(0)", "translateY(-46px)", "translateY(0)", "translateY(-22px)", "translateY(0)"], shake: ["translateX(0)", "translateX(-16px)", "translateX(16px)", "translateX(-12px)", "translateX(0)"] };
  actor.body.animate(paths[name].map((transform) => ({ transform })), { duration: 620 / rate, easing: "ease-in-out" });
}
const mood = (name) => { for (const one of ["remembering", "caught"]) document.documentElement.classList.toggle(one, one === name); };

// What they carry

function card(lines, { sign = "", tone = "", x = 0, y = -260, size = 1, fade = 1 } = {}) {
  const longest = Math.max(...lines.map((line) => line.length)), width = Math.max(200, 48 + longest * 23), height = 44 + lines.length * 46;
  const node = svg("g", { class: `card ${tone}` }, svg("rect", { x: -width / 2, y: -height / 2, width, height }),
    ...lines.map((line, n) => svg("text", { y: 46 * (n - (lines.length - 1) / 2) + 14 }, line)));
  node.wide = width; node.high = height;
  if (sign) stamp(node, sign, true);
  node.spot = { x, y, size: scale(size), fade };
  node.style.transform = placed(node.spot); node.style.opacity = fade;
  layer.cards.append(node);
  return node;
}
async function stamp(node, sign, now = false) {
  const mark = svg("g", { class: `stamp ${sign}` }, svg("circle", { r: 40 }), svg("path", { d: sign === "wrong" ? "M-15 -15L15 15M15 -15L-15 15" : "M-19 2L-6 15L19 -13" }));
  const spot = { x: node.wide / 2 - 4, y: -node.high / 2 + 4 };
  mark.spot = { ...spot, size: now ? 1 : 3, fade: now ? 1 : 0 };
  node.append(mark);
  await move(mark, { size: 1, fade: 1 }, 260);
}
const near = (id, up = 0) => { const actor = actors.get(id); return actor ? { x: actor.x, y: actor.y - actor.tall - 60 - up } : { x: 0, y: -520 }; };
const scale = (size) => size * (wide ? 1 : 1.15);

const carries = () => wide ? { x: 0, y: -240 } : { x: 0, y: -330 };
async function keep(node, seq) {  // into the record
  look(0, 60);
  await move(node, { x: 0, y: 116, size: scale(0.16), turn: 0 }, 620, "cubic-bezier(.6,-.2,.8,.6)");
  node.remove();
  seen = Math.max(seen, seq);
  press();
  const mark = layer.marks.querySelector(`[data-seq="${seq}"]`);
  if (mark && !still()) mark.animate([{ opacity: 0.2 }, { opacity: 1 }, { opacity: 0.4 }, { opacity: 1 }], { duration: 700 / rate });
}
async function remember(seq, lines, options = {}) {  // back out of the record
  mood("remembering");
  look(0, 60);
  await spin(seq);
  layer.beam.classList.add("on");
  const node = card(lines, { ...options, x: 0, y: 116, size: 0.16 });
  await move(node, { ...carries(), size: scale(1) }, 700, "cubic-bezier(.2,1.3,.4,1)");
  look(0, -300);
  return node;
}
async function forgetNothing(seq) {  // the lights come back, and the record returns to now
  layer.beam.classList.remove("on");
  mood("");
  await spin(seq, 600);
}
function speak(id, words) {
  hush();
  if (!words) return;
  bubble = card([words], { tone: "speech", ...near(id, 12), size: 0.2 });
  move(bubble, { size: scale(1) }, 260, "cubic-bezier(.3,1.6,.5,1)");
}
function hush() { bubble?.remove(); bubble = null; }

// Put everything where it was at one moment, with nothing in the air
function pose(seq, visitors) {
  layer.cards.replaceChildren();
  work = bubble = null;
  layer.beam.classList.remove("on");
  mood("");
  seen = seq;
  press();
  spin(seq, 500);
  cast(seq, visitors);
  for (const id of actors.keys()) feel(id, scoreAt(agentOf(id), seq) < state.lowest ? "sad" : "smile");
  look(0);
}

// One short sentence and one movement for each kind of event. Anything not listed is only a line on the record

const sumOf = ({ expression = "", answer = "" } = {}) => {
  const share = /^\s*([\d.]+)\s*\/\s*100\s*\*\s*([\d.]+)\s*$/.exec(expression);
  return `${share ? `${share[1]}% of ${share[2]}` : expression} = ${answer}`;
};
function wrongSum(verdict) {
  const number = Number(/^Question (\d+) says/.exec(verdict.data.reasons?.[0])?.[1]);
  const delivery = records.find((r) => r.kind === "delivery" && r.data.contract === verdict.data.contract);
  const sum = number && delivery?.data.output?.[number - 1];
  return sum && sumOf(sum).length < 24 ? sumOf(sum) : "Wrong work";
}
// The easiest sum to check by eye, or how many there were
function easySum(output = []) {
  const easy = output.map(sumOf).find((sum) => /^[\d.]+% of [\d.]+ = [\d.]+$/.test(sum));
  return easy ?? (output.length ? `${output.length} right answers` : "Good work");
}
const lastOf = (id, before) => records.findLast((r) => r.kind === "verdict" && r.data.worker === id && r.seq < before);

const ACTS = {
  profile: async (r) => { gesture(r.data.agent ?? r.envelope.body.agent, "jump"); await hold(500); },
  goal: async () => {
    const job = card(["New job"], { y: -700 }), planner = state.agents[0].id;
    look(0, -400);
    await move(job, near(planner), 700);
    gesture(planner, "jump");
    await hold(500);
    await move(job, { size: 0.1, fade: 0 }, 250);
    job.remove();
  },
  discovery: async (r) => {
    const out = r.data.skipped.find((one) => agentOf(one.agent ?? one.id) && isSly(agentOf(one.agent ?? one.id)) && /below/.test(one.reason)), [best] = r.data.ranked;
    const bad = out && records.findLast((one) => ["verdict", "incident"].includes(one.kind) && one.seq < r.seq && KEPT[one.kind](one).bad);
    const past = bad ?? (best && lastOf(best.agent, r.seq));
    if (past) {
      const node = await remember(past.seq, [nameOf(bad ? out.agent ?? out.id : best.agent), bad ? "Cheated" : "Good work"], { sign: bad ? "wrong" : "right" });
      if (bad) { gesture(out.agent ?? out.id, "shake"); feel(out.agent ?? out.id, "sad"); }
      await hold(900);
      await move(node, { ...near(state.agents[0].id), size: 0.1, fade: 0 }, 400);
      node.remove();
      await forgetNothing(r.seq);
    }
    if (best) { gesture(best.agent, "jump"); feel(best.agent, "grin"); await hold(500); }
  },
  contract: async (r) => {
    if (!r.data.terms.lessons.length) return;
    const node = card(["Show your", "working"], { tone: "note", y: 116, size: 0.16 });
    await move(node, { ...near(r.data.worker), size: scale(0.8) }, 700);
    await hold(600);
    await move(node, { size: 0.1, fade: 0 }, 250);
    node.remove();
  },
  delivery: async (r) => {
    work?.remove();
    work = card(["Finished work"], { ...near(r.envelope.body.agent), size: 0.2 });
    await move(work, { ...carries(), size: scale(1) }, 600);
    await hold(400);
  },
  checked: async () => { if (work) { await stamp(work, "right"); await hold(400); } },
  verdict: async (r) => {
    const failed = r.data.result === "failed", who = r.data.worker;
    if (failed || !work) { work?.remove(); work = card([failed ? wrongSum(r) : `${nameOf(who)} did it right`], carries()); }
    if (!work.querySelector(".stamp")) await stamp(work, failed ? "wrong" : "right");
    if (failed) mood("caught");
    feel(who, failed ? "sad" : "grin");
    gesture(who, failed ? "shake" : "jump");
    await hold(700);
    const node = work;
    work = null;
    await keep(node, r.seq);
    cast(r.seq, [who]);
    await hold(700);
    mood("");
  },
  lesson: async (r) => {
    const node = card(["Show your", "working"], { tone: "note", ...carries(), size: 0.2 });
    await move(node, { size: scale(1) }, 300);
    await hold(700);
    await keep(node, r.seq);
  },
  incident: async (r) => {
    const from = r.data.culprit ?? state.agents.findLast(isSly)?.id;
    const node = card([r.data.culprit ? "Caught" : "Fake"], { ...near(from), size: 0.2 });
    feel(from, "grin");
    await move(node, { ...carries(), size: scale(1) }, 450);
    await stamp(node, "wrong");
    mood("caught");
    gesture(from, "shake"); feel(from, "oh");
    await hold(500);
    await keep(node, r.seq);
    cast(r.seq);
    mood("");
  },
  rating: async (r) => {
    const node = card(["★★★★★".slice(0, r.data.stars)], { ...near(r.envelope.body.agent), size: 0.2 });
    await move(node, { ...near(r.data.about), size: scale(1) }, 400);
    await move(node, { y: "-150", size: 0.3, fade: 0 }, 350);
    node.remove();
  },
  publish: async () => {
    const node = card(["Worksheet"], { sign: "right", ...near(state.agents[0].id), size: 0.2 });
    for (const agent of state.agents.slice(0, 3)) { feel(agent.id, "grin"); gesture(agent.id, "jump"); }
    await move(node, { ...carries(), size: scale(1.2) }, 600);
    await hold(900);
    await move(node, { y: -760, fade: 0 }, 450);
    node.remove();
  },
};
// How long each takes at normal speed, so that a long attack can be told in the time there is
const TAKES = { profile: 500, goal: 1450, discovery: 3600, contract: 800, delivery: 1000, checked: 650, verdict: 2300, lesson: 1600, incident: 2300, rating: 750, publish: 1950 };

async function act(record) {
  const involved = [record.message.from, record.message.to, record.data.worker, record.data.about].filter((id) => id && agentOf(id));
  cast(record.seq, involved);
  try { await ACTS[record.kind]?.(record); } catch (error) { console.error(error); layer.cards.replaceChildren(); work = null; mood(""); }
  seen = Math.max(seen, record.seq);
  press();
  await spin(record.seq, 220);
}

// Follow what is happening. The stage is behind only while there is something to show

let acted = 0, acting = false, until = Infinity, caption = null, calm = [];
const onStage = () => document.documentElement.dataset.view === "home" && !$("sheet").open;
function caughtUp() { return acting ? new Promise((resolve) => calm.push(resolve)) : Promise.resolve(); }

async function follow() {
  if (acting || telling || !layer.disc) return;
  // An attack is told try by try once it is over, because dozens of messages a second say nothing
  if (!onStage() || attacking?.told) { acted = records.length; return; }
  if (acted >= Math.min(until, records.length)) return;
  acting = true;
  drawHome();
  while (acted < Math.min(until, records.length) && onStage() && !telling) {
    const waiting = records.slice(acted, until), needs = waiting.reduce((sum, r) => sum + (TAKES[r.kind] ?? 0), 0);
    rate = Math.max(1, needs / (hosted || until < Infinity ? 24000 : 5000));
    const record = waiting[0];
    acted = record.seq;
    if (SHORT[record.kind]) { caption = { title: SHORT[record.kind](record) ?? caption?.title ?? "", bad: isBad(record) }; drawHome(); }
    await act(record);
  }
  if (until === Infinity) acted = records.length;
  until = Infinity;
  // While the agents are still thinking, the last picture and its words stay
  const more = working();
  rate = 1; acting = false;
  if (!more) caption = null;
  if (!telling) { if (!more) pose(records.length); drawHome(); drawPlayer(); }
  for (const done of calm.splice(0)) done();
}
let cutTries = null;
async function showTries(name, report) {
  const words = ATTACKS[name], sly = state.agents.findLast(isSly);
  if (!sly || !onStage()) return;
  acting = true;
  acted = records.length;
  const cut = new Promise((resolve) => { cutTries = resolve; });
  const all = async () => {
    for (const [n, one] of report.steps.entries()) {
      caption = { title: words.tries[n] };
      drawHome();
      pose(records.length);
      cast(records.length, [], { [sly.id]: one.before });
      feel(sly.id, "grin");
      look(0);
      gesture(sly.id, "jump");
      await hold(1100);
      const node = card([one.got_through ? "It worked" : one.after < one.before ? "Caught" : words.blocked], { ...near(sly.id), size: 0.2 });
      await move(node, { ...carries(), size: scale(1.15) }, 450);
      // The one that works is the one that matters, so it stays longest
      if (one.got_through) { mood("caught"); for (const agent of state.agents.slice(0, 3)) feel(agent.id, "oh"); }
      else { await stamp(node, "wrong"); feel(sly.id, one.after < one.before ? "sad" : "flat"); gesture(sly.id, "shake"); }
      cast(records.length, [], { [sly.id]: one.after });
      await hold(one.got_through ? 2600 : 1200);
    }
  };
  await Promise.race([all(), cut]);
  cutTries = null;
  acting = false;
  caption = null;
  pose(records.length);
  for (const done of calm.splice(0)) done();
}
function skipAhead() { if (cutTries) { drop(); cutTries(); return; }  acted = records.length; until = Infinity; if (acting) rate = 1000; hurry(); }
async function replay(from, to) {
  skipAhead();
  await caughtUp();
  go("home");
  pose(from - 1);
  acted = from - 1; until = to;
  follow();
}

// The size of the window decides how the stage is laid out

function fitStage() {
  const box = $("scene").getBoundingClientRect();
  if (!box.width || !box.height) return;
  const ratio = box.width / box.height, was = wide;
  wide = ratio > 1.05;
  const width = wide ? Math.max(1130, 840 * ratio) : 800, height = width / ratio;
  // A phone stacks its buttons, so the agents stand high enough to stay above them
  const depth = wide ? DEPTH : 100 + 150 * width / box.width;
  $("scene").setAttribute("viewBox", `${-width / 2} ${depth - height} ${width} ${height}`);
  if (state && !acting && !telling && (was !== wide || !actors.size)) pose(Math.min(acted || records.length, records.length));
}

function setStage() {
  Object.assign(layer, { marks: svg("g", {}), beam: svg("path", { class: "beam", d: "M-34 116L-250 -420H250L34 116Z" }), cast: svg("g", {}), cards: svg("g", {}) });
  const print = Array.from({ length: 15 }, (_, n) => svg("text", { class: "print", transform: `rotate(${n * 24}) translate(0 ${-(SHARP - 194)})` }, "TRACE"));
  layer.disc = svg("g", {}, svg("circle", { class: "vinyl", r: SHARP }),
    ...[78, 148, 206, 248, 288].map((inset) => svg("circle", { class: "line", r: SHARP - inset })), ...print, layer.marks);
  $("scene").replaceChildren(layer.beam, svg("g", { transform: `translate(0 ${SHARP})` }, layer.disc), layer.cast, layer.cards);
  acted = records.length;
  fitStage();
  pose(records.length);
  new ResizeObserver(fitStage).observe($("scene"));
}
