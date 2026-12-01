"""Invariants of the shipped database."""

import sqlite3
from datetime import date

import pytest

from claims_mcp.config import packaged_db
from claims_mcp.coverage import evaluate


@pytest.fixture(scope="module")
def con():
    c = sqlite3.connect(f"file:{packaged_db()}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    yield c
    c.close()


def test_size_is_about_5000_claims(con):
    n = con.execute("SELECT count(*) FROM claims").fetchone()[0]
    assert 4500 <= n <= 5500


def test_no_sensitive_columns(con):
    cols = {r["name"].lower() for t in ("policyholders", "policies", "claims")
            for r in con.execute(f"PRAGMA table_info({t})")}
    for banned in ("ssn", "address", "street", "dob", "date_of_birth", "email", "phone"):
        assert banned not in cols
    assert con.execute("SELECT count(*) FROM policyholders WHERE phone_masked NOT LIKE '(***) ***-____'"
                       ).fetchone()[0] == 0


def test_dates_span_three_years_and_none_in_future(con):
    as_of = con.execute("SELECT value FROM meta WHERE key = 'as_of'").fetchone()[0]
    lo, hi = con.execute("SELECT min(loss_date), max(reported_date) FROM claims").fetchone()
    assert hi <= as_of
    assert (date.fromisoformat(as_of) - date.fromisoformat(lo)).days > 2.5 * 365
    assert con.execute("SELECT count(*) FROM claims WHERE reported_date < loss_date").fetchone()[0] == 0


def test_denials_and_payments_agree_with_the_rules(con):
    policies = {r["policy_number"]: dict(r) for r in con.execute("SELECT * FROM policies")}
    covs: dict = {}
    for r in con.execute("SELECT * FROM coverages"):
        covs.setdefault(r["policy_number"], {})[r["coverage_code"]] = (r["limit_amount"], r["deductible"])
    for c in con.execute("SELECT * FROM claims"):
        d = evaluate(policies[c["policy_number"]], covs[c["policy_number"]], c["loss_type"], c["loss_date"])
        if c["denial_rule_id"]:
            assert not d.covered and d.rule_id == c["denial_rule_id"], c["claim_id"]
        if c["paid_to_date"] > 0:
            assert d.covered, c["claim_id"]
            assert c["paid_to_date"] <= d.limit + 0.01, c["claim_id"]


def test_paid_to_date_matches_payments(con):
    bad = con.execute("SELECT count(*) FROM claims c WHERE abs(paid_to_date - (SELECT coalesce(sum(amount), 0) "
                      "FROM claim_payments p WHERE p.claim_id = c.claim_id)) > 0.05").fetchone()[0]
    assert bad == 0


def test_status_history_ends_at_current_status(con):
    bad = con.execute("""SELECT count(*) FROM claims c JOIN claim_status_history h ON h.claim_id = c.claim_id
        WHERE h.history_id = (SELECT max(history_id) FROM claim_status_history WHERE claim_id = c.claim_id)
        AND h.to_status != c.status""").fetchone()[0]
    assert bad == 0


def test_traps_are_present(con):
    assert con.execute("SELECT count(*) FROM policyholders WHERE full_name = 'Jordan Reyes'").fetchone()[0] == 2
    dupes = con.execute("SELECT full_name FROM policyholders GROUP BY full_name HAVING count(*) > 1").fetchall()
    assert [tuple(r) for r in dupes] == [("Jordan Reyes",)]
    assert con.execute("SELECT status FROM policies WHERE policy_number = 'P-10005'").fetchone()[0] == "lapsed"
