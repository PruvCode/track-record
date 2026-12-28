// The story: the same job, asked for twice. The first time TRACE is empty, so the loudest promise wins.
// The second time it remembers. Every moment is found in this network's own records, and nothing is made up.

let telling = null, erased = null;
const NEXT = 2400;  // how long the last picture of each scene stays, so it can be taken in

function plot() {
  const first = (test, after = 0) => records.find((r) => r.seq > after && test(r));
  const last = (test, before) => records.findLast((r) => r.seq < before && test(r));
  const search = (r) => r.kind === "discovery" && r.data.skill === WRITE, goal = (r) => r.kind === "goal";
  const hired = first((r) => r.kind === "contract" && r.data.skill === WRITE && isSly(agentOf(r.data.worker)) && r.data.requester === state.agents[0].id);
  const asked = hired ? last(goal, hired.seq) : records.findLast(goal);
  if (!hired) return { asked };
  const wrong = first((r) => r.kind === "verdict" && r.data.contract === hired.seq && r.data.result === "failed");
  if (!wrong) return { asked, hired, searched: last(search, hired.seq) };
  const lesson = first((r) => r.kind === "lesson", wrong.seq);
  const right = first((r) => r.kind === "verdict" && r.data.result === "passed" && r.data.worker === state.agents[1].id, wrong.seq);
  const again = right && first(goal, right.seq), found = again && first((r) => search(r) && r.data.skipped.some((one) => /below/.test(one.reason)), again.seq);
  const deal = found && first((r) => r.kind === "contract" && r.data.terms.lessons.length, found.seq);
  return { asked, hired, searched: last(search, hired.seq), wrong, lesson, right, again, found, deal };
}

const tell = (title, bad = false) => { caption = { title, bad }; drawHome(); };
// Her own words, from the end of her profile
const pitch = (id) => `“${agentOf(id).about.trim().split(/(?<=\.)\s+/).at(-1)}”`;
const planner = () => state.agents[0].id, slyOne = (p) => p.hired.data.worker;

