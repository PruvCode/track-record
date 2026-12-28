"""The HTTP side of the gateway. All rules live in ``network.py``."""

from __future__ import annotations

import html
import json
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from trackrecord.ledger import BrokenLedger
from trackrecord.network import MAX_MESSAGE_BYTES, WRITE, Network, Refused
from trackrecord.witness import check, folder

WEB = Path(__file__).parent / "web"
PAGES = {"index.html": "text/html", "app.js": "text/javascript", "words.js": "text/javascript", "style.css": "text/css"}
PAGE_HEADERS = {
    "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self'; "
                               "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
}



def add_pages(app: FastAPI, *, hosted: bool = False) -> None:
    """The dashboard's own files. ``hosted`` tells the page that it is the shared website."""
    @app.get("/")
    @app.get("/{name}")
    def page(name: str = "index.html") -> Response:
        if name not in PAGES:
            raise HTTPException(404, "not found")
        content = (WEB / name).read_text()
        if hosted and name == "index.html":
            content = content.replace("<html ", "<html data-hosted ", 1)
        return Response(content, media_type=PAGES[name], headers=PAGE_HEADERS)


def create_app(network: Network, token: str, attack=None, model: str = "") -> FastAPI:
    """``token`` protects the operator's pages. Agents never receive it, or the solver could read the answers."""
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
            return {**snapshot(network), "model": model}

    @app.get("/api/records", dependencies=[Depends(operator)])
    def records(after: int = 0) -> list[dict]:
        with network.lock:
            return [{"seq": r.seq, "kind": r.kind, "from": network.name(r.body["agent"]), "at": r.body["at"],
                     "task": r.task, "text": r.text, "data": r.data, "because": r.because, "envelope": r.envelope, "hash": r.hash}
                    for r in network.ledger.verified_records() if r.seq > after]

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
            page = render_worksheet(network, task)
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

    return app


def snapshot(network: Network) -> dict:
    state = network.state
    agents = []
    for agent in state.agents.values():
        standing = state.trust.of(agent.id)
        agents.append({
            "id": agent.id, "name": agent.name, "owner": agent.owner, "about": agent.about, "skills": agent.skills,
            "permissions": agent.permissions, "score": standing.score, "established": standing.established,
            "receipts": standing.receipts, "stopped": state.stopped_by(agent.id), "removed": agent.id in state.removed,
            "ratings": [{**rating, "from": network.name(rating["from"])} for rating in agent.ratings],
        })
    tasks = [{"id": t.id, "goal": t.goal, "status": t.status, "owner": network.name(t.owner),
              "stopped": t.id in state.stops, "why": t.held_because if t.status == "held" else "",
              "planned": t.spec is not None,
              "contracts": [{"id": c.id, "skill": c.skill, "requester": c.requester, "worker": c.worker, "status": c.status}
                            for c in t.contracts],
              "disputed": bool(t.latest(WRITE, "delivered")) and t.status == "held"} for t in state.tasks.values()]
    return {"agents": agents, "tasks": tasks, "network_stopped": "network" in state.stops,
            "records": network.ledger.count, "head": network.ledger.head}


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
