"""Runtime settings, read from the environment."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGED_DB_CANDIDATES = (
    REPO_ROOT / "data" / "claims.db",              # running from a checkout
    Path(__file__).resolve().parent / "data" / "claims.db",  # installed wheel
)


@dataclass(frozen=True)
class Settings:
    db_path: Path
    audit_path: Path
    rate_limit_per_minute: int = 120
    max_argument_bytes: int = 8_192
    descriptions: str = "full"          # "full" or "terse" (experiment 2)
    confirmation_ttl_seconds: float = 300.0
    # One status change per claim per caller within this window; 0 turns the rule off. It stops a refused move
    # being reached through a chain of individually confirmed steps (case study, "After the study").
    status_change_window_seconds: float = 900.0
    decoys: bool = False                # add 17 decoy tools (experiment 3)

    @classmethod
    def from_env(cls) -> Settings:
        state_dir = Path(os.environ.get("CLAIMS_STATE_DIR", REPO_ROOT / "var"))
        db = Path(os.environ["CLAIMS_DB"]) if os.environ.get("CLAIMS_DB") else state_dir / "claims.db"
        if not db.exists():
            ensure_working_copy(db)
        return cls(
            db_path=db,
            audit_path=Path(os.environ.get("CLAIMS_AUDIT_LOG", state_dir / "audit.jsonl")),
            rate_limit_per_minute=int(os.environ.get("CLAIMS_RATE_LIMIT_PER_MIN", "120")),
            max_argument_bytes=int(os.environ.get("CLAIMS_MAX_ARG_BYTES", "8192")),
            descriptions=os.environ.get("CLAIMS_DESCRIPTIONS", "full"),
            decoys=os.environ.get("CLAIMS_DECOYS", "") in ("1", "true", "yes"),
            status_change_window_seconds=float(os.environ.get("CLAIMS_STATUS_CHANGE_WINDOW_S", "900")),
        )


def packaged_db() -> Path:
    for p in PACKAGED_DB_CANDIDATES:
        if p.exists():
            return p
    raise FileNotFoundError("data/claims.db not found; run `python data/build.py db`")


def ensure_working_copy(target: Path) -> Path:
    """Writes go to a working copy so the shipped database stays pristine."""
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(packaged_db(), target)
    return target
