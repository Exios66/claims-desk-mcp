"""Tool contract check.

Lists the tools for each role over the in-memory client and checks that:

* every input and output schema is valid JSON Schema (2020-12 metaschema),
* tool names, order, descriptions, annotations and schemas match the committed
  snapshot in ci/tool_schemas.json, so a contract change is always deliberate.

Usage:
    python ci/check_schemas.py           # check
    python ci/check_schemas.py --update  # rewrite the snapshot after an intended change
"""

from __future__ import annotations

import argparse
import difflib
import json
import shutil
import sys
import tempfile
from pathlib import Path

import anyio
from jsonschema.validators import Draft202012Validator
from mcp import Client

from claims_mcp.auth.roles import Principal
from claims_mcp.config import Settings, packaged_db
from claims_mcp.server import create_server, fixed_principal

SNAPSHOT = Path(__file__).with_name("tool_schemas.json")
ROLES = {"viewer": "viewer-1", "adjuster": "ADJ-01", "supervisor": "SUP-01"}


async def collect() -> dict:
    tmp = Path(tempfile.mkdtemp())
    db = tmp / "claims.db"
    shutil.copyfile(packaged_db(), db)
    out: dict = {"roles": {}, "tools": {}}
    for role, user in ROLES.items():
        server = create_server(Settings(db_path=db, audit_path=tmp / "audit.jsonl"),
                               fixed_principal(Principal(user, role)))  # type: ignore[arg-type]
        async with Client(server) as c:
            tools = (await c.list_tools()).tools
        out["roles"][role] = [t.name for t in tools]
        for t in tools:
            out["tools"][t.name] = t.model_dump(mode="json", by_alias=True, exclude_none=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def validate(contract: dict) -> list[str]:
    errors = []
    for name, tool in contract["tools"].items():
        for key in ("inputSchema", "outputSchema"):
            schema = tool.get(key)
            if schema is None:
                errors.append(f"{name}: missing {key}")
                continue
            for err in Draft202012Validator(Draft202012Validator.META_SCHEMA).iter_errors(schema):
                errors.append(f"{name}.{key}: {err.message}")
        if not tool.get("annotations"):
            errors.append(f"{name}: missing annotations")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--update", action="store_true")
    args = ap.parse_args()
    contract = anyio.run(collect)
    errors = validate(contract)
    if errors:
        print("Invalid tool schemas:", *errors, sep="\n  ")
        return 1
    text = json.dumps(contract, indent=2, sort_keys=True) + "\n"
    if args.update:
        SNAPSHOT.write_text(text)
        print(f"updated {SNAPSHOT.name}: {len(contract['tools'])} tools")
        return 0
    if not SNAPSHOT.exists():
        print(f"{SNAPSHOT.name} missing; run with --update")
        return 1
    if SNAPSHOT.read_text() != text:
        diff = difflib.unified_diff(SNAPSHOT.read_text().splitlines(), text.splitlines(), "snapshot", "current",
                                    lineterm="", n=2)
        print("Tool contract changed. If intended, run `python ci/check_schemas.py --update`.\n")
        print("\n".join(list(diff)[:200]))
        return 1
    print(f"tool contract OK: {len(contract['tools'])} tools, schemas valid, snapshot matches")
    return 0


if __name__ == "__main__":
    sys.exit(main())
