from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import BaseModel, Field

from claims_mcp.db.store import Conflict, NotFound
from claims_mcp.sanitize import clean_input, clean_text
from claims_mcp.tools.common import ClaimId, Deps, pick, principal, queue_scope

FULL = (
    "Append a note to a claim's file. Notes cannot be edited or deleted. Pass an idempotency_key that is "
    "unique to this note (for example a random string you generate once): if a call is retried with the same "
    "key and text, the note is not added twice and the original is returned with duplicate=true. Adjusters "
    "can only add notes to claims on their own queue. Requires the adjuster or supervisor role. "
    "Example: {\"claim_id\": \"CLM-2026-000123\", \"note\": \"Called insured; inspection set for Dec 3.\", "
    "\"idempotency_key\": \"note-7f3a9c21\"}."
)
TERSE = "Append a note to a claim (idempotent with a key)."


class NoteResult(BaseModel):
    claim_id: str
    note_id: int
    created_at: str
    author_id: str
    body: str
    duplicate: bool = Field(description="True if this key was already used for this note; nothing new was added.")


def register(mcp: MCPServer, deps: Deps) -> None:
    @mcp.tool(name="add_claim_note", title="Add claim note",
              description=pick(deps.settings.descriptions, FULL, TERSE),
              annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True,
                                          open_world_hint=False))
    def add_claim_note(
        claim_id: ClaimId,
        note: Annotated[str, Field(min_length=1, max_length=2000, description="Note text.")],
        idempotency_key: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{8,64}$",
                                              description="8-64 letters, digits, - or _; unique per note.")],
    ) -> NoteResult:
        p = principal()
        try:
            deps.store.claim(claim_id, adjuster_id=queue_scope(p))
        except NotFound as e:
            raise ToolError(str(e)) from None
        body = clean_input(note)
        if not body:
            raise ToolError("The note is empty.")
        try:
            saved, duplicate = deps.store.add_note(claim_id, p.user_id, body, idempotency_key)
        except Conflict as e:
            raise ToolError(str(e)) from None
        if not duplicate:
            deps.audit.change(caller=p.user_id, role=p.role, tool="add_claim_note", entity=claim_id,
                              before=None, after={"note_id": saved["note_id"], "body": body})
        return NoteResult(claim_id=claim_id, note_id=saved["note_id"], created_at=saved["created_at"],
                          author_id=saved["author_id"], body=clean_text(saved["body"]), duplicate=duplicate)
