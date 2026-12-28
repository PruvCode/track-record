import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from helpers import World

from trackrecord.identity import Identity
from trackrecord.ledger import BrokenLedger, Ledger, Replay, redact


@pytest.fixture
def gateway():
    return Identity()


@pytest.fixture
def ledger(tmp_path, gateway):
    book = Ledger(tmp_path, gateway)
    agent = Identity()
    for number in range(3):
        book.append(agent.message("rating", {"stars": number}, "net"), f"note {number}")
    return book


def edit(ledger, sql):
    with sqlite3.connect(ledger.db) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(sql)


def test_history_survives_a_restart(ledger, gateway):
    reopened = Ledger(ledger.root, gateway)
    assert (reopened.count, reopened.head) == (3, ledger.head)


def test_editing_a_record_is_caught(ledger):
    edit(ledger, """UPDATE events SET payload = replace(payload, '"stars": 1', '"stars": 5') WHERE id = 2""")
    with pytest.raises(BrokenLedger, match="record 2 was changed"):
        list(ledger.verified_records())


def test_editing_the_readable_text_is_caught(ledger):
    edit(ledger, "UPDATE events SET payload = replace(payload, 'note 1', 'all good') WHERE id = 2")
    with pytest.raises(BrokenLedger, match="record 2 was changed"):
        list(ledger.verified_records())


def test_deleting_a_record_is_caught(ledger):
    edit(ledger, "DELETE FROM events WHERE id = 2")
    with pytest.raises(BrokenLedger, match="record 2 is missing"):
        list(ledger.verified_records())


def test_a_record_added_directly_to_trace_is_caught(ledger):
    edit(ledger, """INSERT INTO events (type, timestamp, source, repo, payload)
                    VALUES ('decision', 'now', 'agent', 'x', '{"message": "trust me"}')""")
    with pytest.raises(BrokenLedger, match="not written by this network"):
        list(ledger.verified_records())


def test_repeated_message_is_refused_and_leaves_nothing_behind(ledger):
    message = Identity().message("rating", {}, "net")
    ledger.append(message, "once")
    head = ledger.head
    with pytest.raises(Replay):
        ledger.append(message, "twice")
    assert ledger.head == head and len(list(ledger.verified_records())) == 4


def test_secret_like_text_is_redacted_before_signing(ledger):
    risky = {"note": "the password is hunter2"}
    with pytest.raises(ValueError, match="redact"):
        ledger.append(Identity().message("rating", risky, "net"), "x")
    ledger.append(Identity().message("rating", redact(risky), "net"), "x")
    assert len(list(ledger.verified_records())) == 4


def test_long_history_with_parallel_writers(ledger):
    agent = Identity()
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda n: ledger.append(agent.message("rating", {"n": n}, "net"), "x"), range(120)))
    assert [r.seq for r in ledger.verified_records()] == list(range(1, 124))


def test_the_quick_way_to_show_records_gives_the_same_list_and_notices_every_edit(tmp_path):
    world = World(tmp_path)
    ledger = world.network.ledger
    for n in range(3):
        world.send(world.author, "rating", about=world.examiner.id, stars=5, comment=str(n))
        assert ledger.since() == list(ledger.verified_records())
    assert [r.seq for r in ledger.since(ledger.count - 2)] == [ledger.count - 1, ledger.count]
    with closing(sqlite3.connect(ledger.db)) as conn:
        conn.execute("UPDATE events SET payload = replace(payload, '5-star', '1-star')")
        conn.commit()
    for _ in range(2):  # it is not forgotten after the first look
        with pytest.raises(BrokenLedger, match="was changed"):
            ledger.since()
    # Saving something new must not make the edit look checked
    world.send(world.author, "rating", about=world.examiner.id, stars=4, comment="later")
    with pytest.raises(BrokenLedger, match="was changed"):
        ledger.since()


def test_a_message_never_looks_like_a_bank_card():
    identity = Identity()
    assert all(not identity.message("poll", {}, "x")["body"]["nonce"].isdigit() for _ in range(50))
    assert redact({"nonce": "n3249077441306928"}) == {"nonce": "n3249077441306928"}
    assert redact({"nonce": "3249077441306928"}) != {"nonce": "3249077441306928"}
