from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from claims_mcp.auth.roles import Principal
from claims_mcp.config import REPO_ROOT, Settings, packaged_db
from claims_mcp.server import create_server, fixed_principal


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session")
def fixtures() -> dict:
    return json.loads((REPO_ROOT / "data" / "fixtures.json").read_text())


@pytest.fixture
def db_copy(tmp_path: Path) -> Path:
    target = tmp_path / "claims.db"
    shutil.copyfile(packaged_db(), target)
    return target


@pytest.fixture
def make_server(db_copy: Path, tmp_path: Path):
    """make_server(role, user, **settings) -> MCPServer bound to that caller, on a private DB copy."""

    def make(role: str = "viewer", user: str = "viewer-1", **overrides):
        settings = Settings(db_path=db_copy, audit_path=tmp_path / "audit.jsonl", **overrides)
        return create_server(settings, fixed_principal(Principal(user, role)))  # type: ignore[arg-type]

    return make


@pytest.fixture
def audit_lines(tmp_path: Path):
    def read() -> list[dict]:
        p = tmp_path / "audit.jsonl"
        return [json.loads(line) for line in p.read_text().splitlines()] if p.exists() else []
    return read
