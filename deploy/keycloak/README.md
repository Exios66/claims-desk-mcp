# Local Keycloak for the HTTP transport (Phase 2)

`claims-desk-realm.json` defines a realm for local development only. Its passwords are public and
marked `-dev-only`; never reuse this realm anywhere reachable.

| Piece | Value |
|---|---|
| Realm / issuer | `claims-desk` / `http://localhost:8080/realms/claims-desk` |
| Resource (audience) | `http://localhost:8000/mcp` |
| Scopes | `claims.read`, `claims.write`, `claims.admin` (optional client scopes) |
| Realm roles | `claims-viewer` < `claims-adjuster` < `claims-supervisor` (composites) |
| Users | `viewer-1`, `adj-05`, `sup-01` (password: the username plus `-dev-only`) |
| Client | `claims-desk-cli`: public, authorization code + PKCE (S256); password grant enabled for local testing only |

The server gives each request the highest role backed by **both** a granted scope and a realm role
the user holds. Users `adj-05` and `sup-01` map to the claims-desk IDs `ADJ-05` and `SUP-01`.

## Run it

With Docker:

```bash
docker compose -f deploy/compose.yaml up -d keycloak
```

Without Docker (Java 21), from an unpacked
[Keycloak 26.8.2](https://repo1.maven.org/maven2/org/keycloak/keycloak-quarkus-dist/26.8.2/) distribution:

```bash
mkdir -p data/import && cp /path/to/claims-desk-mcp/deploy/keycloak/claims-desk-realm.json data/import/
```

```bash
KC_BOOTSTRAP_ADMIN_USERNAME=admin KC_BOOTSTRAP_ADMIN_PASSWORD=admin-dev-only bin/kc.sh start-dev --http-port 8080 --import-realm
```

Then start the MCP server over HTTP:

```bash
CLAIMS_OAUTH_ISSUER=http://localhost:8080/realms/claims-desk claims-desk-mcp --transport http --port 8000
```

## Check it

```bash
python ci/check_oauth.py
```

It starts its own server on port 8000 (stop any other first) and runs 15 checks with real tokens: 401
without a token, the protected resource metadata, each role's tool list, scope-versus-role escalation,
a tampered token, a token for another audience, a note and a confirmed status change over HTTP, and
that a confirmation started by one user can't be finished with another user's token. All 15 passed
against Keycloak 26.8.2 on 2026-12-01.

## Connecting a real MCP client

Clients that support MCP authorization discover the issuer from the server's 401 and run the
authorization code flow with PKCE. This realm doesn't enable dynamic client registration or client
ID metadata documents, so the client has to be configured with the `claims-desk-cli` client ID.
Allowing either is a Keycloak policy decision (trusted hosts for anonymous registration), left out of
this local setup.
