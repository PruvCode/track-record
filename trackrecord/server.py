"""The HTTP side of the gateway. All rules live in ``network.py``."""

from __future__ import annotations

import csv
import html
import io
import json
import secrets
from pathlib import Path
from urllib.parse import quote

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from trackrecord import credentials, discovery, evidence, explain, health, lessons, report, reviews, tables
from trackrecord.ledger import BrokenLedger
from trackrecord.network import MAX_MESSAGE_BYTES, TABLE, WRITE, Network, Refused
from trackrecord.state import State
from trackrecord.trust import HIRING_SCORE
from trackrecord.witness import check, folder

WEB = Path(__file__).parent / "web"
BENCHMARK = Path(__file__).parent / "benchmark.json"
PAGES = {"index.html": "text/html", "style.css": "text/css",
         **dict.fromkeys(("app.js", "words.js", "explain.js", "stage.js", "story.js", "safety.js", "research.js", "present.js"), "text/javascript")}
PAGE_HEADERS = {
    "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self'; "
                               "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
}


def add_pages(app: FastAPI, *, hosted: bool = False) -> None:
    """The dashboard's own files. ``hosted`` marks the shared website."""
    @app.get("/")
    @app.get("/{name}")
    def page(name: str = "index.html") -> Response:
        if name not in PAGES:
            raise HTTPException(404, "not found")
        content = (WEB / name).read_text()
        if name == "index.html" and hosted:
            content = content.replace("<html ", "<html data-hosted ", 1)
        return Response(content, media_type=PAGES[name], headers=PAGE_HEADERS)


