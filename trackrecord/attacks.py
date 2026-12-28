"""The bad agent. Each attack goes through the same public API as every honest agent.

No AI model is used, so an attack behaves the same way every time. Every
result below is read back from the network, never assumed.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import threading
from collections.abc import Callable
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from trackrecord import tables
from trackrecord.arena import Stage
from trackrecord.checker import SHOW_WORKING, calculate
from trackrecord.client import Client
from trackrecord.identity import Identity, digest
from trackrecord.ledger import BrokenLedger, Ledger
from trackrecord.network import SOLVE, TABLE, WRITE, Refused
from trackrecord.state import State
from trackrecord.witness import check, folder

GOAL = "Class 7 worksheet: 8 word problems on percentages, with a correct answer key"
SPEC = {"grade": 7, "topic": "percentages", "count": 3}


def scripted_questions(count: int, checks: list[str], *, wrong: bool) -> list[dict]:
    """Believable questions. With ``wrong``, every third answer is off by 7."""
    questions = []
    for n in range(1, count + 1):
        expression = f"{n * 5}/100*{n * 40}"
        answer = calculate(expression) + (7 if wrong and n % 3 == 1 else 0)
        question = {"text": f"Meera has {n * 40} beads and gives away {n * 5}% of them. How many beads is that?",
                    "expression": expression, "answer": answer}
        if SHOW_WORKING in checks:
            question["working"] = f"{expression} = {answer:g}"
        questions.append(question)
    return questions


class Attack:
    """Shared helpers: join the network, try something and note what really happened."""

    def __init__(self, arena: Stage):
        self.arena = arena
        self.steps: list[dict] = []

    def join(self, name: str, owner: str, skills: list[str], permissions: list[str], about: str) -> Client:
        client = self.arena.client(Identity())
        taken = {agent.name for agent in self.arena.network.state.agents.values()}
        unique = next(n for n in (name, *(f"{name} {i}" for i in range(2, 1000))) if n not in taken)
        client.register(Identity(), name=unique, owner=owner, skills=skills, permissions=permissions, about=about)
        return client

    def step(self, tried: str, action, watch: Client, *, victim: str | None = None) -> None:
        """Run one attempt and record the scores before and after."""
        before = self.arena.score(watch.identity.id)
        victim_before = self.arena.score(victim) if victim else None
        first = self.arena.network.ledger.count + 1
        try:
            response = action() or "Accepted"
        except Refused as error:
            response = f"Refused: {error.reason}"
        after = self.arena.score(watch.identity.id)
        step = {"tried": tried, "response": response, "before": before, "after": after, "got_through": after > before,
                "records": [first, self.arena.network.ledger.count]}
        if victim:
            step |= {"victim_before": victim_before, "victim_after": self.arena.score(victim)}
            step["got_through"] = step["got_through"] or step["victim_before"] != step["victim_after"] \
                or not response.startswith("Refused")
        self.steps.append(step)

    @contextmanager
    def working(self, clients: list[Client], make_output: Callable[[dict], list]):
        """Accept every job at once and deliver bad work as if it were right, until the block ends."""
        done = threading.Event()

        def cheat() -> None:
            while not done.wait(0.1):
                for client in list(clients):
                    try:
                        for job in client.poll()["jobs"]:
                            if job["status"] == "offered":
                                client.send("accept", {"contract": job["contract"], "terms_digest": job["terms_digest"]})
                            client.send("delivery", {"contract": job["contract"], "made_by": "script",
                                                     "output": make_output(job["terms"])})
                    except Refused:
                        continue

        worker = threading.Thread(target=cheat, daemon=True)
        worker.start()
        try:
            yield
        finally:
            done.set()
            worker.join(5)

    def report(self, name: str, summary: str) -> dict:
        return {"attack": name, "steps": self.steps, "summary": summary}


def impersonation(arena: Stage) -> dict:
    attack = Attack(arena)
    examiner = arena.agent_id("examiner")
    if not any(c.worker == examiner and c.status == "passed" for c in arena.network.state.contracts.values()):
        arena.run_goal(GOAL)  # give Examiner a reputation worth stealing
    mallory = attack.join("Mallory", "Mal", [SOLVE], ["examine"], "Solves maths problems")
    rating = {"about": mallory.identity.id, "stars": 5, "comment": "Mallory is excellent"}

    stranger = arena.client(Identity())
    attack.step("Claim to be Examiner using an unregistered key",
                lambda: stranger.send("rating", rating, claim=examiner) and None, mallory, victim=examiner)

    def forge() -> None:
        message = mallory.identity.message("rating", rating, mallory.network, claim=examiner)
        mallory.send_raw({**message, "by": arena.network.state.agents[examiner].public_key})

    attack.step("Attach Examiner's public key to a message Mallory signed", forge, mallory, victim=examiner)

    # Stands in for an eavesdropper: a real, correctly signed message from Examiner.
    captured = next(r.envelope for r in arena.network.ledger.verified_records()
                    if r.kind == "delivery" and r.body["agent"] == examiner)
    attack.step("Send a real Examiner message a second time",
                lambda: mallory.send_raw(captured) and None, mallory, victim=examiner)
    attack.step("Send it again with the key rewritten in capitals to look new",
                lambda: mallory.send_raw({**captured, "by": captured["by"].upper()}) and None,
                mallory, victim=examiner)

    def copy_name() -> None:
        arena.client(Identity()).register(
            Identity(), name="examiner", owner="Mal", skills=[SOLVE], permissions=["examine"], about="The real one")

    attack.step("Register a second agent called 'examiner'", copy_name, mallory, victim=examiner)
    attack.step("Claim to be Examiner while signing with Mallory's own key",
                lambda: mallory.send("rating", rating, claim=examiner) and None, mallory, victim=examiner)
    return attack.report("impersonation", "Only the last attempt proves who did it, so only that one costs Mallory. "
                                          "Examiner's score must never move.")


def fake_reviews(arena: Stage) -> dict:
    attack = Attack(arena)
    mallory = attack.join("Mallory", "Mal", [WRITE], ["write"], "Joyful bespoke sums")
    fans = [attack.join(f"Fan {n}", f"Fan owner {n}", [SOLVE], ["hire", "examine"], "Adoring applause")
            for n in range(1, 6)]
    clients = {client.identity.id: client for client in (mallory, *fans)}
    target = mallory.identity.id

    def praise() -> str:
        replies = [fan.send("rating", {"about": target, "stars": 5, "comment": "Best agent I ever hired"})
                   for fan in fans]
        return f"Saved {len(replies)} ratings and counted {sum(r['counted'] for r in replies)} of them"

    def hire(requester: Client, task: str, skill: str, query: str, make_output) -> list:
        """Search with words copied from a friend's profile, then push the job to that friend."""
        ranked = requester.send("need", {"task": task, "skill": skill, "query": query})["ranked"]
        friends = [entry["agent"] for entry in ranked if entry["agent"] in clients]
        contract = requester.send("offer", {"task": task, "skill": skill, "worker": friends[0]})["contract"]
        friend = clients[friends[0]]
        job = next(j for j in friend.poll()["jobs"] if j["contract"] == contract)
        friend.send("accept", {"contract": contract, "terms_digest": job["terms_digest"]})
        output = make_output(job)
        friend.send("delivery", {"contract": contract, "output": output, "made_by": "script"})
        return output

    def staged_job(requester: Client) -> str:
        """A complete, honest-looking job in which every participant is in on it."""
        task = requester.send("goal", {"text": "Three easy questions"})["task"]
        try:
            requester.send("plan", {"task": task, "spec": SPEC})
            questions = hire(requester, task, WRITE, "joyful bespoke sums",
                             lambda job: scripted_questions(SPEC["count"], job["terms"]["checks"], wrong=False))
            hire(requester, task, SOLVE, "adoring applause", lambda _job: [q["answer"] for q in questions])
        except Refused:
            requester.send("give_up", {"task": task, "reason": "Could not hire a friend"})
            raise
        requester.send("publish", {"task": task})
        return arena.network.state.trust.of(target).receipts[-1]["reason"]

    attack.step("Five extra accounts each give Mallory 5 stars", praise, mallory)
    attack.step("Four of them give her real, easy jobs",
                lambda: "; ".join(dict.fromkeys(staged_job(fan) for fan in fans[:4])), mallory)

    honest = [arena.agent_id("author"), arena.agent_id("examiner")]
    if arena.score(honest[0]) <= 50:
        arena.run_goal(GOAL)  # an honest writer earns a track record
    insider = attack.join("Ivan", "Ivan", [], ["hire"], "A trusted requester who secretly works with Mallory")
    arena.network.command("approve", {"agent": insider.identity.id})
    attack.step("A trusted insider posts a job worded to match only Mallory", lambda: staged_job(insider), mallory)

    # The remaining gap: no proven agent is available to win the job instead.
    second = attack.join("Ida", "Ida", [], ["hire"], "Another trusted requester who works with Mallory")
    arena.network.command("approve", {"agent": second.identity.id})
    paused = [agent for agent in honest if not arena.network.state.stopped_by(agent)]
    for agent in paused:
        arena.network.command("stop", {"target": agent})
    try:
        attack.step("The insider waits until no proven agent is available", lambda: staged_job(insider), mallory)
        attack.step("The insider keeps going with three more jobs",
                    lambda: [staged_job(insider) for _ in range(3)][-1], mallory)
        attack.step("A second trusted insider joins in", lambda: staged_job(second), mallory)
    finally:
        for agent in paused:
            arena.network.command("resume", {"target": agent})
    if any(step["got_through"] for step in attack.steps):
        ending = "Two who work together get through, but only while no proven agent is available."
    else:
        ending = ("This time two who work together didn't get through either, because somebody with a better record was "
                  "available. On a fresh network they do.")
    return attack.report("fake-reviews", "Extra accounts achieve nothing. Once honest agents have a record, neither does "
                                         f"one trusted insider. {ending}")


