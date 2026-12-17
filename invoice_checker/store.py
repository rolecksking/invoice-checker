"""SQLite storage: checked invoices, the review queue, the audit log and usage caps.

Everything belongs to a workspace (one per visitor), so people using the public demo don't see
each other's invoices or trip each other's duplicate check.
"""

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .samples import EARLIER_INVOICE
from .schema import Contract, Invoice
from .validation import NEEDS_REVIEW, Result, number_key, validate, vendor_key

REJECTED = "Rejected"
APPROVED_BY_PERSON = "Approved by reviewer"

SCHEMA = """
CREATE TABLE IF NOT EXISTS workspaces (id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS invoices (
  id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, created_at TEXT NOT NULL,
  sample TEXT NOT NULL DEFAULT '', source TEXT NOT NULL,
  vendor TEXT, number TEXT, vendor_key TEXT NOT NULL, number_key TEXT NOT NULL,
  invoice TEXT, contract TEXT, result TEXT, status TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS invoice_lookup ON invoices (workspace, vendor_key, number_key);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, invoice_id INTEGER NOT NULL REFERENCES invoices(id),
  at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, note TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
  BEGIN SELECT RAISE(ABORT, 'The audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
  BEGIN SELECT RAISE(ABORT, 'The audit log is append-only'); END;
CREATE TABLE IF NOT EXISTS live_runs (day TEXT NOT NULL, workspace TEXT NOT NULL);
"""


class ReviewError(ValueError):
    """Safe to show to the user."""


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        db = sqlite3.connect(self.path, timeout=10)
        db.executescript(SCHEMA)
        db.close()

    @contextmanager
    def _tx(self):
        """One write transaction: all of it is saved, or none of it."""
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    @staticmethod
    def _log(db, workspace, invoice_id, actor, action, note=""):
        db.execute(
            "INSERT INTO audit_log (workspace, invoice_id, at, actor, action, note) VALUES (?,?,?,?,?,?)",
            (workspace, invoice_id, _now(), actor, action, note),
        )

    def open_workspace(self, workspace: str) -> None:
        """Adds the one earlier invoice that the duplicate sample clashes with."""
        with self._tx() as db:
            if db.execute("INSERT OR IGNORE INTO workspaces VALUES (?)", (workspace,)).rowcount:
                e = EARLIER_INVOICE
                row = db.execute(
                    "INSERT INTO invoices (workspace, created_at, source, vendor, number, vendor_key, number_key, status)"
                    " VALUES (?,?,?,?,?,?,?,?)",
                    (workspace, e["recorded"] + " 09:00:00", "demo history", e["vendor"], e["number"],
                     vendor_key(e["vendor"]), number_key(e["number"]), "Approved"),
                )
                self._log(db, workspace, row.lastrowid, "system", "Added as demo history")

    def check_and_save(self, workspace: str, inv: Invoice, con: Contract, source: str, sample: str = "") -> tuple[int, Result]:
        """Looks for duplicates, validates and saves in one transaction, so two uploads can't both pass."""
        keys = (vendor_key(inv.vendor.value), number_key(inv.invoice_number.value))
        with self._tx() as db:
            # Re-running a sample isn't a duplicate of itself.
            seen = db.execute(
                "SELECT created_at FROM invoices WHERE workspace=? AND vendor_key=? AND number_key=?"
                " AND (sample='' OR sample<>?) ORDER BY created_at LIMIT 1",
                (workspace, *keys, sample),
            ).fetchone()
            result = validate(inv, con, seen["created_at"][:10] if seen else None)
            row = db.execute(
                "INSERT INTO invoices (workspace, created_at, sample, source, vendor, number, vendor_key, number_key,"
                " invoice, contract, result, status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (workspace, _now(), sample, source, inv.vendor.value, inv.invoice_number.value, *keys,
                 inv.model_dump_json(), con.model_dump_json(), json.dumps(result.to_dict()), result.status),
            )
            self._log(db, workspace, row.lastrowid, "system", f"Checked: {result.status}", " ".join(result.reasons))
            return row.lastrowid, result

    def invoices(self, workspace: str, status: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM invoices WHERE workspace=?", [workspace]
        if status:
            sql, args = sql + " AND status=?", args + [status]
        with self._tx() as db:
            return [dict(r) for r in db.execute(sql + " ORDER BY id DESC", args)]

    def decide(self, workspace: str, invoice_id: int, approve: bool, reviewer: str, note: str) -> None:
        reviewer, note = reviewer.strip(), note.strip()
        if not reviewer or not note:
            raise ReviewError("Please enter your name and a note.")
        status = APPROVED_BY_PERSON if approve else REJECTED
        with self._tx() as db:
            changed = db.execute(
                "UPDATE invoices SET status=? WHERE id=? AND workspace=? AND status=?",
                (status, invoice_id, workspace, NEEDS_REVIEW),
            ).rowcount
            if not changed:
                raise ReviewError("This invoice is no longer waiting for review.")
            self._log(db, workspace, invoice_id, reviewer, status, note)

    def audit(self, workspace: str) -> list[dict]:
        with self._tx() as db:
            return [dict(r) for r in db.execute(
                "SELECT a.at, a.actor, a.action, a.note, i.vendor, i.number, a.invoice_id FROM audit_log a"
                " JOIN invoices i ON i.id = a.invoice_id WHERE a.workspace=? ORDER BY a.id DESC", (workspace,))]

    def reserve_live_run(self, workspace: str, per_visitor: int, per_day: int) -> str | None:
        """Counts one live run, or returns why it isn't allowed."""
        day = _now()[:10]
        with self._tx() as db:
            total, mine = db.execute(
                "SELECT COUNT(*), COALESCE(SUM(workspace=?), 0) FROM live_runs WHERE day=?", (workspace, day)).fetchone()
            if mine >= per_visitor:
                return f"You've used your {per_visitor} live checks for today. The saved samples still work."
            if total >= per_day:
                return "The demo's live checks for today are used up. The saved samples still work."
            db.execute("INSERT INTO live_runs VALUES (?,?)", (day, workspace))
        return None
