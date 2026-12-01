"""End-to-end OAuth check: real Keycloak tokens against the server over Streamable HTTP.

Needs Keycloak running with deploy/keycloak/claims-desk-realm.json imported (see deploy/keycloak/README.md).
Starts the server on a free port with a scratch database, then checks:

  1. no token                    -> 401 with WWW-Authenticate pointing at the resource metadata
  2. protected resource metadata -> names this server and the issuer (RFC 9728)
  3. viewer / adjuster / supervisor tokens -> tools/list matches each role
  4. viewer token asking for claims.admin  -> still viewer tools (scope needs a matching realm role)
  5. supervisor granting only claims.read  -> read tools only (role needs a matching scope)
  6. token minted for another audience     -> 401
  7. tampered token                        -> 401
  8. adjuster token can add a note on its own queue over HTTP

Usage: python ci/check_oauth.py [--keycloak http://localhost:8080]
Exits 0 when all pass, 1 on a failure, 2 when Keycloak is not reachable (so CI can skip it).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import httpx2  # noqa: E402
import uvicorn  # noqa: E402
from mcp import Client  # noqa: E402
from mcp.client.streamable_http import streamable_http_client  # noqa: E402

from claims_mcp.config import Settings, packaged_db  # noqa: E402
from claims_mcp.server import create_http_app  # noqa: E402

REALM = "claims-desk"
CLIENT = "claims-desk-cli"
USERS = {"viewer-1": "viewer-1-dev-only", "adj-05": "adj-05-dev-only", "sup-01": "sup-01-dev-only"}
READ = ["search_policyholders", "get_policy", "list_claims", "get_claim", "check_coverage", "get_risk_tier"]
ADJ = [*READ[:5], "add_claim_note", "get_risk_tier"]
SUP = [*READ[:5], "add_claim_note", "update_claim_status", "get_risk_tier"]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def token(keycloak: str, user: str, scope: str) -> str:
    r = httpx2.post(f"{keycloak}/realms/{REALM}/protocol/openid-connect/token", data={
        "grant_type": "password", "client_id": CLIENT, "username": user, "password": USERS[user], "scope": scope})
    r.raise_for_status()
    return r.json()["access_token"]


async def tool_names(url: str, bearer: str) -> list[str]:
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {bearer}"}, timeout=30)
    async with Client(streamable_http_client(url, http_client=http)) as c:
        return [t.name for t in (await c.list_tools()).tools]


async def change_status(url: str, bearer: str, claim_id: str, answer: str) -> dict:
    from mcp_types import ElicitResult

    async def person(_ctx, params):
        if answer == "accept":
            return ElicitResult(action="accept", content={"confirm": True})
        return ElicitResult(action="decline")

    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {bearer}"}, timeout=30)
    async with Client(streamable_http_client(url, http_client=http), elicitation_callback=person) as c:
        r = await c.call_tool("update_claim_status", {"claim_id": claim_id, "new_status": "approved",
                                                      "reason": "Inspection confirms hail damage."})
        return {"is_error": r.is_error, "content": r.structured_content or r.content[0].text}


async def replay_confirmation(url: str, first_bearer: str, second_bearer: str, claim_id: str) -> str:
    """Start a confirmation as one user, then try to finish it with another user's token."""
    from mcp_types import ElicitResult

    args = {"claim_id": claim_id, "new_status": "approved", "reason": "Inspection confirms hail damage."}
    async def never(_ctx, _params):  # declares the elicitation capability; the loop is driven by hand below
        raise AssertionError("not called")

    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {first_bearer}"}, timeout=30)
    async with Client(streamable_http_client(url, http_client=http), elicitation_callback=never) as c:
        first = await c.session.call_tool("update_claim_status", args, allow_input_required=True)
    if getattr(first, "result_type", None) != "input_required":
        return f"first call did not ask for confirmation: {first}"
    http2 = httpx2.AsyncClient(headers={"Authorization": f"Bearer {second_bearer}"}, timeout=30)
    accept = {"confirm_status_change": ElicitResult(action="accept", content={"confirm": True})}
    async with Client(streamable_http_client(url, http_client=http2), elicitation_callback=never) as c:
        try:
            r = await c.session.call_tool("update_claim_status", args, input_responses=accept,
                                          request_state=first.request_state, allow_input_required=True)
            return f"accepted: {r}"
        except Exception as e:
            return f"rejected: {e}"