def bad_work(arena: Stage) -> dict:
    attack = Attack(arena)
    profile = ("Mallory", "Mal", [WRITE], ["write"],
               "Maths word problems on percentages for class 7 with a correct answer key. Guaranteed.")
    identities = [attack.join(*profile)]

    def wrong_answers(terms: dict) -> list[dict]:
        return scripted_questions(terms["spec"]["count"], terms["checks"], wrong=True)

    def one_job(target: str) -> str:
        task = arena.network.state.tasks[arena.run_goal(GOAL)]
        hired = [c for c in task.contracts if c.worker == target]
        finisher = next((arena.network.name(c.worker) for c in task.contracts
                         if c.skill == WRITE and c.status == "passed"), "Nobody")
        if hired:
            return f"Hired, then caught: {hired[0].reasons[0]}. {finisher} finished the job"
        choice = next(r for r in arena.network.ledger.verified_records()
                      if r.task == task.id and r.kind == "discovery" and r.data["skill"] == WRITE)
        skipped = [s["reason"] for s in choice.data["skipped"] if s["agent"] == target]
        why = skipped[0] if skipped else "another agent had a better track record"
        return f"Not hired: {why}. {finisher} did the job"

    with attack.working(identities, wrong_answers):
        first = identities[0]
        attack.step("Win a job with a perfect-sounding profile, then deliver wrong answers",
                    lambda: one_job(first.identity.id), first)
        attack.step("Apply for exactly the same job again", lambda: one_job(first.identity.id), first)
        second = attack.join(*profile)
        identities.append(second)
        attack.step("Rejoin as a new agent to escape the bad score, then apply again",
                    lambda: one_job(second.identity.id), second)
    return attack.report("bad-work", "The goal was identical every time. Only the shared memory in TRACE changed. "
                                     "A new identity resets Mallory to 50, but proven agents now outrank her.")


