// Who talked to whom. An optional second way to look at the same history: it shows one real message at a time,
// and every message goes through the network. Names are as big as their trust, as everywhere else.

let talking = false, drawn = null;
const PLACES = { operator: [0, -415], trace: [0, 395] };
const SEATS = [[-335, -215], [335, -215], [335, 205], [-335, 205], [-335, -5], [335, -5]];

function toggleTalk(on = !talking) {
  talking = on;
  drawn = null;
  $("talk").hidden = !on;
  document.documentElement.classList.toggle("talking", on);
  $("view").textContent = on ? "Show the record" : "Show who talked to whom";
  $("view").setAttribute("aria-pressed", on);
  drawTalk();
}

function drawTalk() {
  if (!talking || !state || !records.length) return;
  const record = recordAt(at ?? records.at(-1).seq);
  if (!record || drawn === `${record.seq}/${records.length}`) return;
  drawn = `${record.seq}/${records.length}`;
  const { message } = record, here = (agent) => joinedAt(agent) <= record.seq;
  // The honest agents and the latest cheat always have a seat. Anyone else sits down only while they talk
  const cheater = state.agents.findLast((agent, n) => n > 2 && /^Mallory/.test(agent.name) && here(agent));
  const seated = [...state.agents.slice(0, 3), cheater].map((agent) => agent?.id);
  for (const id of [message.from, message.to]) if (id !== "network" && !(id in PLACES) && !seated.includes(id)) seated.push(id);
  const place = (id) => id === "network" ? [0, -5] : PLACES[id] ?? SEATS[seated.indexOf(id)];
  const bad = isBad(record) || message.blocked, active = new Set([message.from, message.to]);

  const spoke = (id) => { const [x, y] = place(id); return svg("path", { class: "wire", d: `M${x} ${y}L0 -5` }); };
  const shown = seated.map((id, n) => [id, n]).filter(([id]) => id && (id === "stranger" || here(state.agents.find((agent) => agent.id === id)))).map(([id]) => id);
  const everyone = ["operator", "trace", ...shown];
  const [ax, ay] = place(message.from), [bx, by] = place(message.to);
  const route = message.from === message.to ? [] : [message.from !== "network" ? `M${ax} ${ay}L0 -5` : "", message.to !== "network" ? `M0 -5L${bx} ${by}` : ""].filter(Boolean);
  // The arrow sits between the middle and whoever receives the message, or on the way in when the network receives it
  const [tx, ty, ux, uy] = message.to === "network" ? [ax, ay, -1, -1] : [bx, by, 1, 1], length = Math.hypot(tx, ty + 5) || 1;
  const dx = tx / length, dy = (ty + 5) / length, mid = message.to === "network" ? 175 : 205;
  const arrow = `M${dx * mid - dy * 17} ${-5 + dy * mid + dx * 17}L${dx * (mid + 30 * ux)} ${-5 + dy * (mid + 30 * uy)}L${dx * mid + dy * 17} ${-5 + dy * mid - dx * 17}Z`;

  const node = (id) => {
    const agent = state.agents.find((one) => one.id === id), [x, y] = place(id), score = agent ? scoreAt(agent, record.seq) : 0;
    const name = { operator: "You", trace: "TRACE memory", stranger: "A stranger" }[id] ?? agent.name, size = agent ? 24 + score * 0.42 : 38;
    const wide = Math.max(name.length * size * 0.56, 90), group = svg("g", { class: `person${active.has(id) ? " on" : ""}${agent && score < state.lowest ? " low" : ""}`,
      tabindex: 0, role: "button", "aria-label": `Messages of ${name}` },
    svg("rect", { x: x - wide / 2 - 14, y: y - size * 0.62, width: wide + 28, height: size * 1.1 + (agent ? 30 : 0) }),
    svg("text", { x, y: y + size * 0.25, "font-size": size }, name),
    ...(agent ? [svg("text", { x, y: y + size * 0.25 + 30, "font-size": 21, class: "small" }, `Trust ${score}`)] : []));
    group.onclick = () => showMessages(id, name);
    group.onkeydown = (event) => { if (["Enter", " "].includes(event.key)) { event.preventDefault(); group.onclick(); } };
    return group;
  };
  const hub = svg("g", { class: `hub${active.has("network") ? " on" : ""}` }, svg("circle", { cx: 0, cy: -5, r: 112 }),
    svg("text", { x: 0, y: -4, "font-size": 34 }, "Network"), svg("text", { x: 0, y: 28, "font-size": 19, class: "small" }, "checks everything"));
  const focused = document.activeElement?.getAttribute?.("aria-label");
  $("map").replaceChildren(...everyone.map(spoke), ...route.map((d, n) => svg("path", { class: `sent${bad ? " wrong" : ""}`, d, pathLength: 1, style: `animation-delay:${n * 0.28}s` })),
    ...(route.length ? [svg("path", { class: `head${bad ? " wrong" : ""}`, d: arrow })] : []), hub, ...everyone.map(node));
  if (focused?.startsWith("Messages of")) $("map").querySelector(`[aria-label="${CSS.escape(focused)}"]`)?.focus();
  // On the first page the headline already says what this message was
  $("said").textContent = at !== null && document.documentElement.dataset.view === "home" ? "See the evidence" : `${plain(record)}.`;
  $("said").onclick = () => showRecord(record.seq);
}

function showMessages(id, name) {
  const mine = records.filter((record) => record.seq <= (at ?? Infinity) && [record.message.from, record.message.to].includes(id));
  show(name === "You" ? "Between you and the network" : name, text("p", `${mine.length} ${mine.length === 1 ? "message" : "messages"}, newest first.`, "lead"),
    state.agents.some((agent) => agent.id === id) ? button("Why it has this trust", () => showAgent(id)) : null,
    id === "trace" ? button("What did the network learn?", showLearned) : null,
    mine.reverse().slice(0, 60).map((record) => el("button", { type: "button", className: `cause${isBad(record) ? " bad" : ""}`, onclick: () => showRecord(record.seq) }, plain(record))),
    mine.length > 60 ? text("p", "Older messages are under History.", "soft") : null);
}
