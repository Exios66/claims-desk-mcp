from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from claims_mcp.coverage import evaluate
from claims_mcp.db.store import NotFound
from claims_mcp.tools.common import READ_ONLY, Deps, IsoDate, LossType, PolicyNumber, pick

FULL = (
    "Decide whether a loss is covered by a policy, using the insurer's coverage rules table (not judgment). "
    "Give the policy, the loss type and the loss date; optionally give the claimed amount to get the payable "
    "amount after the deductible, capped at the limit. Returns covered (true or false), the rule_id and reason "
    "that decided it, and, when covered, the responding coverage with its deductible and limit. Loss types: "
    "auto_collision, hail, water_damage (including burst pipes and flooded vehicles), theft, liability (injury "
    "or damage to others). Always use this rather than reasoning about coverage yourself. "
    "Example: {\"policy_number\": \"P-10422\", \"loss_type\": \"hail\", \"loss_date\": \"2026-10-18\", "
    "\"claimed_amount\": 14850}."
)
TERSE = "Check whether a loss type on a date is covered by a policy."


class CoverageDecision(BaseModel):
    policy_number: str
    loss_type: str
    loss_date: str
    covered: bool
    rule_id: str
    reason: str
    coverage_code: str | None = None
    deductible: int | None = Field(default=None, description="USD")
    limit: int | None = Field(default=None, description="USD")
    claimed_amount: float | None = None
    payable_amount: float | None = Field(
        default=None, description="USD: claimed amount minus deductible, capped at the limit; only when covered "
                                  "and a claimed amount was given.")
    policy_status: str
    coverage_period: str = Field(description="inception to end, end exclusive")


def register(mcp: MCPServer, deps: Deps) -> None:
    @mcp.tool(name="check_coverage", title="Check coverage",
              description=pick(deps.settings.descriptions, FULL, TERSE), annotations=READ_ONLY)
    def check_coverage(
        policy_number: PolicyNumber,
        loss_type: LossType,
        loss_date: IsoDate,
        claimed_amount: Annotated[float | None, Field(ge=0, le=10_000_000, description="USD")] = None,
    ) -> CoverageDecision:
        try:
            p = deps.store.policy(policy_number)
        except NotFound as e:
            raise ToolError(str(e)) from None
        covs = {c["coverage_code"]: (c["limit_amount"], c["deductible"]) for c in deps.store.coverages(policy_number)}
        d = evaluate(p, covs, loss_type, loss_date, claimed_amount, rules=deps.store.rules())
        end = p["ended_date"] or p["expiry_date"]
        return CoverageDecision(
            policy_number=policy_number, loss_type=loss_type, loss_date=loss_date.isoformat(), covered=d.covered,
            rule_id=d.rule_id, reason=d.reason, coverage_code=d.coverage_code, deductible=d.deductible,
            limit=d.limit, claimed_amount=claimed_amount, payable_amount=d.payable, policy_status=p["status"],
            coverage_period=f"{p['inception_date']} to {end}")