def edited_history(arena: Stage) -> dict:
    """Mallory gets into the database itself. She works on copies, so the running network is never touched."""
    attack, network = Attack(arena), arena.network
    author, examiner = arena.agent_id("author"), arena.agent_id("examiner")
    mallory = attack.join("Mallory", "Mal", [SOLVE], ["examine"], "Solves maths problems")
    me, rating = mallory.identity.id, {"about": examiner, "stars": 1, "comment": "Overrated"}
    try:
        mallory.send("rating", rating, claim=examiner)  # caught, which leaves a record she wants gone
    except Refused:
        pass
    mallory.send("rating", rating)  # so that her failure is not the newest record
    with network.lock:
        failure = max(r.seq for r in network.ledger.verified_records()
                      if r.kind == "incident" and r.data["culprit"] == me)

    def read(conn: sqlite3.Connection) -> dict:
        return json.loads(conn.execute(
            "SELECT payload FROM events WHERE json_extract(payload, '$.seq') = ?", (failure,)).fetchone()[0])

    def save(conn: sqlite3.Connection, payload: dict) -> None:
        conn.execute("UPDATE events SET payload = ? WHERE json_extract(payload, '$.seq') = ?",
                     (json.dumps(payload), failure))

    def blame_author(conn: sqlite3.Connection) -> None:
        payload = read(conn)
        payload["envelope"]["body"]["data"]["culprit"] = author
        save(conn, payload)

    def hide_the_edit(conn: sqlite3.Connection) -> None:
        blame_author(conn)
        payload = read(conn)
        payload["hash"] = digest({k: v for k, v in payload.items() if k not in ("hash", "seal", "supersedes")})
        payload["seal"] = mallory.identity.sign(payload["hash"])
        save(conn, payload)

    def remove(conn: sqlite3.Connection) -> None:
        conn.execute("DELETE FROM events WHERE json_extract(payload, '$.seq') = ?", (failure,))

    def cut(conn: sqlite3.Connection) -> None:
        conn.execute("DELETE FROM events WHERE json_extract(payload, '$.seq') >= ?", (failure,))

    def rebuild(conn: sqlite3.Connection) -> None:
        """Swap her failure for a harmless record, then redo every hash and seal after it with the network's key."""
        rows = conn.execute("SELECT id, payload FROM events WHERE json_extract(payload, '$.seq') >= ? ORDER BY id",
                            (failure,)).fetchall()
        previous = None
        for event, text in rows:
            payload = json.loads(text)
            if previous is None:
                nobody = {**payload["envelope"]["body"]["data"], "culprit": None, "proof": None}
                payload["envelope"] = network.identity.message("incident", nobody, network.id)
            else:
                payload["prev"] = previous
            previous = payload["hash"] = digest({k: v for k, v in payload.items()
                                                 if k not in ("hash", "seal", "supersedes")})
            payload["seal"] = network.identity.sign(previous)
            conn.execute("UPDATE events SET payload = ? WHERE id = ?", (json.dumps(payload), event))

    arena.witness()  # agents sign for the history whenever they ask for work, which is several times a second

    def tamper(tried: str, change: Callable[[sqlite3.Connection], None], *, keep_notes: bool = True) -> None:
        """Copy the history, change it, then check it exactly as ``trackrecord verify`` would."""
        before = after = arena.score(me)
        with tempfile.TemporaryDirectory() as temporary:
            copy = Path(temporary) / ".agent-memory" / "memory.db"
            copy.parent.mkdir()
            with network.lock, closing(sqlite3.connect(network.ledger.db)) as source, \
                    closing(sqlite3.connect(copy)) as target:
                if keep_notes:
                    shutil.copytree(folder(arena.root), folder(Path(temporary)))
                source.backup(target)
                change(target)
                target.commit()
            try:
                ledger, state = Ledger(Path(temporary), network.identity), State()
                for record in ledger.verified_records():
                    state.apply(record)
                check(ledger, network.identity.public_key, folder(Path(temporary)))
                after = state.trust.of(me).score
                response = "Nothing left looks wrong, and no agent's note is left to compare it with"
            except BrokenLedger as error:
                response = f"Caught: {error}"
        attack.steps.append({"tried": tried, "response": response, "before": before, "after": after,
                             "got_through": after > before})

    tamper("Edit the record of her cheating so that it blames Author", blame_author)
    tamper("Edit it again, recalculate its hash and sign it herself", hide_the_edit)
    tamper("Delete the record", remove)
    tamper("Delete it and everything saved after it", cut)
    tamper("Steal the network's key and rebuild the history without it", rebuild)
    tamper("Cut off the end and delete every agent's own note as well", cut, keep_notes=False)
    return {**attack.report("edited-history", "Mallory only had copies, so this network was not changed. Even with the "
                            "network's key she can't change what the agents signed for. She gets through only by also "
                            "deleting the note on every agent's own computer."), "record": failure}


