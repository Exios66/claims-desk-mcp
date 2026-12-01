"""Roles, the minimum role per tool, and the caller identity."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Role = Literal["viewer", "adjuster", "supervisor"]
ROLE_RANK: dict[str, int] = {"viewer": 0, "adjuster": 1, "supervisor": 2}

# Order here is the order tools/list returns them in.
TOOL_MIN_ROLE: dict[str, Role] = {
    "search_policyholders": "viewer",
    "get_policy": "viewer",
    "list_claims": "viewer",
    "get_claim": "viewer",
    "check_coverage": "viewer",
    "add_claim_note": "adjuster",
    "update_claim_status": "supervisor",
    "get_risk_tier": "viewer",
}

# OAuth scopes for the HTTP phase, mapped to roles.
SCOPE_ROLE: dict[str, Role] = {
    "claims.read": "viewer",
    "claims.write": "adjuster",
    "claims.admin": "supervisor",
}


@dataclass(frozen=True)
class Principal:
    """Who is calling. ``user_id`` is an adjuster ID (ADJ-xx) for adjusters, SUP-xx for supervisors."""

    user_id: str
    role: Role

    @property
    def is_adjuster(self) -> bool:
        return self.role == "adjuster"


def can_use(role: str, tool: str) -> bool:
    need = TOOL_MIN_ROLE.get(tool)
    return need is not None and ROLE_RANK[role] >= ROLE_RANK[need]


def allowed_tools(role: str) -> list[str]:
    return [t for t in TOOL_MIN_ROLE if can_use(role, t)]
