"""OAuth 2.1 resource-server side for Streamable HTTP (Phase 2).

* ``JWTVerifier`` checks bearer tokens locally: signature against the issuer's JWKS (found through
  OpenID discovery and cached, refreshed on an unknown key ID), issuer, expiry, and audience. The
  audience must be this server's resource URL (RFC 8707 resource indicator / RFC 9068 ``aud``), so a
  token minted for another API is refused.
* ``principal_from_token`` maps a verified token to a caller. The effective role is the highest one
  backed by BOTH a granted scope and a realm role the user holds: a client asking for
  ``claims.admin`` on behalf of a viewer still gets viewer tools, and an admin who granted the
  client only ``claims.read`` gets only read tools.

The MCP SDK serves the protected resource metadata (RFC 9728) and answers 401/403 with
``WWW-Authenticate`` pointing at it; see ``server.create_http_app``.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import jwt
from mcp.server.auth.provider import AccessToken

from claims_mcp.auth.roles import ROLE_RANK, SCOPE_ROLE, Principal

log = logging.getLogger(__name__)

# Realm roles that back each claims-desk role (Keycloak composites expand them in the token).
ROLE_GRANT = {"viewer": "claims-viewer", "adjuster": "claims-adjuster", "supervisor": "claims-supervisor"}
ROLE_SCOPE = {role: scope for scope, role in SCOPE_ROLE.items()}
_USER_ID = re.compile(r"^(adj|sup)-(\d{2})$", re.IGNORECASE)

JsonFetcher = Callable[[str], Awaitable[dict[str, Any]]]


async def _http_get_json(url: str) -> dict[str, Any]:
    import httpx2

    async with httpx2.AsyncClient(timeout=10) as client:
        r = await client.get(url)
        r.raise_for_status()
        return r.json()


@dataclass
class JWTVerifier:
    issuer: str
    resource: str
    algorithms: tuple[str, ...] = ("RS256", "ES256", "PS256")
    leeway_seconds: int = 30
    jwks_refresh_seconds: int = 300
    fetch_json: JsonFetcher = _http_get_json
    jwks_url: str | None = None

    def __post_init__(self) -> None:
        self._keys: dict[str, Any] = {}
        self._fetched_at = 0.0

    async def _jwks_uri(self) -> str:
        if self.jwks_url is None:
            config = await self.fetch_json(self.issuer.rstrip("/") + "/.well-known/openid-configuration")
            if config.get("issuer") != self.issuer:
                raise ValueError(f"discovery issuer {config.get('issuer')!r} does not match {self.issuer!r}")
            self.jwks_url = config["jwks_uri"]
        return self.jwks_url

    async def _refresh(self) -> None:
        doc = await self.fetch_json(await self._jwks_uri())
        keys = {}
        for jwk in doc.get("keys", []):
            if jwk.get("use", "sig") != "sig" or "kid" not in jwk:
                continue
            try:
                keys[jwk["kid"]] = jwt.PyJWK(jwk).key
            except jwt.PyJWKError:
                continue
        self._keys = keys
        self._fetched_at = time.monotonic()

    async def _key(self, kid: str) -> Any:
        stale = time.monotonic() - self._fetched_at > self.jwks_refresh_seconds
        # An unknown kid can mean the issuer rotated keys; refresh then, but not more than every 10 s.
        if stale or (kid not in self._keys and time.monotonic() - self._fetched_at > 10):
            await self._refresh()
        return self._keys.get(kid)

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") not in self.algorithms:
                return None
            key = await self._key(header.get("kid", ""))
            if key is None:
                return None
            claims = jwt.decode(
                token, key, algorithms=list(self.algorithms), audience=self.resource, issuer=self.issuer,
                leeway=self.leeway_seconds, options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except (jwt.PyJWTError, ValueError, KeyError) as e:
            log.info("rejected bearer token: %s", type(e).__name__)
            return None
        except Exception as e:  # discovery or JWKS fetch failed
            log.warning("could not verify bearer token: %s", e)
            return None
        return AccessToken(
            token=token,
            client_id=str(claims.get("azp") or claims.get("client_id") or ""),
            scopes=str(claims.get("scope", "")).split(),
            expires_at=int(claims["exp"]),
            resource=self.resource,  # jwt.decode already required aud to contain it
            subject=str(claims["sub"]),
            claims={k: claims[k] for k in ("iss", "preferred_username", "realm_access") if k in claims},
        )


def principal_from_token(token: AccessToken) -> Principal | None:
    """The caller a verified token represents, or None if it grants no claims-desk role."""
    claims = token.claims or {}
    held = set((claims.get("realm_access") or {}).get("roles", []))
    username = str(claims.get("preferred_username") or token.subject or "")
    m = _USER_ID.match(username)
    user_id = f"{m.group(1).upper()}-{m.group(2)}" if m else username
    for role in sorted(ROLE_GRANT, key=lambda r: ROLE_RANK[r], reverse=True):
        if ROLE_SCOPE[role] in token.scopes and ROLE_GRANT[role] in held:
            # Writes are tied to an adjuster or supervisor ID; without one, fall back to reading.
            if role == "adjuster" and not user_id.startswith("ADJ-"):
                continue
            if role == "supervisor" and not user_id.startswith("SUP-"):
                continue
            return Principal(user_id=user_id or "unknown", role=role)  # type: ignore[arg-type]
    return None
