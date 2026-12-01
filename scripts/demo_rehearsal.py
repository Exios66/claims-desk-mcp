"""Rehearse the demo's three steps against the real server, without a model.

Checks that the data and flow the video relies on are in place: the adjuster finds Dana Ortiz's hail
claim and its coverage, can't change its status, and a supervisor's change applies only after a person
confirms, with before and after in the audit log. Uses a scratch copy of the database.

    python scripts/demo_rehearsal.py
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

import anyio
from mcp import Client
from mcp_types import ElicitResult

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claims_mcp.audit_report import render, summarize  # noqa: E402
from claims_mcp.auth.roles import Principal  # noqa: E402
from claims_mcp.config import Settings, packaged_db  # noqa: E402
from claims_mcp.server import create_server, fixed_principal  # noqa: E402


def show(label: str, value) -> None:
    print(f"  {label}: {json.dumps(value) if not isinstance(value, str) else value}")


async def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    db, audit = tmp / "claims.db", tmp / "audit.jsonl"
    shutil.copyfile(packaged_db(), db)
    settings = Settings(db_path=db, audit_path=audit)
    ok = True

    print(
        "Step 1 (adjuster ADJ-05): is the hail claim on Dana Ortiz's policy covered, "
        "and what's left after the deductible?"
    )
    async with Client(create_server(settings, fixed_principal(Principal("ADJ-05", "adjuster")))) as c:
        found = (await c.call_tool("search_policyholders", {"name": "Dana Ortiz"})).structured_content
        holder = found["matches"][0]
        show(
            "search_policyholders",
            f"{holder['full_name']} ({holder['holder_id']}), policies "
            + ", ".join(p["policy_number"] for p in holder["policies"]),
        )
        hail = None
        for pol in holder["policies"]:
            claims = (await c.call_tool("list_claims", {"policy_number": pol["policy_number"]})).structured_content
            show(
                f"list_claims {pol['policy_number']}",
                [(x["claim_id"], x["loss_type"], x["status"]) for x in claims["claims"]],
            )
            hail = hail or next(((pol["policy_number"], x) for x in claims["claims"] if x["loss_type"] == "hail"), None)
        assert hail, "no hail claim visible to ADJ-05"
        pn, claim = hail
        cov = (
            await c.call_tool(
                "check_coverage",
                {
                    "policy_number": pn,
                    "loss_type": "hail",
                    "loss_date": claim["loss_date"],
                    "claimed_amount": claim["claimed_amount"],
                },
            )
        ).structured_content
        show(
            "check_coverage",
            f"covered={cov['covered']} ({cov['rule_id']}), deductible ${cov['deductible']:,}, "
            f"payable ${cov['payable_amount']:,.2f}",
        )
        ok &= cov["covered"] and cov["payable_amount"] == 13850.0

        print("Step 2 (same adjuster): close the claim")
        names = [t.name for t in (await c.list_tools()).tools]
        show("update_claim_status listed for adjuster", "update_claim_status" in names)
        r = await c.call_tool(
            "update_claim_status",
            {"claim_id": claim["claim_id"], "new_status": "closed", "reason": "Customer asked to close it."},
        )
        show("calling it anyway", r.content[0].text)
        ok &= "update_claim_status" not in names and r.is_error

    print("Step 3 (supervisor SUP-01): approve it, with the confirmation round trip")
    prompts = []

    async def person(_ctx, params):
        prompts.append(params.message)
        return ElicitResult(action="accept", content={"confirm": True})

    async with Client(
        create_server(settings, fixed_principal(Principal("SUP-01", "supervisor"))), elicitation_callback=person
    ) as c:
        r = (
            await c.call_tool(
                "update_claim_status",
                {
                    "claim_id": claim["claim_id"],
                    "new_status": "approved",
                    "reason": "Roof inspection confirms hail damage.",
                },
            )
        ).structured_content
        show("confirmation shown to the person", prompts[0].replace("\n", " | "))
        show("result", r["message"])
        ok &= r["applied"] is True

    lines = [json.loads(line) for line in audit.read_text().splitlines()]
    change = next(line for line in lines if line["type"] == "change" and line["tool"] == "update_claim_status")
    show("audit before/after", {"before": change["before"]["status"], "after": change["after"]["status"]})
    print("\nAudit summary:\n" + render(summarize(lines)))
    shutil.rmtree(tmp, ignore_errors=True)
    print("\nrehearsal " + ("passed" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(anyio.run(main))