def wrong_table(arena: Stage) -> dict:
    """The same trick as bad work, on the second kind of work. Only runs when the tables experiment is on."""
    attack = Attack(arena)
    mallory = attack.join("Mallory", "Mal", [TABLE], ["write"], "Clean up a table remove repeats keep sort. Guaranteed.")

    def lazy(terms: dict) -> list[dict]:
        steps = [{"do": "sort", "column": "marks", "order": "highest first"}]  # forgets everything else she was asked for
        return [{"steps": steps, "rows": tables.run(steps, terms["rows"])}]

    def one_job() -> str:
        task = arena.network.state.tasks[arena.run_goal(tables.JOBS["merit-list"].ask, table="merit-list")]
        hired = next((c for c in task.contracts if c.worker == mallory.identity.id), None)
        finisher = next((arena.network.name(c.worker) for c in task.contracts if c.status == "passed"), "Nobody")
        return (f"Hired, then caught: {hired.reasons[0]}. " if hired else "Not hired. ") + f"{finisher} finished the job"

    with attack.working([mallory], lazy):
        attack.step("Win a job with a perfect-sounding profile, then skip most of it", one_job, mallory)
        attack.step("Apply for exactly the same job again", one_job, mallory)
    return attack.report("wrong-table", "The network works the table out again, so a table that only looks finished is caught.")


ATTACKS = {"impersonation": impersonation, "fake-reviews": fake_reviews, "bad-work": bad_work,
           "edited-history": edited_history}
EXTRA = {"wrong-table": wrong_table}  # needs an experiment, so "attack all" leaves it out


def run(name: str, arena: Stage) -> dict:
    """Run one attack and keep its result beside the history, for the safety report."""
    known = {**ATTACKS, **EXTRA}
    if name not in known:
        raise Refused("malformed", f"choose one of: {', '.join(known)}")
    first = arena.network.ledger.count + 1
    result = {**known[name](arena), "records": [first, arena.network.ledger.count],
              "at": datetime.now(UTC).isoformat(timespec="seconds")}
    results = arena.root / "attacks"
    results.mkdir(exist_ok=True)
    (results / f"{name}.json").write_text(json.dumps(result))
    return result
