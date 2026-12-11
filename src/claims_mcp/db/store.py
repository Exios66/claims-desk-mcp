"""All database access. Parameterized SQL only; no string-built WHERE clauses from user input."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from claims_mcp.coverage import Rule
from claims_mcp.telemetry import span

ACTIVE_STATUSES = ("open", "under_review", "approved")


class NotFound(LookupError):
    pass


class Conflict(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._con = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA foreign_keys = ON")
        self._lock = threading.Lock()

    def close(self) -> None:
        self._con.close()

    # ------------------------------------------------------------------ plumbing

    def _all(self, sql: str, params: Sequence[Any] = ()) -> list[dict]:
        with self._lock, span("sql.query", **{"db.system": "sqlite", "db.statement": sql.split()[0]}):
            return [dict(r) for r in self._con.execute(sql, params).fetchall()]

    def _one(self, sql: str, params: Sequence[Any] = ()) -> dict | None:
        rows = self._all(sql, params)
        return rows[0] if rows else None

    def meta(self) -> dict[str, str]:
        return {r["key"]: r["value"] for r in self._all("SELECT key, value FROM meta")}

    # ------------------------------------------------------------------ people

    def adjuster(self, adjuster_id: str) -> dict | None:
        return self._one("SELECT adjuster_id, full_name, team, role FROM adjusters WHERE adjuster_id = ?",
                         (adjuster_id,))

    def search_holders(self, name: str | None, policy_number: str | None, zip_code: str | None,
                       limit: int) -> tuple[list[dict], int]:
        where, params = [], []
        if name:
            for token in name.split():
                where.append("h.full_name LIKE ? ESCAPE '\\'")
                escaped = token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                params.append(f"%{escaped}%")
        if policy_number:
            where.append("h.holder_id IN (SELECT holder_id FROM policies WHERE policy_number = ?)")
            params.append(policy_number)
        if zip_code:
            where.append("h.zip = ?")
            params.append(zip_code)
        clause = " AND ".join(where) or "1 = 1"
        total = self._one(f"SELECT count(*) AS n FROM policyholders h WHERE {clause}", params)["n"]  # type: ignore[index]
        rows = self._all(
            f"SELECT h.holder_id, h.full_name, h.zip, h.phone_masked, h.customer_since FROM policyholders h "
            f"WHERE {clause} ORDER BY h.last_name, h.first_name, h.holder_id LIMIT ?", [*params, limit])
        for r in rows:
            r["policies"] = self._all(
                "SELECT policy_number, line, product, status FROM policies WHERE holder_id = ? "
                "ORDER BY inception_date DESC", (r["holder_id"],))
        return rows, total

    # ------------------------------------------------------------------ policies

    def policy(self, policy_number: str) -> dict:
        p = self._one(
            "SELECT p.policy_number, p.holder_id, h.full_name AS holder_name, p.line, p.product, p.status, "
            "p.inception_date, p.expiry_date, p.ended_date FROM policies p "
            "JOIN policyholders h USING (holder_id) WHERE p.policy_number = ?", (policy_number,))
        if p is None:
            raise NotFound(f"Policy {policy_number} not found.")
        return p

    def coverages(self, policy_number: str) -> list[dict]:
        return self._all(
            "SELECT coverage_code, limit_amount, deductible FROM coverages WHERE policy_number = ? "
            "ORDER BY coverage_code", (policy_number,))

    def insured_object(self, policy_number: str, line: str) -> dict:
        if line == "motor":
            return self._one(
                "SELECT vehicle_value, vehicle_age, vehicle_group, annual_mileage FROM motor_details "
                "WHERE policy_number = ?", (policy_number,)) or {}
        return self._one(
            "SELECT property_value, contents_value, construction_type, flood_zone, bedrooms FROM home_details "
            "WHERE policy_number = ?", (policy_number,)) or {}

    def rules(self) -> list[Rule]:
        return [Rule(**r) for r in self._all(
            "SELECT rule_id, priority, kind, outcome, description, line, product, loss_type, coverage_code "
            "FROM coverage_rules ORDER BY priority")]

    def driving_profile(self, policy_number: str) -> dict | None:
        return self._one("SELECT * FROM driving_profiles WHERE policy_number = ?", (policy_number,))

    # ------------------------------------------------------------------ claims

    def list_claims(self, policy_number: str, statuses: Iterable[str] | None, loss_from: str | None,
                    loss_to: str | None, adjuster_id: str | None, limit: int) -> tuple[list[dict], int]:
        where, params = ["policy_number = ?"], [policy_number]
        statuses = list(statuses or [])
        if statuses:
            where.append(f"status IN ({', '.join('?' for _ in statuses)})")
            params.extend(statuses)
        if loss_from:
            where.append("loss_date >= ?"); params.append(loss_from)
        if loss_to:
            where.append("loss_date <= ?"); params.append(loss_to)
        if adjuster_id:
            where.append("adjuster_id = ?"); params.append(adjuster_id)
        clause = " AND ".join(where)
        total = self._one(f"SELECT count(*) AS n FROM claims WHERE {clause}", params)["n"]  # type: ignore[index]
        rows = self._all(
            "SELECT claim_id, loss_type, loss_date, reported_date, status, claimed_amount, paid_to_date "
            f"FROM claims WHERE {clause} ORDER BY loss_date DESC, claim_id DESC LIMIT ?", [*params, limit])
        return rows, total

    def claim(self, claim_id: str, adjuster_id: str | None = None) -> dict:
        """One claim. With ``adjuster_id``, claims on other queues read as not found."""
        sql = ("SELECT claim_id, policy_number, loss_type, loss_date, reported_date, status, adjuster_id, "
               "claimed_amount, paid_to_date, reserve_amount, settled_date, closed_date, denial_rule_id, "
               "description FROM claims WHERE claim_id = ?")
        params: list[Any] = [claim_id]
        if adjuster_id:
            sql += " AND adjuster_id = ?"
            params.append(adjuster_id)
        c = self._one(sql, params)
        if c is None:
            raise NotFound(f"Claim {claim_id} not found.")
        return c

    def notes(self, claim_id: str, limit: int = 10) -> tuple[list[dict], int]:
        total = self._one("SELECT count(*) AS n FROM claim_notes WHERE claim_id = ?", (claim_id,))["n"]  # type: ignore[index]
        rows = self._all(
            "SELECT note_id, author_id, created_at, body FROM claim_notes WHERE claim_id = ? "
            "ORDER BY created_at DESC, note_id DESC LIMIT ?", (claim_id, limit))
        return rows, total

    def add_note(self, claim_id: str, author_id: str, body: str, idempotency_key: str) -> tuple[dict, bool]:
        """Insert a note, or return the existing one if this key was already used for the same note."""
        with self._lock:
            existing = self._con.execute(
                "SELECT note_id, claim_id, author_id, created_at, body FROM claim_notes WHERE idempotency_key = ?",
                (idempotency_key,)).fetchone()
            if existing is not None:
                e = dict(existing)
                if (e["claim_id"], e["author_id"], e["body"]) != (claim_id, author_id, body):
                    raise Conflict("This idempotency_key was already used for a different note. "
                                   "Use a new key for a new note.")
                return e, True
            created = _now()
            cur = self._con.execute(
                "INSERT INTO claim_notes (claim_id, author_id, created_at, body, idempotency_key) "
                "VALUES (?, ?, ?, ?, ?)", (claim_id, author_id, created, body, idempotency_key))
            return {"note_id": cur.lastrowid, "claim_id": claim_id, "author_id": author_id,
                    "created_at": created, "body": body}, False

    def last_status_change(self, claim_id: str, changed_by: str) -> dict | None:
        """The most recent status change to this claim by this caller, or None."""
        with self._lock:
            row = self._con.execute(
                "SELECT from_status, to_status, changed_at FROM claim_status_history WHERE claim_id = ? AND "
                "changed_by = ? ORDER BY changed_at DESC, history_id DESC LIMIT 1", (claim_id, changed_by)).fetchone()
        return dict(row) if row is not None else None

    def update_status(self, claim_id: str, expected_from: str, to_status: str, reason: str,
                      changed_by: str) -> dict:
        """Compare-and-set on status, with a history row. Returns before and after."""
        with self._lock:
            self._con.execute("BEGIN IMMEDIATE")
            try:
                row = self._con.execute("SELECT status, reserve_amount, closed_date FROM claims WHERE claim_id = ?",
                                        (claim_id,)).fetchone()
                if row is None:
                    raise NotFound(f"Claim {claim_id} not found.")
                if row["status"] != expected_from:
                    raise Conflict(f"Claim {claim_id} changed to {row['status']} since the change was proposed; "
                                   "nothing was applied. Propose the change again.")
                now = _now()
                closed_date = now[:10] if to_status == "closed" else (None if to_status == "open" else
                                                                       row["closed_date"])
                reserve = 0.0 if to_status in ("denied", "paid", "closed") else row["reserve_amount"]
                self._con.execute(
                    "UPDATE claims SET status = ?, closed_date = ?, reserve_amount = ? WHERE claim_id = ?",
                    (to_status, closed_date, reserve, claim_id))
                self._con.execute(
                    "INSERT INTO claim_status_history (claim_id, from_status, to_status, reason, changed_by, "
                    "changed_at) VALUES (?, ?, ?, ?, ?, ?)", (claim_id, expected_from, to_status, reason,
                                                               changed_by, now))
                self._con.execute("COMMIT")
            except BaseException:
                self._con.execute("ROLLBACK")
                raise
        return {"before": {"status": expected_from, "reserve_amount": row["reserve_amount"],
                           "closed_date": row["closed_date"]},
                "after": {"status": to_status, "reserve_amount": reserve, "closed_date": closed_date},
                "changed_at": now}
