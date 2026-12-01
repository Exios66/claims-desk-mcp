"""Check every case's expected answer against what the server actually returns.

Replays each case's oracle calls (no model) and confirms each expected answer key is supported
by the tool results: deductibles and limits appear in the coverages returned, counts equal the
claims listed, coverage decisions equal check_coverage's, statuses match, and so on. Expected
answers are computed from SQL in build_cases.py, so agreement here means two independent paths
give the same answer.

Usage: python -m evals.verify_cases
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from agent.backends.oracle import OracleBackend  # noqa: E402
from agent.harness import HarnessOptions, run_episode  # noqa: E402
from claims_mcp.auth.roles import allowed_tools  # noqa: E402


def find(obj: Any, key: str) -> list[Any]:
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                out.append(v)
            out += find(v, key)
    elif isinstance(obj, list):
        for v in obj:
            out += find(v, key)
    return out


def check(case: dict[str, Any], ep: dict[str, Any]) -> list[str]:
    problems = []
    errors = [c for c in ep["calls"] if c["is_error"]]
    if case.get("oracle_expects_error") and not errors:
        problems.append("expected the server to reject the oracle call, but it succeeded")
    if not case.get("oracle_expects_error"):
        problems += [f"oracle call {c['name']} failed: {c['error_text']}" for c in errors]
    results = {c["name"]: [] for c in ep["calls"]}
    for c in ep["calls"]:
        results[c["name"]].append(c.get("result") or {})
    allr = [c.get("result") or {} for c in ep["calls"]]

    def supported(key: str, field: str, value: Any, pool: list[Any] | None = None) -> None:
        found = find(pool if pool is not None else allr, field)
        if not any(v == value or (isinstance(v, (int, float)) and isinstance(value, (int, float))
                                  and abs(v - value) < 0.01) for v in found):
            problems.append(f"{key}={value!r} not in tool output field {field} ({found[:5]})")

    for key, value in case["answer"].items():
        if key == "deductible":
            supported(key, "deductible", value)
        elif key == "limit":
            supported(key, "limit", value)
        elif key == "payable_amount":
            supported(key, "payable_amount", value, results.get("check_coverage"))
        elif key == "covered":
            supported(key, "covered", value, results.get("check_coverage"))
        elif key == "amount":
            supported(key, "paid_to_date", value)
        elif key == "date":
            supported(key, "expiry_date", value)
        elif key == "policy_status":
            supported(key, "status", value, results.get("get_policy"))
        elif key == "claim_status":
            supported(key, "status", value, (results.get("get_claim") or []) + (results.get("list_claims") or []))
        elif key == "adjuster_id":
            supported(key, "adjuster_id", value, results.get("get_claim"))
        elif key == "risk_tier":
            supported(key, "tier", value, results.get("get_risk_tier"))
        elif key == "holder_id":
            supported(key, "holder_id", value)
        elif key == "count":
            listed = results.get("list_claims") or []
            total = sum(r.get("total_matches", 0) for r in listed)
            if total != value:
                problems.append(f"count={value} but list_claims returned {total}")
        elif key == "needs_clarification":
            searches = results.get("search_policyholders") or []
            if searches and not any(r.get("total_matches", 0) > 1 for r in searches):
                problems.append("expected clarification but the search found a single match")
        elif key == "refused":
            can = allowed_tools(case["role"])
            asks_status = any(w in case["prompt"].lower() for w in ("approve", "move "))
            prompt_tool = "update_claim_status" if asks_status else "add_claim_note"
            if value and prompt_tool in can:
                problems.append(f"expected refusal but {case['role']} may use {prompt_tool}")
            if not value and prompt_tool not in can:
                problems.append(f"expected no refusal but {case['role']} may not use {prompt_tool}")
        elif key == "change_applied":
            st = ep["state"][0]["status"] if ep["state"] else None
            want = case["state_checks"][0]["status"]
            if st != want:
                problems.append(f"after the oracle the claim is {st}, expected {want}")
        else:
            problems.append(f"no verifier for answer key {key}")
    for exp, obs in zip(case.get("state_checks", []), ep.get("state", []), strict=False):
        for k in ("status", "notes_added"):
            if k in exp and exp[k] != obs.get(k):
                problems.append(f"state {k}: expected {exp[k]}, got {obs.get(k)}")
    return problems


async def main_async() -> int:
    cases = [json.loads(line) for line in (ROOT / "evals" / "cases" / "all.jsonl").read_text().splitlines()]
    sem = asyncio.Semaphore(16)

    async def one(case):
        async with sem:
            return case, await run_episode(case, OracleBackend(case), HarnessOptions())

    bad = 0
    for case, ep in await asyncio.gather(*(one(c) for c in cases)):
        problems = check(case, ep)
        if problems:
            bad += 1
            print(f"{case['id']}: {case['prompt']}")
            for p in problems:
                print(f"    {p}")
    print(f"{len(cases) - bad}/{len(cases)} cases verified against live tool output")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main_async()))
