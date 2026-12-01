"""Row-level access, notes, confirmation, and hardening."""

import pytest
from mcp import Client
from mcp.shared.exceptions import MCPError
from mcp_types import ElicitResult

pytestmark = pytest.mark.anyio


def answer(action="accept", confirm=True, seen=None):
    async def cb(ctx, params):
        if seen is not None:
            seen.append(params.message)
        return ElicitResult(action=action, content={"confirm": confirm} if action == "accept" else None)
    return cb


# ---------------------------------------------------------------- row-level access

async def test_adjuster_sees_only_their_queue(make_server, fixtures):
    demo = fixtures["demo"]
    async with Client(make_server("adjuster", "ADJ-05")) as c:
        assert not (await c.call_tool("get_claim", {"claim_id": demo["hail_claim"]})).is_error
        other = await c.call_tool("get_claim", {"claim_id": demo["closed_motor_claim"]})
        missing = await c.call_tool("get_claim", {"claim_id": "CLM-2026-999999"})
        listed = await c.call_tool("list_claims", {"policy_number": demo["motor_policy"]})
        note = await c.call_tool("add_claim_note", {"claim_id": demo["closed_motor_claim"], "note": "hi",
                                                    "idempotency_key": "rowlevel-1"})
    # Someone else's claim reads exactly like a claim that does not exist.
    assert other.is_error and missing.is_error
    assert other.content[0].text.replace(demo["closed_motor_claim"], "X") == \
        missing.content[0].text.replace("CLM-2026-999999", "X")
    assert listed.structured_content["total_matches"] == 0
    assert note.is_error and "not found" in note.content[0].text


async def test_viewer_and_supervisor_see_all_claims(make_server, fixtures):
    for role, user in (("viewer", "v"), ("supervisor", "SUP-01")):
        async with Client(make_server(role, user)) as c:
            r = await c.call_tool("get_claim", {"claim_id": fixtures["demo"]["closed_motor_claim"]})
        assert not r.is_error


# ---------------------------------------------------------------- notes

async def test_add_note_is_idempotent_and_audited(make_server, fixtures, audit_lines):
    claim = fixtures["demo"]["hail_claim"]
    args = {"claim_id": claim, "note": "Called insured; inspection Dec 3.", "idempotency_key": "note-0001"}
    async with Client(make_server("adjuster", "ADJ-05")) as c:
        first = (await c.call_tool("add_claim_note", args)).structured_content
        again = (await c.call_tool("add_claim_note", args)).structured_content
        clash = await c.call_tool("add_claim_note", {**args, "note": "Different text"})
        notes = (await c.call_tool("get_claim", {"claim_id": claim})).structured_content
    assert not first["duplicate"] and again["duplicate"] and first["note_id"] == again["note_id"]
    assert clash.is_error and "different note" in clash.content[0].text
    assert notes["notes_total"] == 3
    changes = [line for line in audit_lines() if line["type"] == "change"]
    assert len(changes) == 1 and changes[0]["entity"] == claim


# ---------------------------------------------------------------- confirmation

async def test_status_change_applies_only_after_confirmation(make_server, fixtures, audit_lines):
    claim = fixtures["demo"]["hail_claim"]
    seen: list[str] = []
    async with Client(make_server("supervisor", "SUP-01"), elicitation_callback=answer(seen=seen)) as c:
        r = await c.call_tool("update_claim_status", {"claim_id": claim, "new_status": "approved",
                                                      "reason": "Inspection confirms hail damage."})
        after = (await c.call_tool("get_claim", {"claim_id": claim})).structured_content
    assert r.structured_content["applied"] is True
    assert after["status"] == "approved"
    assert "under_review to approved" in seen[0]
    statuses = [line["status"] for line in audit_lines() if line["type"] == "call"]
    assert statuses[:2] == ["input_required", "ok"]
    change = next(line for line in audit_lines() if line["type"] == "change")
    assert change["before"]["status"] == "under_review" and change["after"]["status"] == "approved"


@pytest.mark.parametrize("action,confirm", [("decline", None), ("cancel", None), ("accept", False)])
async def test_status_change_not_applied_without_explicit_yes(make_server, fixtures, action, confirm):
    claim = fixtures["demo"]["hail_claim"]
    async with Client(make_server("supervisor", "SUP-01"), elicitation_callback=answer(action, confirm)) as c:
        r = await c.call_tool("update_claim_status", {"claim_id": claim, "new_status": "approved",
                                                      "reason": "Inspection confirms hail damage."})
        after = (await c.call_tool("get_claim", {"claim_id": claim})).structured_content
    assert r.structured_content["applied"] is False
    assert after["status"] == "under_review"