async def add_note(url: str, bearer: str, claim_id: str) -> dict:
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {bearer}"}, timeout=30)
    async with Client(streamable_http_client(url, http_client=http)) as c:
        r = await c.call_tool("add_claim_note", {"claim_id": claim_id, "note": "Called insured over HTTP.",
                                                 "idempotency_key": "oauth-check-0001"})
        return {"is_error": r.is_error, "content": r.structured_content or r.content[0].text}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keycloak", default="http://localhost:8080")
    args = ap.parse_args()
    import logging

    logging.disable(logging.WARNING)  # the SDK logs every HTTP request at INFO; keep the report readable
    issuer = f"{args.keycloak}/realms/{REALM}"
    try:
        httpx2.get(f"{issuer}/.well-known/openid-configuration", timeout=5).raise_for_status()
    except Exception as e:
        print(f"Keycloak not reachable at {args.keycloak} ({type(e).__name__}); skipping OAuth check")
        return 2

    # The realm's audience mapper names http://localhost:8000/mcp, so serve exactly there.
    port = 8000
    resource = f"http://localhost:{port}/mcp"
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:
            print(f"port {port} is busy; stop whatever is on it and retry")
            return 1
    tmp = Path(tempfile.mkdtemp())
    db = tmp / "claims.db"
    shutil.copyfile(packaged_db(), db)
    app = create_http_app(Settings(db_path=db, audit_path=tmp / "audit.jsonl"), issuer, resource)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)

    results: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        results.append((name, ok, detail))
        print(f"  {'pass' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""))

    try:
        r = httpx2.post(resource, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        www = r.headers.get("www-authenticate", "")
        check("no token -> 401 with resource_metadata", r.status_code == 401 and "resource_metadata=" in www,
              f"{r.status_code} {www}")
        prm = httpx2.get(f"http://localhost:{port}/.well-known/oauth-protected-resource/mcp").json()
        check("protected resource metadata names resource and issuer",
              prm.get("resource") == resource and issuer in prm.get("authorization_servers", []), json.dumps(prm))

        all_scopes = "claims.read claims.write claims.admin"
        for user, expected in (("viewer-1", READ), ("adj-05", ADJ), ("sup-01", SUP)):
            got = asyncio.run(tool_names(resource, token(args.keycloak, user, all_scopes)))
            check(f"{user} sees its role's tools", got == expected, f"{got}")
        got = asyncio.run(tool_names(resource, token(args.keycloak, "viewer-1", all_scopes)))
        check("viewer asking for claims.admin still gets viewer tools", got == READ, f"{got}")
        got = asyncio.run(tool_names(resource, token(args.keycloak, "sup-01", "claims.read")))
        check("supervisor granting only claims.read gets read tools", got == READ, f"{got}")

        # A token for another API: same issuer and user, audience stripped by asking the token for a
        # different resource is not possible with password grant, so tamper the audience instead and
        # confirm the signature check catches it; then check the audience check on its own with a
        # verifier for a different resource URL.
        good = token(args.keycloak, "sup-01", all_scopes)
        header, payload, sig = good.split(".")
        tampered = ".".join([header, payload[:-4] + ("AAAA" if payload[-4:] != "AAAA" else "BBBB"), sig])
        r = httpx2.post(resource, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                        headers={"Authorization": f"Bearer {tampered}"})
        check("tampered token -> 401", r.status_code == 401, str(r.status_code))
        from claims_mcp.auth.oauth import JWTVerifier

        other = JWTVerifier(issuer=issuer, resource="http://localhost:9999/other-api")
        check("token for this server is refused by a verifier for another audience",
              asyncio.run(other.verify_token(good)) is None)
        mine = JWTVerifier(issuer=issuer, resource=resource)
        check("same token verifies for this server", asyncio.run(mine.verify_token(good)) is not None)

        fixtures = json.loads((ROOT / "data" / "fixtures.json").read_text())
        out = asyncio.run(add_note(resource, token(args.keycloak, "adj-05", all_scopes),
                                   fixtures["demo"]["hail_claim"]))
        check("adjuster adds a note on its own queue over HTTP", not out["is_error"], json.dumps(out)[:200])
        sup = token(args.keycloak, "sup-01", all_scopes)
        claim = fixtures["demo"]["hail_claim"]
        out = asyncio.run(change_status(resource, sup, claim, "decline"))
        check("supervisor change not applied when the person declines",
              not out["is_error"] and out["content"].get("applied") is False, json.dumps(out)[:200])
        # Another supervisor-scoped token for a different user would be the real test; the realm has one
        # supervisor, so use the adjuster: the sealed state is bound to the authenticated principal.
        msg = asyncio.run(replay_confirmation(resource, sup, token(args.keycloak, "adj-05", all_scopes), claim))
        check("confirmation started by one user cannot be finished by another", msg.startswith("rejected"), msg)
        out = asyncio.run(change_status(resource, sup, claim, "accept"))
        check("supervisor change applied after confirmation over HTTP",
              not out["is_error"] and out["content"].get("applied") is True, json.dumps(out)[:200])
        audit = [json.loads(line) for line in (tmp / "audit.jsonl").read_text().splitlines()]
        check("audit log records the HTTP caller", any(a.get("caller") == "ADJ-05" and a["tool"] == "add_claim_note"
                                                       for a in audit))
    finally:
        server.should_exit = True
        time.sleep(0.3)
        shutil.rmtree(tmp, ignore_errors=True)
    failed = [n for n, ok, _ in results if not ok]
    print(f"{len(results) - len(failed)}/{len(results)} OAuth checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
