"""stdio identity: the role and user come from the environment, as the MCP spec suggests for stdio."""

from __future__ import annotations

import os
import re

from claims_mcp.auth.roles import ROLE_RANK, Principal

_USER_PATTERNS = {
    "viewer": re.compile(r"^[A-Za-z0-9._-]{1,64}$"),
    "adjuster": re.compile(r"^ADJ-\d{2}$"),
    "supervisor": re.compile(r"^SUP-\d{2}$"),
}


class IdentityError(ValueError):
    pass


def principal_from_env(env: dict[str, str] | None = None) -> Principal:
    env = dict(os.environ) if env is None else env
    role = env.get("CLAIMS_ROLE", "viewer").strip().lower()
    if role not in ROLE_RANK:
        raise IdentityError(f"CLAIMS_ROLE must be one of {sorted(ROLE_RANK)}, got {role!r}")
    user = env.get("CLAIMS_USER", "viewer" if role == "viewer" else "").strip()
    if not _USER_PATTERNS[role].match(user):
        hint = {"viewer": "any short ID", "adjuster": "an adjuster ID like ADJ-05",
                "supervisor": "a supervisor ID like SUP-01"}[role]
        raise IdentityError(f"CLAIMS_USER for role {role} must be {hint}, got {user!r}")
    return Principal(user_id=user, role=role)  # type: ignore[arg-type]
