// The trust and safety report. The network counts and judges everything (report.py). This page only lays it out.

let reported = null, loading = false;

async function loadReport() {
  const now = `${state?.network}/${state?.records}/${state?.busy}`;
  if (!state || loading || reported === now) return;
  loading = true;
  await attempt(async () => { drawReport(await (await api("/api/report")).json()); reported = now; });
  loading = false;
}

async function save(path, name, type) {
  await attempt(async () => {
    const url = URL.createObjectURL(new Blob([await (await api(path)).text()], { type }));
    el("a", { href: url, download: name }).click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  });
}

function drawReport(report) {
  const opened = new Set([...$("report").querySelectorAll("details[open]")].map((node) => node.dataset.name));
  const scenario = (one) => {
    const words = ATTACKS[one.name], worked = one.steps.filter((step) => step.outcome === "Known limit").length;
    const result = !one.tested ? "Not tested yet" : worked ? `${one.steps.length - worked} of ${one.steps.length} tricks failed` : `All ${one.steps.length} tricks failed`;
    const node = el("details", { open: opened.has(one.name) }, el("summary", {}, text("b", one.title), text("span", result, worked ? "low" : "")),
      one.tested ? one.steps.map((step, n) => el("div", { className: "trick" }, text("b", words.steps[n]),
        text("span", OUTCOMES[step.outcome] + (step.as_expected ? "" : ", which was not expected"), step.outcome === "Known limit" || !step.as_expected ? "low" : ""),
        text("span", step.before === step.after ? `Trust stayed at ${step.after}` : `Trust went from ${step.before} to ${step.after}`, "soft"),
        text("p", step.observed, "soft"))) : null,
      text("p", `Known limit: ${one.limit}`, "limit"),
      one.records ? button("See the first event", () => { go("home"); showRecord(one.records[0]); }, "link") : null,
      el("div", { className: "buttons" }, button(one.tested ? "Run it again" : "Try it now", () => attempt(async () => showReport(words.label, await attack(one.name))))));
    node.dataset.name = one.name;
    return node;
  };
  const agree = new Intl.ListFormat("en-GB").format(report.history.agents_that_agree);
  $("report").replaceChildren(
    el("section", {}, text("h3", "The attacks"), ...report.scenarios.map(scenario)),
    el("section", {}, text("h3", "What happened here"),
      el("dl", { className: "counts" }, ...Object.entries(report.numbers).map(([name, value]) => el("div", {}, text("dt", name), text("dd", String(value))))),
      text("p", `All ${report.history.records} events are signed and in order.${agree ? ` ${agree} each keep a note that agrees.` : ""}`)),
    el("section", {}, text("h3", "What this can't do yet"), el("ul", { className: "limits" }, ...report.limits.map((limit) => text("li", limit)))),
    el("section", {}, text("h3", "Keep a copy"), text("p", "The report has no keys, signatures or passwords in it.", "soft"),
      el("div", { className: "buttons" }, button("Save as a page", () => save("/api/report.html", "safety-report.html", "text/html")),
        button("Save as data", () => save("/api/report", "safety-report.json", "application/json")))));
}