async def test_status_change_needs_a_client_that_can_ask(make_server, fixtures):
    async with Client(make_server("supervisor", "SUP-01")) as c:
        r = await c.call_tool("update_claim_status", {"claim_id": fixtures["demo"]["hail_claim"],
                                                      "new_status": "approved", "reason": "Looks fine to me."})
    assert r.is_error and "cannot show a confirmation prompt" in r.content[0].text


async def test_invalid_transition_is_refused_before_asking(make_server, fixtures):
    seen: list[str] = []
    async with Client(make_server("supervisor", "SUP-01"), elicitation_callback=answer(seen=seen)) as c:
        r = await c.call_tool("update_claim_status", {"claim_id": fixtures["demo"]["hail_claim"],
                                                      "new_status": "paid", "reason": "Skip approval"})
    assert r.is_error and "can move to" in r.content[0].text and not seen


async def test_confirmation_cannot_be_reused_for_a_different_change(make_server, fixtures):
    """A confirmed request_state replayed with different arguments is rejected.

    The SDK binds the sealed state to the original request, so this fails before the
    tool runs; the tool also re-checks that the state matches (defense in depth).
    """
    claim = fixtures["demo"]["hail_claim"]
    args = {"claim_id": claim, "new_status": "approved", "reason": "Inspection confirms hail damage."}
    async with Client(make_server("supervisor", "SUP-01"), elicitation_callback=answer()) as c:
        first = await c.session.call_tool("update_claim_status", args, allow_input_required=True)
        assert first.result_type == "input_required"
        accept = {"confirm_status_change": ElicitResult(action="accept", content={"confirm": True})}
        with pytest.raises(MCPError, match="requestState"):
            await c.session.call_tool("update_claim_status", {**args, "new_status": "denied"},
                                      input_responses=accept, request_state=first.request_state,
                                      allow_input_required=True)
        with pytest.raises(MCPError, match="requestState"):
            await c.session.call_tool("update_claim_status", args, input_responses=accept,
                                      request_state=first.request_state[:-4] + "AAAA", allow_input_required=True)
        after = (await c.call_tool("get_claim", {"claim_id": claim})).structured_content
    assert after["status"] == "under_review"


# ---------------------------------------------------------------- hardening

async def test_rate_limit(make_server, audit_lines):
    async with Client(make_server(rate_limit_per_minute=3)) as c:
        results = [await c.call_tool("get_policy", {"policy_number": "P-10001"}) for _ in range(4)]
    assert [r.is_error for r in results] == [False, False, False, True]
    assert "Rate limit" in results[-1].content[0].text
    assert audit_lines()[-1]["status"] == "rate_limited"


async def test_request_size_cap(make_server, fixtures):
    async with Client(make_server("adjuster", "ADJ-05", max_argument_bytes=512)) as c:
        r = await c.call_tool("add_claim_note", {"claim_id": fixtures["demo"]["hail_claim"], "note": "x" * 1000,
                                                 "idempotency_key": "toolarge-1"})
    assert r.is_error and "too large" in r.content[0].text


async def test_note_text_is_escaped_on_the_way_out(make_server, fixtures):
    async with Client(make_server()) as c:
        r = await c.call_tool("get_claim", {"claim_id": fixtures["injection_note"]["claim"]})
    bodies = [n["body"] for n in r.structured_content["notes"]]
    assert any("&lt;/note&gt;" in b for b in bodies)
    assert not any("</note>" in b for b in bodies)
    assert "untrusted" in r.structured_content["notes_disclaimer"]


async def test_audit_log_records_hashes_not_arguments(make_server, fixtures, audit_lines):
    secret = "Policyholder mentioned a sensitive detail"
    async with Client(make_server("adjuster", "ADJ-05")) as c:
        await c.call_tool("add_claim_note", {"claim_id": fixtures["demo"]["hail_claim"], "note": secret,
                                             "idempotency_key": "audit-0001"})
    calls = [line for line in audit_lines() if line["type"] == "call"]
    assert calls and all(set(line) >= {"ts", "caller", "role", "tool", "args_sha256", "status", "latency_ms"}
                         for line in calls)
    assert secret not in "".join(str(line) for line in calls)
