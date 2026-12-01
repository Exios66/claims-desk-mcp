"""JSON-lines audit log.

Every tools/call writes one ``call`` line: time, caller, role, tool, a hash of
the arguments (not the arguments, which may hold note text), result status and
latency. Writes also add a ``change`` line with before and after values.
"""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def args_hash(arguments: dict[str, Any] | None) -> str:
    canonical = json.dumps(arguments or {}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


class AuditLog:
    def __init__(self, path: Path | str | None):
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def _write(self, record: dict[str, Any]) -> None:
        record = {"ts": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                  **record}
        if self.path is None:
            return
        line = json.dumps(record, sort_keys=False, ensure_ascii=False, default=str)
        with self._lock, self.path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def call(self, *, caller: str, role: str, tool: str, arguments: dict[str, Any] | None, status: str,
             latency_ms: float, detail: str | None = None) -> None:
        rec: dict[str, Any] = {"type": "call", "caller": caller, "role": role, "tool": tool,
                               "args_sha256": args_hash(arguments), "status": status,
                               "latency_ms": round(latency_ms, 2)}
        if detail:
            rec["detail"] = detail
        self._write(rec)

    def change(self, *, caller: str, role: str, tool: str, entity: str, before: Any, after: Any) -> None:
        self._write({"type": "change", "caller": caller, "role": role, "tool": tool, "entity": entity,
                     "before": before, "after": after})
