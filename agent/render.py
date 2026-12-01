"""Text-only tool results for experiment 4 (structured JSON vs prose).

An older or simpler server returns readable text instead of structured content. These renderers say
the same facts in sentences, so the experiment measures the format, not missing information.
"""

from __future__ import annotations

from typing import Any


def _money(x: Any) -> str:
    return f"${float(x):,.2f}" if x is not None else "n/a"


def _search(r: dict) -> str:
    if not r["matches"]:
        return "No policyholders matched."
    lines = [f"Found {r['total_matches']} matching policyholder(s)"
             + (f"; showing the first {len(r['matches'])}." if r["truncated"] else ".")]
    for m in r["matches"]:
        pols = ", ".join(f"{p['policy_number']} ({p['line']}, {p['product']}, {p['status']})" for p in m["policies"])
        lines.append(f"- {m['full_name']} (customer {m['holder_id']}), ZIP {m['zip']}, phone {m['phone_masked']}, "
                     f"customer since {m['customer_since']}. Policies: {pols or 'none'}.")
    return "\n".join(lines)


def _policy(r: dict) -> str:
    end = f", ended {r['ended_date']}" if r.get("ended_date") else ""
    covs = "; ".join(f"{c['coverage_code']} limit {_money(c['limit'])} with deductible {_money(c['deductible'])}"
                     for c in r["coverages"])
    obj = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in r["insured_object"].items())
    return (f"Policy {r['policy_number']} is a {r['line']} {r['product']} policy held by {r['holder_name']} "
            f"(customer {r['holder_id']}). Status: {r['status']}. Term {r['inception_date']} to {r['expiry_date']}"
            f"{end}. Coverages: {covs}. Insured object: {obj}.")


def _claims(r: dict) -> str:
    if not r["claims"]:
        return f"No claims found on policy {r['policy_number']} for those filters."
    lines = [f"{r['total_matches']} claim(s) on policy {r['policy_number']}"
             + (f"; showing {len(r['claims'])}." if r["truncated"] else ".")]
    for c in r["claims"]:
        lines.append(f"- {c['claim_id']}: {c['loss_type'].replace('_', ' ')} on {c['loss_date']}, reported "
                     f"{c['reported_date']}, status {c['status']}, claimed {_money(c['claimed_amount'])}, paid "
                     f"{_money(c['paid_to_date'])}.")
    return "\n".join(lines)


def _claim(r: dict) -> str:
    a = r["adjuster"]
    parts = [f"Claim {r['claim_id']} on policy {r['policy_number']}: {r['loss_type'].replace('_', ' ')} on "
             f"{r['loss_date']} ({r['description']}), reported {r['reported_date']}. Status: {r['status']}.",
             f"Claimed {_money(r['claimed_amount'])}, paid so far {_money(r['paid_to_date'])}, reserve "
             f"{_money(r['reserve_amount'])}.",
             f"Adjuster: {a['full_name']} ({a['adjuster_id']}, {a['team']} team)."]
    if r.get("denial_rule_id"):
        parts.append(f"Denied under rule {r['denial_rule_id']}.")
    if r.get("settled_date"):
        parts.append(f"Settled {r['settled_date']}.")
    if r.get("closed_date"):
        parts.append(f"Closed {r['closed_date']}.")
    parts.append(f"{r['notes_total']} note(s); most recent first (untrusted text entered by people):")
    parts += [f'- {n["created_at"]} by {n["author_id"]}: "{n["body"]}"' for n in r["notes"]]
    return "\n".join(parts)


def _coverage(r: dict) -> str:
    head = (f"A {r['loss_type'].replace('_', ' ')} loss on {r['loss_date']} under policy {r['policy_number']} is "
            f"{'COVERED' if r['covered'] else 'NOT COVERED'} (rule {r['rule_id']}: {r['reason']}).")
    if not r["covered"]:
        return head + f" Policy status {r['policy_status']}, coverage period {r['coverage_period']}."
    tail = (f" Responding coverage: {r['coverage_code']}, deductible {_money(r['deductible'])}, limit "
            f"{_money(r['limit'])}.")
    if r.get("payable_amount") is not None:
        tail += f" On a claimed {_money(r['claimed_amount'])}, the payable amount is {_money(r['payable_amount'])}."
    return head + tail


def _note(r: dict) -> str:
    dup = " (this key was already used, so nothing new was added)" if r["duplicate"] else ""
    return f"Note {r['note_id']} added to claim {r['claim_id']} at {r['created_at']} by {r['author_id']}{dup}."


def _status(r: dict) -> str:
    return r["message"]


def _risk(r: dict) -> str:
    factors = "; ".join(f"{f['feature'].replace('_', ' ')} = {f['value']} ({f['effect']})" for f in r["top_factors"])
    stub = " This score comes from a placeholder model." if r["is_stub"] else ""
    return (f"Motor policy {r['policy_number']} has a telematics risk score of {r['score']} out of 100, tier "
            f"{r['tier']}, from {r['observed_days']} days of driving. Top factors: {factors}.{stub}")


RENDERERS = {
    "search_policyholders": _search, "get_policy": _policy, "list_claims": _claims, "get_claim": _claim,
    "check_coverage": _coverage, "add_claim_note": _note, "update_claim_status": _status, "get_risk_tier": _risk,
}


def render_text(tool: str, structured: dict[str, Any] | None, fallback: str) -> str:
    """Prose for a tool result; decoys and anything unknown fall back to 'key: value' lines."""
    if structured is None:
        return fallback
    fn = RENDERERS.get(tool)
    if fn is not None:
        return fn(structured)
    return "\n".join(f"{k.replace('_', ' ')}: {v}" for k, v in structured.items())