def create_app(network: Network, token: str, attack=None, model: str = "", *, fresh=None, busy=lambda: "") -> FastAPI:
    """``token`` protects the operator's pages. Agents never receive it, or the solver could read the answers.

    ``fresh`` replaces the network with an empty one, and ``busy`` says what is still running.
    """
    app = FastAPI(title="Track Record", docs_url=None, redoc_url=None, openapi_url=None)

    def operator(x_operator_token: str = Header("")) -> None:
        if not secrets.compare_digest(x_operator_token.encode(), token.encode()):
            raise HTTPException(401, "open the dashboard with the link printed at startup")

    async def body(request: Request) -> object:
        raw = bytearray()
        async for chunk in request.stream():
            raw += chunk
            if len(raw) > 2 * MAX_MESSAGE_BYTES:
                raise Refused("malformed", "message is too large")
        try:
            return json.loads(raw)
        except (ValueError, RecursionError) as error:
            raise Refused("malformed", "message is not valid JSON") from error

    @app.exception_handler(Refused)
    def refused(_request: Request, error: Refused) -> JSONResponse:
        return JSONResponse({"code": error.code, "reason": error.reason}, 403)

    @app.exception_handler(BrokenLedger)
    def broken(_request: Request, error: BrokenLedger) -> JSONResponse:
        return JSONResponse({"code": "broken-ledger", "reason": str(error)}, 500)

    add_pages(app)

    @app.get("/api/network")
    def identity() -> dict:
        return {"network": network.id}

    @app.post("/api/messages")
    def message(envelope: object = Depends(body)) -> dict:
        return network.submit(envelope)

    @app.post("/api/poll")
    def poll(envelope: object = Depends(body)) -> dict:
        return network.poll(envelope)

    @app.post("/api/operator", dependencies=[Depends(operator)])
    def command(request: object = Depends(body)) -> dict:
        if not isinstance(request, dict) or not isinstance(request.get("data"), dict):
            raise Refused("malformed", "expected kind and data")
        return network.command(str(request.get("kind")), request["data"])

    @app.get("/api/state", dependencies=[Depends(operator)])
    def state() -> dict:
        with network.lock:
            return {**snapshot(network), "model": model, "busy": busy()}

    @app.get("/api/records", dependencies=[Depends(operator)])
    def records(after: int = 0) -> list[dict]:
        with network.lock:
            return [{"seq": r.seq, "kind": r.kind, "from": network.name(r.body["agent"]), "at": r.body["at"],
                     "task": r.task, "text": r.text, "data": r.data, "because": r.because, "envelope": r.envelope,
                     "hash": r.hash, "message": explain.message(r, network.state.agents),
                     **({"hiring": explain.hiring(r)} if r.kind == "discovery" else {})}
                    for r in network.ledger.since(after)]

    @app.get("/api/learned", dependencies=[Depends(operator)])
    def learned(at: int | None = None) -> list[dict]:
        """``at`` is the moment being looked back at, so a later lesson never shows up early."""
        with network.lock:
            return explain.learned(network.ledger.since(), at)

    @app.get("/api/passport/{agent}", dependencies=[Depends(operator)])
    def passport(agent: str, at: int | None = None) -> dict:
        """One agent's evidence, for now or for an earlier moment. Scores are in ``/api/state`` and are not changed by this."""
        with network.lock:
            state = network.state if at is None else replay(network, at)
            if agent not in state.agents:
                raise HTTPException(404, "no such agent at that moment")
            return {"name": state.agents[agent].name, "overall": evidence.assess(state, agent), "skills": evidence.skills(state, agent),
                    "counting": "owner-v2" if "owner-evidence" in state.experiments else "requester-v1",
                    "other_counting": {name: book.of(agent).score for name, book in state.books.items()}}

    @app.get("/api/credential/{agent}", dependencies=[Depends(operator)])
    def credential(agent: str) -> dict:
        with network.lock:
            if agent not in network.state.agents:
                raise HTTPException(404, "no such agent")
            return credentials.export(network.ledger, network.identity, agent)

    @app.get("/api/compare/{seq}", dependencies=[Depends(operator)])
    def compare(seq: int) -> dict:
        with network.lock:
            try:
                return discovery.compare(network.ledger.since(), seq)
            except ValueError as error:
                raise HTTPException(404, str(error)) from error

    @app.get("/api/network-view", dependencies=[Depends(operator)])
    def network_view() -> dict:
        """Health, reviewers and lessons in one reply."""
        with network.lock:
            records = network.ledger.since()
            return {"health": health.look(network.state, records), "reviews": reviews.assess(network.state),
                    "lessons": lessons.lifecycle(records)}

    @app.get("/api/benchmark", dependencies=[Depends(operator)])
    def benchmark() -> dict | None:
        """Results of the last offline evaluation. They come from simulated agents and never from this network."""
        return json.loads(BENCHMARK.read_text()) if BENCHMARK.exists() else None

    @app.get("/api/report", dependencies=[Depends(operator)])
    def safety_report() -> dict:
        with network.lock:
            return report.build(network, network.ledger.root)

    @app.get("/api/report.html", dependencies=[Depends(operator)])
    def safety_page() -> HTMLResponse:
        with network.lock:
            return HTMLResponse(report.render(report.build(network, network.ledger.root)))

    @app.get("/api/search", dependencies=[Depends(operator)])
    def search(q: str) -> list[dict]:
        return network.ledger.search(q[:200])

    @app.get("/api/verify", dependencies=[Depends(operator)])
    def verify() -> dict:
        with network.lock:
            count = sum(1 for _ in network.ledger.verified_records())
            witnesses = check(network.ledger, network.identity.public_key, folder(network.ledger.root))
            return {"records": count, "head": network.ledger.head, "witnesses": [network.name(w) for w in witnesses]}

    @app.get("/api/worksheet/{task}", dependencies=[Depends(operator)])
    def worksheet(task: str) -> HTMLResponse:
        with network.lock:
            page = render_result(network, task)
        if page is None:
            raise HTTPException(404, "no finished worksheet for that task")
        return HTMLResponse(page)

    @app.post("/api/attacks/{name}", dependencies=[Depends(operator)])
    def run_attack(name: str) -> dict:
        if attack is None:
            raise HTTPException(404, "attacks are not enabled on this server")
        try:
            return attack(name)
        except (TimeoutError, RuntimeError) as error:
            raise HTTPException(503, f"the attack could not finish: {error}") from error

    @app.get("/api/attacks/{name}", dependencies=[Depends(operator)])
    def attack_result(name: str) -> dict | None:
        """The last result of an attack on this network, for a page that was closed or refreshed while it ran."""
        path = network.ledger.root / "attacks" / f"{name}.json"
        if name not in report.SCENARIOS:
            raise HTTPException(404, "there is no attack with that name")
        return json.loads(path.read_text()) if path.exists() else None

    @app.post("/api/fresh", dependencies=[Depends(operator)])
    def start_fresh() -> dict:
        if fresh is None:
            raise HTTPException(404, "this server can't start a fresh network")
        try:
            return fresh()
        except (OSError, RuntimeError) as error:
            raise HTTPException(503, f"a fresh network could not start: {error}") from error

    return app


def replay(network: Network, until: int) -> State:
    """The network as it was at an earlier record."""
    state = State()
    for record in network.ledger.since()[:max(0, until)]:
        state.apply(record)
    return state


