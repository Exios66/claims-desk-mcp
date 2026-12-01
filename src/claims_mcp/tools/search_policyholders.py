from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from claims_mcp.tools.common import READ_ONLY, Deps, PolicyNumber, pick

FULL = (
    "Find policyholders (customers) by name, policy number or ZIP code. Give at least one of the three; when "
    "you give several, a customer must match all of them. Name matching is case-insensitive and matches each "
    "word you give against the full name. Returns at most 10 matches, each with a holder_id, masked phone "
    "number and the customer's policies, plus total_matches so you can tell when results were cut off. If "
    "several different customers match, ask the user which one they mean rather than guessing. "
    "Example: {\"name\": \"Dana Ortiz\"} or {\"zip\": \"55802\", \"name\": \"Reyes\"}."
)
TERSE = "Search policyholders by name, policy number or ZIP."


class PolicyRef(BaseModel):
    policy_number: str
    line: str
    product: str
    status: str


class Holder(BaseModel):
    holder_id: str
    full_name: str
    zip: str
    phone_masked: str
    customer_since: str
    policies: list[PolicyRef]


class SearchResult(BaseModel):
    matches: list[Holder]
    total_matches: int = Field(description="Matches before the 10-result cap.")
    truncated: bool


def register(mcp: MCPServer, deps: Deps) -> None:
    @mcp.tool(name="search_policyholders", title="Search policyholders",
              description=pick(deps.settings.descriptions, FULL, TERSE), annotations=READ_ONLY)
    def search_policyholders(
        name: Annotated[str | None, Field(min_length=2, max_length=80,
                                          description="Full or partial customer name.")] = None,
        policy_number: PolicyNumber | None = None,
        zip: Annotated[str | None, Field(pattern=r"^\d{5}$", description="Five-digit ZIP code.")] = None,
    ) -> SearchResult:
        if not (name or policy_number or zip):
            raise ToolError("Give at least one of name, policy_number or zip.")
        rows, total = deps.store.search_holders(name, policy_number, zip, limit=10)
        return SearchResult(matches=[Holder(**r) for r in rows], total_matches=total, truncated=total > len(rows))
