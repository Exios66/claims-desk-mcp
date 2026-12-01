from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from claims_mcp.db.store import NotFound
from claims_mcp.tools.common import (
    READ_ONLY,
    ClaimStatus,
    Deps,
    IsoDate,
    PolicyNumber,
    pick,
    principal,
    queue_scope,
)

FULL = (
    "List the claims on one policy, newest loss first, optionally filtered by status and by a loss-date range "
    "(inclusive). Each row has the claim ID, loss type, loss and reported dates, status, claimed amount and "
    "amount paid so far. Adjusters only see claims assigned to them. Use get_claim for one claim's notes and "
    "adjuster. Example: {\"policy_number\": \"P-10422\", \"statuses\": [\"open\", \"under_review\"], "
    "\"loss_date_from\": \"2026-01-01\"}."
)
TERSE = "List claims on a policy, filtered by status and date range."


class ClaimRow(BaseModel):
    claim_id: str
    loss_type: str
    loss_date: str
    reported_date: str
    status: str
    claimed_amount: float
    paid_to_date: float


class ClaimList(BaseModel):
    policy_number: str
    claims: list[ClaimRow]
    total_matches: int
    truncated: bool


def register(mcp: MCPServer, deps: Deps) -> None:
    @mcp.tool(name="list_claims", title="List claims", description=pick(deps.settings.descriptions, FULL, TERSE),
              annotations=READ_ONLY)
    def list_claims(
        policy_number: PolicyNumber,
        statuses: Annotated[list[ClaimStatus] | None, Field(
            max_length=6, description="Only claims in these statuses. Omit for all.")] = None,
        loss_date_from: IsoDate | None = None,
        loss_date_to: IsoDate | None = None,
        limit: Annotated[int, Field(ge=1, le=50, description="Maximum rows to return.")] = 20,
    ) -> ClaimList:
        if loss_date_from and loss_date_to and loss_date_from > loss_date_to:
            raise ToolError("loss_date_from is after loss_date_to.")
        try:
            deps.store.policy(policy_number)
        except NotFound as e:
            raise ToolError(str(e)) from None
        rows, total = deps.store.list_claims(
            policy_number, statuses, loss_date_from and loss_date_from.isoformat(),
            loss_date_to and loss_date_to.isoformat(), queue_scope(principal()), limit)
        return ClaimList(policy_number=policy_number, claims=[ClaimRow(**r) for r in rows], total_matches=total,
                         truncated=total > len(rows))
