"""OAuth resource-server checks with locally minted tokens (no Keycloak needed).

ci/check_oauth.py runs the same ideas end to end against a real Keycloak.
"""

from __future__ import annotations

import shutil
import socket
import threading
import time
from pathlib import Path

import httpx2
import jwt
import pytest
import uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from claims_mcp.auth.oauth import JWTVerifier, principal_from_token
from claims_mcp.config import Settings, packaged_db
from claims_mcp.server import create_http_app

pytestmark = pytest.mark.anyio
ISSUER = "http://issuer.test/realms/claims-desk"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
JWK = {**jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key(), as_dict=True), "kid": "k1", "use": "sig", "alg": "RS256"}


async def fetch(url: str) -> dict:
    if url.endswith("/.well-known/openid-configuration"):
        return {"issuer": ISSUER, "jwks_uri": f"{ISSUER}/certs"}
    return {"keys": [JWK]}


def mint(
    resource: str,
    *,
    user: str = "adj-05",
    roles=("claims-adjuster", "claims-viewer"),
    scope: str = "claims.read claims.write",
    key=KEY,
    kid: str = "k1",
    iss: str = ISSUER,
    exp_in: int = 300,
    aud: str | None = None,
) -> str:
    now = int(time.time())
    claims = {
        "iss": iss,
        "sub": f"sub-{user}",
        "aud": aud or resource,
        "azp": "claims-desk-cli",
        "iat": now,
        "exp": now + exp_in,
        "scope": scope,
        "preferred_username": user,
        "realm_access": {"roles": list(roles)},
    }
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})


RESOURCE = "http://localhost:8000/mcp"


@pytest.fixture
def verifier() -> JWTVerifier:
    return JWTVerifier(issuer=ISSUER, resource=RESOURCE, fetch_json=fetch)


async def test_valid_token(verifier):
    tok = await verifier.verify_token(mint(RESOURCE))
    assert tok is not None and tok.resource == RESOURCE and "claims.write" in tok.scopes and tok.subject == "sub-adj-05"


@pytest.mark.parametrize(
    "bad",
    [
        {"aud": "http://localhost:9999/other"},
        {"iss": "http://evil.test/realms/claims-desk"},
        {"exp_in": -120},
        {"key": OTHER_KEY},
        {"kid": "unknown"},
    ],
)
async def test_rejected_tokens(verifier, bad):
    assert await verifier.verify_token(mint(RESOURCE, **bad)) is None


async def test_unsigned_token_rejected(verifier):
    none_token = jwt.encode(
        {"iss": ISSUER, "aud": RESOURCE, "sub": "x", "iat": int(time.time()), "exp": int(time.time()) + 60},
        key=None,
        algorithm="none",
    )
    assert await verifier.verify_token(none_token) is None


async def test_discovery_issuer_mismatch_is_refused():
    async def lying(url: str) -> dict:
        return {"issuer": "http://elsewhere.test", "jwks_uri": "http://elsewhere.test/certs"}

    v = JWTVerifier(issuer=ISSUER, resource=RESOURCE, fetch_json=lying)
    assert await v.verify_token(mint(RESOURCE)) is None


@pytest.mark.parametrize(
    "user,roles,scope,expected",
    [
        ("viewer-1", ["claims-viewer"], "claims.read claims.write claims.admin", ("viewer-1", "viewer")),
        ("adj-05", ["claims-adjuster", "claims-viewer"], "claims.read claims.write", ("ADJ-05", "adjuster")),
        ("adj-05", ["claims-adjuster", "claims-viewer"], "claims.read", ("ADJ-05", "viewer")),
        (
            "sup-01",
            ["claims-supervisor", "claims-adjuster", "claims-viewer"],
            "claims.read claims.write claims.admin",
            ("SUP-01", "supervisor"),
        ),
        ("sup-01", ["claims-supervisor", "claims-adjuster", "claims-viewer"], "claims.read", ("SUP-01", "viewer")),
        ("someone", ["claims-adjuster", "claims-viewer"], "claims.read claims.write", ("someone", "viewer")),
        ("nobody", [], "claims.read", None),
    ],
)
async def test_role_needs_scope_and_realm_role(verifier, user, roles, scope, expected):
    tok = await verifier.verify_token(mint(RESOURCE, user=user, roles=roles, scope=scope))
    p = principal_from_token(tok)
    assert (None if p is None else (p.user_id, p.role)) == expected


# ---------------------------------------------------------------- over HTTP, in process


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def http_server(tmp_path: Path):
    port = _free_port()
    resource = f"http://localhost:{port}/mcp"
    db = tmp_path / "claims.db"
    shutil.copyfile(packaged_db(), db)
    app = create_http_app(
        Settings(db_path=db, audit_path=tmp_path / "audit.jsonl"),
        ISSUER,
        resource,
        verifier=JWTVerifier(issuer=ISSUER, resource=resource, fetch_json=fetch),
    )
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.025)
    yield resource
    server.should_exit = True
    thread.join(timeout=5)


async def test_http_requires_token_and_publishes_metadata(http_server):
    async with httpx2.AsyncClient() as c:
        r = await c.post(http_server, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert r.status_code == 401 and "resource_metadata=" in r.headers["www-authenticate"]
        base = http_server.rsplit("/mcp", 1)[0]
        prm = (await c.get(f"{base}/.well-known/oauth-protected-resource/mcp")).json()
    assert prm["resource"] == http_server and ISSUER in prm["authorization_servers"]


@pytest.mark.parametrize(
    "user,roles,scope,n_tools",
    [
        ("viewer-1", ["claims-viewer"], "claims.read claims.write claims.admin", 6),
        ("adj-05", ["claims-adjuster", "claims-viewer"], "claims.read claims.write", 7),
        (
            "sup-01",
            ["claims-supervisor", "claims-adjuster", "claims-viewer"],
            "claims.read claims.write claims.admin",
            8,
        ),
    ],
)
async def test_http_tools_follow_the_token(http_server, user, roles, scope, n_tools):
    http = httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {mint(http_server, user=user, roles=roles, scope=scope)}"}
    )
    async with Client(streamable_http_client(http_server, http_client=http)) as c:
        tools = (await c.list_tools()).tools
    assert len(tools) == n_tools


async def test_http_rejects_token_for_another_resource(http_server):
    async with httpx2.AsyncClient() as c:
        r = await c.post(
            http_server,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Authorization": f"Bearer {mint(http_server, aud='http://localhost:1/other')}"},
        )
    assert r.status_code == 401


async def test_http_missing_read_scope_is_forbidden(http_server):
    async with httpx2.AsyncClient() as c:
        r = await c.post(
            http_server,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Authorization": f"Bearer {mint(http_server, scope='claims.write')}"},
        )
    assert r.status_code == 403 and "insufficient_scope" in r.headers.get("www-authenticate", "")