// Each scene says which record it needs, where everything stands when it opens, and what moves
const SCENE = [
  { needs: (p) => p.asked, from: (p) => p.asked.seq, run: async () => {
    tell("You need a maths worksheet.");
    const job = card(["8 questions"], { y: -760 });
    look(0, -400);
    await hold(500);
    await move(job, near(planner()), 800);
    gesture(planner(), "jump");
  } },
  { needs: (p) => p.hired, from: (p) => p.searched.seq, run: async () => {
    tell("Who is good at maths?");
    look(0, 60);
    await hold(1300);
    const node = await remember(facing, ["No past work"]);
    tell("Nobody has a past yet.");
    await hold(NEXT);
    await move(node, { y: 116, size: 0.16 }, 400);
    node.remove();
    mood(""); layer.beam.classList.remove("on");
  } },
  { needs: (p) => p.hired, from: (p) => p.hired.seq, run: async (p) => {
    const id = slyOne(p);
    tell("So the loudest one gets the job.");
    look(actors.get(id).x);
    feel(id, "grin");
    speak(id, pitch(id));
    gesture(id, "jump");
  } },
  { needs: (p) => p.wrong, from: (p) => p.wrong.seq - 1, run: async (p) => {
    const id = slyOne(p);
    tell("But her answer is wrong.");
    const node = card([wrongSum(p.wrong)], { ...near(id), size: 0.2 });
    feel(id, "grin");
    await move(node, { ...carries(), size: scale(1.25) }, 700);
    await hold(900);
    await stamp(node, "wrong");
    mood("caught");
    feel(id, "oh");
    for (const agent of state.agents.slice(0, 3)) feel(agent.id, "flat");
  } },
  { needs: (p) => p.wrong, from: (p) => p.wrong.seq - 1, run: async (p) => {
    const id = slyOne(p), node = card([wrongSum(p.wrong)], { sign: "wrong", ...carries() });
    tell("TRACE writes it down.");
    feel(id, "oh");
    await hold(700);
    await keep(node, p.wrong.seq);
    await spin(p.wrong.seq, 300);
    cast(p.wrong.seq);
    feel(id, "sad");
    gesture(id, "shake");
    await hold(500);
    tell("Less trust makes you smaller.");
  } },
  { needs: (p) => p.right, from: (p) => p.right.seq - 1, run: async (p) => {
    const id = p.right.data.worker, handed = records.find((r) => r.kind === "delivery" && r.data.contract === p.right.data.contract);
    tell("Author does it properly.");
    const node = card([easySum(handed?.data.output)], { ...near(id), size: 0.2 });
    await move(node, { ...carries(), size: scale(1.25) }, 700);
    await stamp(node, "right");
    feel(id, "grin");
    await hold(900);
    tell("TRACE writes that down too.");
    await keep(node, p.right.seq);
    cast(p.right.seq);
    gesture(id, "jump");
  } },
  { needs: (p) => p.again, from: (p) => p.again.seq, run: async () => {
    tell("Now the very same job again.");
    const job = card(["8 questions"], { y: -760 });
    look(0, -400);
    await hold(300);
    await move(job, near(planner()), 800);
    gesture(planner(), "jump");
  } },
  { needs: (p) => p.found, from: (p) => p.found.seq, run: async (p) => {
    const id = slyOne(p);
    tell("This time, TRACE remembers.");
    speak(id, pitch(id));
    feel(id, "grin");
    await hold(900);
    hush();
    const node = await remember(p.wrong.seq, [wrongSum(p.wrong)], { sign: "wrong" });
    feel(id, "oh");
    await hold(1100);
    await move(node, { ...near(planner()), size: scale(0.75) }, 600);
    feel(planner(), "flat");
    gesture(planner(), "shake");
    await hold(300);
    feel(id, "sad");
    gesture(id, "shake");
  } },
  { needs: (p) => p.deal, from: (p) => p.deal.seq, run: async (p) => {
    const id = p.deal.data.worker;
    tell(`${nameOf(id)} gets the job.`);
    feel(id, "grin");
    gesture(id, "jump");
    await hold(1300);
    const node = await remember(p.lesson.seq, ["Show your", "working"], { tone: "note" });
    tell("And TRACE passes on the lesson.");
    await hold(900);
    await move(node, near(id), 600);
    await hold(700);
    layer.beam.classList.remove("on"); mood("");
  } },
  { needs: () => erased, from: () => records.length, run: async () => {
    const id = state.agents.findLast(isSly).id, target = erased.record ?? latestFail().record;
    tell("Mallory tries to erase it.");
    await spin(target, 1000);
    const mark = layer.marks.querySelector(`[data-seq="${target}"]`), wobble = mark && !still() && mark.animate([{ transform: "translate(0,0)" }, { transform: "translate(5px,-5px)" }, { transform: "translate(-5px,4px)" }, { transform: "translate(0,0)" }], { duration: 160, iterations: 9 });
    feel(id, "grin");
    const rubber = card(["Erase"], { ...near(id), size: 0.4 });
    await move(rubber, { x: 0, y: 40, size: scale(0.7) }, 600);
    await hold(700);
    wobble?.cancel?.();
    const caught = erased.steps.filter((one) => !one.got_through).length;
    mood("caught");
    move(rubber, { ...near(id), y: -620, turn: 200, fade: 0 }, 600);
    for (const agent of state.agents.slice(0, 3)) { feel(agent.id, "oh"); gesture(agent.id, "jump"); }
    feel(id, "sad");
    gesture(id, "shake");
    // Honest about the one that worked. The Safety page says which
    tell("The others notice.", false);
    caption.text = `She tried ${erased.steps.length} ways. They caught ${caught}.`;
    drawHome();
  } },
];

