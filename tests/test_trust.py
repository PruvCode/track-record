"""One test per row of the score table in PRD section 5.4."""

import pytest

from trackrecord.trust import TrustBook


@pytest.fixture
def book():
    book = TrustBook()
    for requester in ("planner", "second", "third"):
        book.approve(requester, 0)
    return book


def passes(book, *requesters, same_owner=False):
    for requester in requesters:
        book.passed("worker", requester, 1, same_owner=same_owner)
    return book.of("worker").score


@pytest.mark.parametrize("requesters, score", [
    ((), 50), (("planner",), 67), (("planner",) * 2, 71), (("planner",) * 50, 71),
    (("planner", "second"), 75), (("planner", "second", "third"), 80),
])
def test_passes(book, requesters, score):
    assert passes(book, *requesters) == score


def test_one_failure(book):
    book.failed("worker", "planner", 1)
    assert book.of("worker").score == 20
    assert passes(book, "planner", "second", "third") == 50


def test_cheating_costs_as_much_as_failing(book):
    book.cheated("worker", 1, "impersonation")
    assert book.of("worker").score == 20


def test_one_no_show_is_forgiven_but_two_are_not(book):
    book.no_show("worker", "planner", 1)
    assert book.of("worker").score == 40
    book.no_show("worker", "planner", 1)
    assert book.of("worker").score == 33


def test_unknown_requesters_can_neither_help_nor_harm(book):
    assert passes(book, *(f"extra-{n}" for n in range(100))) == 50
    book.failed("worker", "extra-1", 1)
    assert book.of("worker").score == 50


def test_same_owner_does_not_count(book):
    assert passes(book, "planner", same_owner=True) == 50


def test_one_requester_can_never_make_an_agent_established(book):
    passes(book, *["planner"] * 50)
    assert not book.of("worker").established
    passes(book, "second")
    assert book.of("worker").established


def test_work_while_every_proven_agent_is_away_needs_a_second_requester(book):
    for _ in range(5):
        book.passed("worker", "planner", 1, same_owner=False, unopposed=True)
    assert book.of("worker").score == 50 and not book.of("worker").proven
    book.passed("worker", "second", 1, same_owner=False, unopposed=True)
    assert book.of("worker").score == 67 and book.of("worker").proven


def test_untrusted_requesters_do_not_count_as_the_second_one(book):
    book.passed("worker", "extra", 1, same_owner=False, unopposed=True)
    book.passed("worker", "planner", 1, same_owner=False, unopposed=True)
    assert book.of("worker").score == 50
