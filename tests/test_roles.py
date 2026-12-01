import pytest
from mcp import Client

from claims_mcp.auth.env import IdentityError, principal_from_env
from claims_mcp.auth.roles import TOOL_MIN_ROLE

pytestmark = pytest.mark.anyio

VIEWER = ["search_policyholders", "get_policy", "list_claims", "get_claim", "check_coverage", "get_risk_tier"]


@pytest.mark.parametrize("role,user,expected", [
    ("viewer", "viewer-1", VIEWER),
    ("adjuster", "ADJ-05", [*VIEWER[:5], "add_claim_note", "get_risk_tier"]),
    ("supervisor", "SUP-01", list(TOOL_MIN_ROLE)),
])
async def test_tools_list_depends_on_role_and_is_stably_ordered(make_server, role, user, expected):
    async with Client(make_server(role, user)) as c:
        first = [t.name for t in (await c.list_tools(cache_mode="refresh")).tools]
        second = [t.name for t in (await c.list_tools(cache_mode="refresh")).tools]
    assert first == expected
    assert first == second


async def test_every_tool_has_schema_description_and_annotations(make_server):
    async with Client(make_server("supervisor", "SUP-01")) as c:
        tools = (await c.list_tools()).tools
    for t in tools:
        assert t.input_schema["type"] == "object"
        assert t.output_schema is not None, t.name
        assert t.annotations is not None and t.annotations.read_only_hint is not None, t.name
        assert "Example:" in (t.description or ""), t.name
    read_only = {t.name for t in tools if t.annotations.read_only_hint}
    assert read_only == {"search_policyholders", "get_policy", "list_claims", "get_claim", "check_coverage",
                         "get_risk_tier"}


async def test_terse_descriptions_switch(make_server):
    async with Client(make_server("viewer", "v", descriptions="terse")) as c:
        tools = (await c.list_tools()).tools
    assert all("Example:" not in (t.description or "") for t in tools)


@pytest.mark.parametrize("role,user,tool,args", [
    ("viewer", "viewer-1", "add_claim_note",
     {"claim_id": "CLM-2026-900001", "note": "x", "idempotency_key": "abcdefgh"}),
    ("adjuster", "ADJ-05", "update_claim_status",
     {"claim_id": "CLM-2026-900001", "new_status": "closed", "reason": "close it"}),
])
async def test_calling_an_unlisted_tool_is_denied_server_side(make_server, audit_lines, role, user, tool, args):
    async with Client(make_server(role, user)) as c:
        r = await c.call_tool(tool, args)
    assert r.is_error
    assert "Permission denied" in r.content[0].text
    assert audit_lines()[-1]["status"] == "denied"


def test_identity_from_env():
    assert principal_from_env({}).role == "viewer"
    p = principal_from_env({"CLAIMS_ROLE": "adjuster", "CLAIMS_USER": "ADJ-05"})
    assert (p.role, p.user_id) == ("adjuster", "ADJ-05")
    with pytest.raises(IdentityError):
        principal_from_env({"CLAIMS_ROLE": "adjuster", "CLAIMS_USER": "SUP-01"})
    with pytest.raises(IdentityError):
        principal_from_env({"CLAIMS_ROLE": "admin"})
