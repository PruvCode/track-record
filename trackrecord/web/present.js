// Presenting mode: one button moves the demonstration on. Every scene really runs on this network, so nothing here
// says how it will end. These controls only change what is shown. Stopping the agents stays with the red button.

const demo = "demo" in document.documentElement.dataset;
let presenting = false, scene = 0, moving = false, failed = false;

const latestSkip = () => records.findLast((record) => record.kind === "discovery" && record.hiring.candidates.some((one) => !one.eligible && one.evidence));
const results = new Map();
async function runOnce(name) {
  // Going back to a scene shows what happened, instead of doing it a second time
  if (!results.has(name)) {
    // The page was refreshed while this was running. It goes on without the page, so wait for it
    while (state.busy === `attack:${name}`) await new Promise((resolve) => { setTimeout(resolve, 200); });
    const saved = await (await api(`/api/attacks/${name}`)).json();
    results.set(name, saved ?? await attack(name));
  }
  showReport(ATTACKS[name].label, results.get(name));
}

const SCENES = [
  { title: "The question", run: () => go("home") },
  { title: "Meet the agents", run: () => go("agents") },
  { title: "A cheat arrives", run: () => { go("home"); return runOnce("bad-work"); } },
  { title: "Why Mallory lost trust", run: () => {
    go("home");
    const fail = latestFail();
    if (!fail) throw new Error("Nobody has failed on this network yet. Go back one step and let Mallory try.");
    showChange(state.agents.find((agent) => agent.name === fail.name).id, fail.record);
  } },
  { title: "Why Mallory isn't hired again", run: () => {
    go("home");
    const search = latestSkip();
    if (!search) throw new Error("Nobody has been turned away on this network yet. Go back two steps and let Mallory try.");
    showRecord(search.seq);
  } },
  { title: "What the network learned", run: () => { go("home"); return showLearned(); } },
  { title: "Who talked to whom", talk: true, run: () => {
    go("home");
    const task = state.tasks.findLast((one) => one.status === "done"), end = records.findLast((record) => record.task === task?.id)?.seq;
    if (!task) return;
    wind(Math.max(1, records.find((record) => record.task === task.id).seq));
    playback(end, 20000);
  } },
  { title: "Pretending to be someone else", run: () => { go("home"); return runOnce("impersonation"); } },
  { title: "Fake reviews", run: () => { go("home"); return runOnce("fake-reviews"); } },
  { title: "Changing the past", run: () => { go("home"); return runOnce("edited-history"); } },
  { title: "Now stop them, with the red button", run: async () => {
    go("home");
    if (!state.network_stopped && !working()) await command("goal", { text: GOAL });
  } },
  { title: "Press Start again, and they finish", run: () => go("home") },
  { title: "Is it safe?", run: () => go("safety") },
];

function rememberScene(number) {
  try { if (number === null) sessionStorage.removeItem("scene"); else sessionStorage.setItem("scene", number); } catch { /* starts from the first scene */ }
}

async function playScene(number) {
  if (moving || !state) return;
  scene = Math.max(0, Math.min(SCENES.length - 1, number));
  rememberScene(scene);
  moving = true;
  ending = null;
  wind(null);
  finished = null;
  if (talking !== Boolean(SCENES[scene].talk)) toggleTalk(Boolean(SCENES[scene].talk));
  drawPresenter();
  failed = !await attempt(() => SCENES[scene].run());
  moving = false;
  drawPresenter();
}

function present(on) {
  if (on === presenting) return;
  presenting = on;
  document.documentElement.classList.toggle("presenting", on);
  $("presenter").hidden = !on;
  if (guide) endGuide();
  if (on) playScene(scene);
  else { rememberScene(null); scene = 0; if (talking) toggleTalk(false); }
}

function drawPresenter() {
  if (!presenting) return;
  const put = (id, value) => { if ($(id).textContent !== value) $(id).textContent = value; };
  put("scene-number", `${scene + 1} of ${SCENES.length}`);
  put("scene-title", SCENES[scene].title);
  put("scene-next", moving ? "Working…" : failed ? "Try again" : "Next");
  put("scene-pause", playing ? "Pause" : "Play");
  $("scene-next").disabled = moving || !failed && scene === SCENES.length - 1;
  $("scene-back").disabled = moving || !scene;
  $("scene-now").hidden = at === null;
  $("scene-pause").hidden = !state?.tasks.length || moving;
}

$("present").onclick = () => present(true);
$("scene-leave").onclick = () => { present(false); go("home"); };
$("scene-next").onclick = () => playScene(failed ? scene : scene + 1);
$("scene-back").onclick = () => playScene(scene - 1);
$("scene-pause").onclick = () => { if (state) playback(); };
$("scene-now").onclick = () => { ending = null; wind(null); };
$("scene-evidence").onclick = () => { if (records.length) showRecord(at ?? picked ?? records.at(-1).seq); };
$("scene-technical").onclick = () => {
  technicalOpen = !technicalOpen;
  $("scene-technical").setAttribute("aria-pressed", technicalOpen);
  $("sheet-body").querySelectorAll("details").forEach((node) => { node.open = technicalOpen; });
};
// The keys that a presenter's clicker sends
addEventListener("keydown", (event) => {
  if (!presenting || !["PageDown", "PageUp"].includes(event.key) || event.target.closest?.("#arm, input")) return;
  event.preventDefault();
  $(event.key === "PageDown" ? "scene-next" : "scene-back").click();
});

// A refresh goes back to the same scene
let remembered = null;
try { remembered = sessionStorage.getItem("scene"); } catch { /* private browsing */ }
if (demo || remembered !== null) {
  scene = Math.min(Number(remembered) || 0, SCENES.length - 1);
  const wait = setInterval(() => { if (state) { clearInterval(wait); present(true); } }, 50);
}