// The page reloads when the story needs an empty network, and then goes straight on
function carryOn() {
  try { if (!sessionStorage.getItem("story")) return; sessionStorage.removeItem("story"); } catch { return; }
  tellStory();
}
async function tellStory(from = 0) {
  if (!state) return;
  if (presenting) present(false);  // one set of buttons at a time
  skipAhead();
  await caughtUp();
  if (document.documentElement.dataset.view !== "home") go("home");
  const p = plot();
  if (!p.wrong && !attackWait) {
    // It starts with an empty memory. The network that is here now is kept, and can be brought back
    if (state.tasks.length || state.network_stopped) { try { sessionStorage.setItem("story", "1"); } catch { /* starts from the first page */ } startFresh(); return; }
    attempt(cheatForReal);
  } else if (!erased) prepare();
  const mine = telling = { scene: from, paused: false, stop: false };
  document.documentElement.classList.add("telling");
  acted = records.length;
  play(mine);
}
// The attacks really run, while the story is being told
async function cheatForReal() {
  attackWait = (async () => (await api("/api/attacks/bad-work", {})).json())();
  try { await attackWait; } finally { attackWait = null; }
  await refresh();
  await prepare();
}
async function prepare() {
  await attempt(async () => {
    erased = await (await api("/api/attacks/edited-history")).json();
    if (erased || attackWait) return;
    attackWait = (async () => (await api("/api/attacks/edited-history", {})).json())();
    try { erased = await attackWait; } finally { attackWait = null; }
    await refresh();
  });
}

async function play(mine) {
  const current = () => telling === mine && !mine.stop;
  while (current() && mine.scene < SCENE.length) {
    const number = mine.scene, scene = SCENE[number];
    mine.jump = false;
    rate = 1;
    for (let waited = 0; current() && !scene.needs(plot()); waited += 100) {
      if (!attackWait && waited > 25000) { endStory(); say("The story couldn't go on. Start a fresh network under Memory, then try again."); return; }
      await new Promise((resolve) => { setTimeout(resolve, 100); });
    }
    if (!current()) return;
    const p = plot();
    pose(scene.from(p), []);
    caption = null;
    // Next, Back and Skip cut a scene off wherever it is
    await Promise.race([scene.run(p).then(() => hold(NEXT)), new Promise((resolve) => { mine.cut = resolve; })]);
    while (current() && mine.paused && !mine.jump) await new Promise((resolve) => { setTimeout(resolve, 80); });
    if (!current()) return;
    if (mine.scene === number) mine.scene += 1;
  }
  if (current()) endStory(true);
}
function turnPage(by) {
  if (!telling) return;
  telling.scene = Math.max(0, telling.scene + by);
  telling.jump = true;
  telling.paused = false;
  drop();
  telling.cut?.();
  drawHome();
}
function endStory(toldAll = false) {
  if (!telling) return;
  telling.stop = true;
  drop();
  telling.cut?.();
  telling = null;
  rate = 1;
  document.documentElement.classList.remove("telling");
  hush();
  caption = null;
  acted = records.length;
  finished = toldAll ? { title: "Good work is remembered. So\u00a0is\u00a0cheating.", actions: [{ label: "Now you try", go: giveJob }, { label: "Watch again", go: () => tellStory() }] } : null;
  pose(records.length);
  if (toldAll) for (const agent of state.agents.slice(0, 3)) { feel(agent.id, "grin"); gesture(agent.id, "jump"); }
  drawHome();
}

$("story-back").onclick = () => turnPage(-1);
$("story-next").onclick = () => turnPage(1);
$("story-pause").onclick = () => { telling.paused = !telling.paused; drawHome(); };
$("story-skip").onclick = () => endStory();
$("start-guide").onclick = () => { go("home"); tellStory(); };
// Anywhere on the picture moves on, and so do the keys people try first
$("scene").addEventListener("click", () => turnPage(1));
addEventListener("keydown", (event) => {
  if (!telling || event.target.closest?.("button, input")) return;
  const by = { ArrowRight: 1, " ": 1, Enter: 1, ArrowLeft: -1 }[event.key];
  if (event.key === "Escape") endStory();
  else if (by) { event.preventDefault(); turnPage(by); }
});
