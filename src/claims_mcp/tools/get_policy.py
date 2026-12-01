from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from claims_mcp.db.store import NotFound
from claims_mcp.tools.common import READ_ONLY, Deps, PolicyNumber, pick

FULL = (
    "Get one policy: who holds it, its line (motor or home), product, status (active, expired, lapsed or "
    "cancelled), term dates, and each coverage with its limit and deductible in USD. Coverage runs from "
    "inception_date up to but not including expiry_date, or ended_date if the policy lapsed or was cancelled. "
    "Use this for questions about limits, deductibles or whether a policy is in force; to decide whether a "
    "specific loss is covered, use check_coverage instead. "
    "Example: {\"policy_number\": \"P-10422\"}."
)
TERSE = "Get a policy's coverages, limits, deductibles, status and term."


class Coverage(BaseModel):
    coverage_code: str
    limit: int = Field(description="USD")
    deductible: int = Field(description="USD")


class Policy(BaseModel):
    policy_number: str
    holder_id: str
    holder_name: str
    line: str
    product: str
    status: str
    inception_date: str
    expiry_date: str
    ended_date: str | None
    coverages: list[Coverage]
    insured_object: dict[str, str | int | float]


def register(mcp: MCPServer, deps: Deps) -> None:
    @mcp.tool(name="get_policy", title="Get policy", description=pick(deps.settings.descriptions, FULL, TERSE),
              annotations=READ_ONLY)
    def get_policy(policy_number: PolicyNumber) -> Policy:
        try:
            p = deps.store.policy(policy_number)
        except NotFound as e:
            raise ToolError(str(e)) from None
        covs = [Coverage(coverage_code=c["coverage_code"], limit=c["limit_amount"], deductible=c["deductible"])
                for c in deps.store.coverages(policy_number)]
        return Policy(**p, coverages=covs, insured_object=deps.store.insured_object(policy_number, p["line"]))
