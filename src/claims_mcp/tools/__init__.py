"""One module per tool. Registration order is the order tools/list returns."""

from mcp.server.mcpserver import MCPServer

from claims_mcp.tools import (
    add_claim_note,
    check_coverage,
    get_claim,
    get_policy,
    get_risk_tier,
    list_claims,
    search_policyholders,
    update_claim_status,
)
from claims_mcp.tools.common import Deps

MODULES = (
    search_policyholders,
    get_policy,
    list_claims,
    get_claim,
    check_coverage,
    add_claim_note,
    update_claim_status,
    get_risk_tier,
)


def register_all(mcp: MCPServer, deps: Deps) -> None:
    for module in MODULES:
        module.register(mcp, deps)
    if deps.settings.decoys:
        from claims_mcp.tools import decoys

        decoys.register(mcp, deps)
