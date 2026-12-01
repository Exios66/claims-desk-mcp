"""Shared argument types, dependencies and helpers for the tools."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Annotated, Literal

from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import Field

from claims_mcp.audit import AuditLog
from claims_mcp.auth.roles import Principal
from claims_mcp.config import Settings
from claims_mcp.db.store import Store
from claims_mcp.guard import current_principal

PolicyNumber = Annotated[str, Field(pattern=r"^P-\d{5}$", description="Policy number, e.g. P-10422.")]
ClaimId = Annotated[str, Field(pattern=r"^CLM-\d{4}-\d{6}$", description="Claim ID, e.g. CLM-2026-000123.")]
IsoDate = Annotated[date, Field(description="Calendar date in ISO format, YYYY-MM-DD.")]
LossType = Literal["auto_collision", "hail", "water_damage", "theft", "liability"]
ClaimStatus = Literal["open", "under_review", "approved", "denied", "paid", "closed"]

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True,
                            open_world_hint=False)


@dataclass
class Deps:
    store: Store
    audit: AuditLog
    settings: Settings


def principal() -> Principal:
    try:
        return current_principal.get()
    except LookupError:  # pragma: no cover - the guard always sets it
        raise ToolError("No caller identity on this request.") from None


def queue_scope(p: Principal) -> str | None:
    """Adjusters only see claims assigned to them; viewers and supervisors see all."""
    return p.user_id if p.is_adjuster else None


def pick(descriptions: str, full: str, terse: str) -> str:
    return terse if descriptions == "terse" else full
