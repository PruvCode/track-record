"""The shared memory. This is the only file that talks to TRACE.

TRACE stores, links and searches the records. It accepts direct edits and
deletions, so this layer signs each record and chains it to the one before.
TRACE also redacts text that looks like a secret, which would break a
signature, so senders call ``redact`` before signing.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from memory import episodic, store, task_library, transcript
from memory.redact import redact_value as redact

from trackrecord.identity import Identity, digest, signature_ok

__all__ = ["START", "BrokenLedger", "Ledger", "Record", "Replay", "redact"]

REPO = "trackrecord"
START = "0" * 64
# TRACE has a fixed set of event types. Ours map onto the closest one.
EVENT_TYPES = {
    "contract": "decision", "discovery": "decision", "lesson": "decision", "ruling": "decision",
    "stop": "decision", "resume": "decision", "remove": "decision", "approve": "decision", "retire": "decision",
    "delivery": "attempt", "incident": "investigation",
}


class Replay(ValueError):
    """This exact message is already in the ledger."""


class BrokenLedger(ValueError):
    """The stored history does not match its signatures."""


@dataclass(frozen=True)
class Record:
    seq: int
    event_id: int
    task: str | None
    envelope: dict
    text: str
    because: list[int]
    hash: str

    @property
    def body(self) -> dict:
        return self.envelope["body"]

    @property
    def kind(self) -> str:
        return self.body["kind"]

    @property
    def data(self) -> dict:
        return self.body["data"]


class Ledger:
    def __init__(self, root: Path, gateway: Identity):
        self.root = root
        self.db = root / ".agent-memory" / "memory.db"
        self._gateway = gateway
        self._lock = threading.Lock()
        with closing(store.connect(self.db)) as conn:
            store.init_schema(conn)
        self._messages: dict[int, int] = {}
        # Notices when anything else writes to the file, so records that were verified once can be shown again quickly
        self._watch = sqlite3.connect(self.db, check_same_thread=False)
        self._seen_as = self._file_state()
        self._known = list(self.verified_records())
        self._hashes = [START, *(record.hash for record in self._known)]

    @property
    def count(self) -> int:
        return len(self._hashes) - 1

    @property
    def head(self) -> str:
        return self._hashes[-1]

    def hash_at(self, seq: object) -> str | None:
        """The hash the history had when it was ``seq`` records long."""
        return self._hashes[seq] if type(seq) is int and 0 <= seq <= self.count else None

    def new_task(self, title: str) -> str:
        with self._lock, closing(store.connect(self.db)) as conn:
            return task_library.create_task(conn, title)["id"]

    def append(self, envelope: dict, text: str, *, task: str | None = None, topic: str | None = None,
               because: list[int] | None = None, supersedes: int | None = None) -> Record:
        """Save one signed message.

        ``text`` is the readable version, ``because`` lists the record numbers
        that led to this one, and ``topic`` is an exact key for later recall.
        """
        with self._lock, closing(store.connect(self.db)) as conn:
            link = {"seq": self.count + 1, "prev": self.head, "task": task, "envelope": envelope,
                    "text": redact(text), "because": list(dict.fromkeys(because or []))}
            link_hash = digest(link)
            payload = {**link, "hash": link_hash, "seal": self._gateway.sign(link_hash)}
            if supersedes is not None:
                payload["supersedes"] = supersedes
            if redact(payload) != payload:
                raise ValueError("message contains text that TRACE would redact")
            kind, source_id = envelope["body"]["kind"], digest(envelope["body"])
            untouched = self._file_state() == self._seen_as
            before = conn.execute("SELECT count(*) FROM events").fetchone()[0]
            if before != self.count:
                raise BrokenLedger("the history was changed by something else while the network was running")
            message_id = transcript.record_message(
                conn, autocommit=False, session_id=task or "network", role="assistant",
                content=payload["text"], metadata={"agent": envelope["body"]["agent"], "kind": kind},
                source_id=source_id,
            )
            evidence = [message_id, *(self._messages[seq] for seq in because or [] if seq in self._messages)]
            event_id = episodic.record_event(
                conn, type=EVENT_TYPES.get(kind, "observation"), repo=REPO, symbol=topic, payload=payload,
                task_id=task, source_id=source_id,
                evidence=[{"type": "transcript", "message_id": m} for m in dict.fromkeys(evidence)],
            )
            if conn.execute("SELECT count(*) FROM events").fetchone()[0] == before:
                conn.rollback()
                raise Replay("this message was already received")
            conn.commit()
            self._hashes.append(link_hash)
            self._messages[link["seq"]] = message_id
            record = Record(link["seq"], event_id, task, envelope, link["text"], link["because"], link_hash)
            if untouched:
                self._known.append(record)
                self._seen_as = self._file_state()
            return record

    def contains(self, envelope: dict) -> bool:
        with closing(store.connect(self.db)) as conn:
            return conn.execute("SELECT 1 FROM events WHERE source_id = ?", (digest(envelope["body"]),)).fetchone() is not None

    def recall(self, topic: str, limit: int = 10) -> list[Record]:
        """Newest records saved under an exact topic."""
        with closing(store.connect(self.db)) as conn:
            events = episodic.search_events(conn, symbol=topic, newest_first=True, limit=limit)
        return [self._checked(event) for event in events]

    def search(self, query: str, limit: int = 20) -> list[dict]:
        """Full-text search for people reading the history."""
        with closing(store.connect(self.db)) as conn:
            try:
                events = episodic.search_events(conn, query=query, natural=True, limit=limit)
            except store.SearchQueryError:
                return []
        return [{"seq": e.payload.get("seq"), "text": e.payload.get("text", "")} for e in events]

    def verified_records(self) -> Iterator[Record]:
        """Read the whole history in order. Raise at the first record that was changed or removed."""
        seq, prev = 0, START
        for event in self._events():
            record = self._checked(event)
            if record.seq != seq + 1:
                raise BrokenLedger(f"record {seq + 1} is missing")
            if event.payload["prev"] != prev:
                raise BrokenLedger(f"record {record.seq} does not follow record {seq}")
            seq, prev = record.seq, record.hash
            if event.evidence:
                self._messages[record.seq] = event.evidence[0]["message_id"]
            yield record

    def _file_state(self) -> tuple[int, int]:
        """Changes whenever another connection saves something, or the file is replaced."""
        return self._watch.execute("PRAGMA data_version").fetchone()[0], self.db.stat().st_ino

    def since(self, seq: int = 0) -> list[Record]:
        """Records after ``seq``, for showing. If anything else wrote to the file, everything is verified again first.

        This saves work and holds nothing of its own: throw it away and ``verified_records`` gives the same list. Starting
        up, checking for changes, reports and credentials never use it.
        """
        with self._lock:
            now = self._file_state()
            if now != self._seen_as or len(self._known) != self.count:
                self._known, self._seen_as = list(self.verified_records()), now
            return self._known[max(0, seq):]

    def _checked(self, event: episodic.Event) -> Record:
        payload = event.payload
        try:
            link = {key: payload[key] for key in ("seq", "prev", "task", "envelope", "text", "because")}
            envelope = link["envelope"]
            name = f"record {link['seq']}"
            if payload["hash"] != digest(link):
                raise BrokenLedger(f"{name} was changed after it was saved")
            if not signature_ok(self._gateway.public_key, payload["seal"], payload["hash"]):
                raise BrokenLedger(f"{name} was not sealed by this network")
            if not signature_ok(envelope["by"], envelope["sig"], envelope["body"]):
                raise BrokenLedger(f"{name} has an invalid sender signature")
        except (KeyError, TypeError) as error:
            raise BrokenLedger(f"TRACE event {event.id} was not written by this network") from error
        return Record(link["seq"], event.id, link["task"], envelope, link["text"], link["because"],
                      payload["hash"])

    def _events(self) -> Iterator[episodic.Event]:
        """TRACE returns at most 50 results per search, so read by ID in pages."""
        page = store.MAX_LIMIT
        with closing(store.connect(self.db)) as conn:
            newest = episodic.search_events(conn, newest_first=True, limit=1)
            last = newest[0].id if newest else 0
            for first in range(1, last + 1, page):
                yield from episodic.search_events(conn, ids=list(range(first, first + page)), limit=page)