def snapshot(network: Network) -> dict:
    state = network.state
    agents = []
    for agent in state.agents.values():
        standing = state.trust.of(agent.id)
        agents.append({
            "id": agent.id, "name": agent.name, "owner": agent.owner, "about": agent.about, "skills": agent.skills,
            "permissions": agent.permissions, "score": standing.score, "established": standing.established,
            "receipts": explain.receipts(standing, network.name), "stopped": state.stopped_by(agent.id), "removed": agent.id in state.removed,
            "ratings": [{**rating, "from": network.name(rating["from"])} for rating in agent.ratings],
        })
    tasks = [{"id": t.id, "goal": t.goal, "status": t.status, "owner": network.name(t.owner),
              "stopped": t.id in state.stops, "why": t.held_because if t.status == "held" else "",
              "planned": t.spec is not None, "table": t.table,
              "contracts": [{"id": c.id, "skill": c.skill, "requester": c.requester, "worker": c.worker, "status": c.status,
                             "trial": c.trial}
                            for c in t.contracts],
              "disputed": bool(t.latest(WRITE, "delivered")) and t.status == "held"} for t in state.tasks.values()]
    return {"agents": agents, "tasks": tasks, "network_stopped": "network" in state.stops,
            "records": network.ledger.count, "head": network.ledger.head, "network": network.id, "start": explain.start(),
            "lowest": HIRING_SCORE,
            "experiments": sorted(state.experiments)}


def render_result(network: Network, task_id: str) -> str | None:
    task = network.state.tasks.get(task_id)
    return render_table(network, task_id) if task and task.product == TABLE else render_worksheet(network, task_id)


def render_table(network: Network, task_id: str) -> str | None:
    """The finished table, with the same rows as a CSV file to save."""
    task = network.state.tasks[task_id]
    done = task.latest(TABLE, "passed") if task.status == "done" else None
    if not done:
        return None
    job, rows = tables.JOBS[task.table], done.output[0]["rows"]
    file = io.StringIO()
    writer = csv.DictWriter(file, list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    head = "".join(f"<th>{html.escape(column)}</th>" for column in rows[0])
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(value))}</td>" for value in row.values()) + "</tr>" for row in rows)
    return f"""<!doctype html><html lang=en><meta charset=utf-8><title>{html.escape(job.title)}</title><style>
body{{font:15px/20px "Helvetica Neue",Helvetica,Arial,sans-serif;max-width:46rem;margin:2.5rem auto;padding:0 1.5rem;color:#000;background:#fff}}
table{{border-collapse:collapse;margin:24px 0}}th,td{{text-align:left;padding:8px 32px 8px 0;border-bottom:1px solid #b0b0b0}}</style>
<h1>{html.escape(job.title)}</h1><p>{html.escape(job.ask)}.</p><table><tr>{head}</tr>{body}</table>
<p><a download="{html.escape(task.table)}.csv" href="data:text/csv;charset=utf-8,{quote(file.getvalue())}">Save as a CSV file</a></p>
<p><small>Made by {html.escape(network.name(done.worker))}. The network worked the table out again and got the same one.</small></p></html>"""


def render_worksheet(network: Network, task_id: str) -> str | None:
    task = network.state.tasks.get(task_id)
    written = task.latest(WRITE, "passed") if task and task.status == "done" else None
    if not written:
        return None
    title = html.escape(f"Class {task.spec['grade']}: {task.spec['topic']}")
    questions = "".join(f"<li>{html.escape(q['text'])}<div class=space></div></li>" for q in written.output)
    answers = "".join(f"<li><b>{q['answer']:g}</b> <small>{html.escape(q['expression'])}</small></li>"
                      for q in written.output)
    credits = ", ".join(dict.fromkeys(network.name(c.worker) for c in task.contracts if c.status == "passed"))
    return f"""<!doctype html><html lang=en><meta charset=utf-8><title>{title}</title><style>
body{{font:15px/20px "Helvetica Neue",Helvetica,Arial,sans-serif;max-width:46rem;margin:2.5rem auto;padding:0 1.5rem;
color:#000;background:#fff}}h1{{font-size:22px;line-height:28px;margin:0 0 32px;padding-top:8px;border-top:4px solid}}
.name{{display:flex;gap:32px;margin:0 0 48px}}.name span{{flex:2;border-bottom:1px solid}}.name span+span{{flex:1}}
ol{{padding:0 0 0 32px}}li{{margin-bottom:24px;break-inside:avoid}}li::marker{{font-weight:700}}
.space{{height:56px;border-bottom:1px solid #b0b0b0}}section{{break-before:page;margin-top:64px}}
section li{{margin-bottom:8px}}small{{font-size:13px;color:#595959}}</style>
<h1>{title}</h1><p class=name><span>Name</span><span>Date</span></p><ol>{questions}</ol>
<section><h1>Answer key</h1><ol>{answers}</ol>
<p><small>Made by {html.escape(credits)}. Every answer was recalculated by the network. Task {task.id[:8]}.</small></p>
</section></html>"""
