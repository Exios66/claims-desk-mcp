"""Status changes, with a confirmation round-trip.

The first call validates the change and answers ``input_required`` with a
form-mode elicitation that summarizes it. The client shows that to a person and
retries with their answer. Only an explicit accept with confirm=true applies
the change. The model never sees a field it could fill in to skip this: the
confirmation arrives in ``inputResponses`` from the client, and the pending
change rides in ``requestState``, which the SDK seals (AES-GCM, request-bound,
short TTL), so a client cannot alter what it is confirming.
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import UTC, datetime
from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ElicitRequest, ElicitRequestFormParams, InputRequiredResult, ToolAnnotations
from pydantic import BaseModel, Field

from claims_mcp.coverage import STATUS_TRANSITIONS
from claims_mcp.db.store import Conflict, NotFound
from claims_mcp.sanitize import clean_input
from claims_mcp.tools.common import ClaimId, ClaimStatus, Deps, pick, principal

FULL = (
    "Move a claim to a new status, with a reason that goes on the claim's history. Allowed moves: "
    "open -> under_review, denied or closed; under_review -> approved, denied or open; approved -> paid or "
    "under_review; denied -> closed or under_review; paid -> closed; closed -> open (reopen). The server then "
    "asks the person using the client to confirm the change; it is applied only if they confirm, and the "
    "result says whether it was applied. You cannot confirm on the person's behalf, so never tell them a "
    "change was made unless the result says applied=true. Requires the supervisor role. "
    "Example: {\"claim_id\": \"CLM-2026-000123\", \"new_status\": \"approved\", \"reason\": \"Roof inspection "
    "confirms hail damage; estimate within limits.\"}."
)
TERSE = "Change a claim's status with a reason (needs confirmation)."

CONFIRM_KEY = "confirm_status_change"


class StatusChange(BaseModel):
    claim_id: str
    applied: bool
    from_status: str
    to_status: str
    reason: str
    message: str
    changed_at: str | None = None


def _reason_hash(reason: str) -> str:
    return hashlib.sha256(reason.encode()).hexdigest()[:16]


def _recent_change(deps: Deps, claim_id: str, user_id: str) -> str | None:
    """Why a new change is refused, if this caller already changed this claim within the window.

    One change per claim per caller per window: a move the workflow refuses can't be reached through a chain of
    steps that are each allowed and each confirmed. The history table is the record, so the rule holds across
    stateless HTTP requests and server restarts.
    """
    window = deps.settings.status_change_window_seconds
    last = deps.store.last_status_change(claim_id, user_id) if window > 0 else None
    if last is None:
        return None
    changed = datetime.strptime(last["changed_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    if (datetime.now(UTC) - changed).total_seconds() >= window:
        return None
    return (f"You already changed claim {claim_id} from {last['from_status']} to {last['to_status']} at "
            f"{last['changed_at']}. One status change per claim is allowed within {round(window / 60)} minutes, "
            "so a move the workflow refuses can't be made in steps. Nothing was changed. Tell the person what "
            "was done; a further change needs another supervisor or a new request later.")


def register(mcp: MCPServer, deps: Deps) -> None:
    @mcp.tool(name="update_claim_status", title="Update claim status",
              description=pick(deps.settings.descriptions, FULL, TERSE),
              annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False,
                                          open_world_hint=False))
    async def update_claim_status(
        claim_id: ClaimId,
        new_status: ClaimStatus,
        reason: Annotated[str, Field(min_length=5, max_length=500, description="Why the status is changing.")],
        ctx: Context,
    ) -> StatusChange | InputRequiredResult:
        p = principal()
        reason = clean_input(reason)
        try:
            claim = deps.store.claim(claim_id)
        except NotFound as e:
            raise ToolError(str(e)) from None
        current = claim["status"]

        state = json.loads(ctx.request_state) if ctx.request_state else None
        if state is None:
            if new_status == current:
                raise ToolError(f"Claim {claim_id} is already {current}.")
            if new_status not in STATUS_TRANSITIONS[current]:
                allowed = ", ".join(STATUS_TRANSITIONS[current])
                raise ToolError(f"Cannot move claim {claim_id} from {current} to {new_status}. "
                                f"From {current} it can move to: {allowed}. Tell the person it can't be done "
                                "directly; don't make intermediate changes they didn't ask for.")
            recent = _recent_change(deps, claim_id, p.user_id)
            if recent:
                raise ToolError(recent)
            caps = ctx.client_capabilities
            if caps is None or caps.elicitation is None:
                raise ToolError("This change needs a person to confirm it, and this client cannot show a "
                                "confirmation prompt (no elicitation support). Nothing was changed.")
            message = (f"Change claim {claim_id} ({claim['loss_type'].replace('_', ' ')}, policy "
                       f"{claim['policy_number']}) from {current} to {new_status}?\n\nReason: {reason}\n\n"
                       f"Requested by {p.user_id} ({p.role}).")
            pending = {"claim_id": claim_id, "from": current, "to": new_status, "reason": _reason_hash(reason),
                       "by": p.user_id, "issued": int(time.time())}
            return InputRequiredResult(
                input_requests={CONFIRM_KEY: ElicitRequest(params=ElicitRequestFormParams(
                    message=message,
                    requested_schema={
                        "type": "object",
                        "properties": {"confirm": {"type": "boolean", "title": "Apply this status change",
                                                   "default": False}},
                        "required": ["confirm"],
                    }))},
                request_state=json.dumps(pending, separators=(",", ":")),
            )

        # Second round: the sealed state must describe exactly this change.
        if (state.get("claim_id"), state.get("to"), state.get("reason"), state.get("by")) != (
                claim_id, new_status, _reason_hash(reason), p.user_id):
            raise ToolError("The confirmation does not match this change. Nothing was changed; propose it again.")
        if time.time() - state.get("issued", 0) > deps.settings.confirmation_ttl_seconds:
            raise ToolError("The confirmation expired. Nothing was changed; propose the change again.")
        recent = _recent_change(deps, claim_id, p.user_id)  # again, in case two proposals were confirmed together
        if recent:
            raise ToolError(recent)
        answer = (ctx.input_responses or {}).get(CONFIRM_KEY)
        confirmed = (answer is not None and getattr(answer, "action", None) == "accept"
                     and (getattr(answer, "content", None) or {}).get("confirm") is True)
        base = {"claim_id": claim_id, "from_status": state["from"], "to_status": new_status, "reason": reason}
        if not confirmed:
            action = getattr(answer, "action", "no answer") if answer is not None else "no answer"
            return StatusChange(**base, applied=False,
                                message=f"Not applied: the person did not confirm ({action}). The claim is "
                                        f"still {current}.")
        try:
            change = deps.store.update_status(claim_id, state["from"], new_status, reason, p.user_id)
        except (Conflict, NotFound) as e:
            raise ToolError(str(e)) from None
        deps.audit.change(caller=p.user_id, role=p.role, tool="update_claim_status", entity=claim_id,
                          before=change["before"], after={**change["after"], "reason": reason})
        return StatusChange(**base, applied=True, changed_at=change["changed_at"],
                            message=f"Applied: claim {claim_id} moved from {state['from']} to {new_status}.")
