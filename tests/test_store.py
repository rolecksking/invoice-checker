import sqlite3

import pytest

from invoice_checker.samples import load_samples
from invoice_checker.store import APPROVED_BY_PERSON, REJECTED, ReviewError, Store
from invoice_checker.validation import APPROVED, NEEDS_REVIEW

from .builders import contract, invoice


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.db")
    s.open_workspace("a")
    s.open_workspace("b")
    return s


def flagged(store, ws="a"):
    return store.check_and_save(ws, invoice(total=1.0), contract(), "test")[0]


@pytest.mark.parametrize("key", load_samples())
def test_each_sample_fails_exactly_the_planned_checks(store, key):
    sample = load_samples()[key]
    inv, con, source = sample.saved()
    for _ in range(2):  # a second click gives the same answer
        _, result = store.check_and_save("a", inv, con, source, key)
        assert {c.id for c in result.checks if not c.passed} == sample.failing_checks


def test_same_invoice_twice_is_a_duplicate_even_if_written_differently(store):
    assert store.check_and_save("a", invoice(), contract(), "test")[1].status == APPROVED
    again = invoice(invoice_number="inv 1001", vendor="NORTHWIND LIMITED")
    assert store.check_and_save("a", again, contract(), "test")[1].status == NEEDS_REVIEW


def test_same_number_from_another_vendor_is_not_a_duplicate(store):
    store.check_and_save("a", invoice(), contract(), "test")
    other = store.check_and_save("a", invoice(vendor="Acme Ltd"), contract(vendor="Acme Ltd"), "test")
    assert other[1].status == APPROVED


def test_workspaces_are_separate(store):
    store.check_and_save("a", invoice(), contract(), "test")
    assert store.check_and_save("b", invoice(), contract(), "test")[1].status == APPROVED
    item = flagged(store, "a")
    assert store.invoices("b", NEEDS_REVIEW) == []
    with pytest.raises(ReviewError):
        store.decide("b", item, True, "Eve", "not mine")


@pytest.mark.parametrize("approve,status", [(True, APPROVED_BY_PERSON), (False, REJECTED)])
def test_decision_leaves_the_queue_and_is_logged(store, approve, status):
    item = flagged(store)
    store.decide("a", item, approve, "Sam", "Checked by phone")
    assert store.invoices("a", NEEDS_REVIEW) == []
    entry = store.audit("a")[0]
    assert (entry["actor"], entry["action"], entry["note"]) == ("Sam", status, "Checked by phone")


def test_second_decision_is_refused_and_not_logged(store):
    item = flagged(store)
    store.decide("a", item, True, "Sam", "ok")
    before = len(store.audit("a"))
    with pytest.raises(ReviewError, match="no longer waiting"):
        store.decide("a", item, False, "Kim", "changed my mind")
    assert len(store.audit("a")) == before


@pytest.mark.parametrize("name,note", [(" ", "ok"), ("Sam", " ")])
def test_name_and_note_are_required(store, name, note):
    with pytest.raises(ReviewError, match="name and a note"):
        store.decide("a", flagged(store), True, name, note)


@pytest.mark.parametrize("sql", ["UPDATE audit_log SET note='x'", "DELETE FROM audit_log"])
def test_audit_log_is_append_only(store, sql):
    flagged(store)
    db = sqlite3.connect(store.path)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute(sql)
    db.close()


def test_live_run_limits(store):
    assert [store.reserve_live_run("a", 2, 3) for _ in range(2)] == [None, None]
    assert "your 2 live checks" in store.reserve_live_run("a", 2, 3)
    assert store.reserve_live_run("b", 2, 3) is None
    assert "demo's live checks" in store.reserve_live_run("b", 2, 3)
