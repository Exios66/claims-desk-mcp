"""Summarize an audit log: calls per tool, error and denial rates, latency, writes.

    claims-desk-audit var/audit.jsonl
    claims-desk-audit var/audit.jsonl --json

The audit log is the server's own record (one line per tools/call, plus a line per write with
before and after values), so this works without any tracing backend.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def _pct(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    return s[min(len(s) - 1, int(q * len(s)))]


def summarize(lines: list[dict[str, Any]]) -> dict[str, Any]:
    calls = [line for line in lines if line.get("type") == "call"]
    changes = [line for line in lines if line.get("type") == "change"]
    per_tool: dict[str, dict[str, Any]] = {}
    by_tool: dict[str, list[dict]] = defaultdict(list)
    for c in calls:
        by_tool[c["tool"]].append(c)
    for tool, cs in sorted(by_tool.items()):
        lat = [c["latency_ms"] for c in cs]
        statuses = Counter(c["status"] for c in cs)
        per_tool[tool] = {"calls": len(cs), "statuses": dict(statuses),
                          "error_rate": statuses.get("error", 0) / len(cs),
                          "p50_ms": _pct(lat, 0.5), "p95_ms": _pct(lat, 0.95)}
    denials = Counter(c["role"] for c in calls if c["status"] == "denied")
    return {"calls": len(calls), "callers": len({c["caller"] for c in calls}),
            "statuses": dict(Counter(c["status"] for c in calls)), "denials_by_role": dict(denials),
            "writes": {"total": len(changes), "by_tool": dict(Counter(c["tool"] for c in changes))},
            "tools": per_tool}


def render(s: dict[str, Any]) -> str:
    out = [f"{s['calls']} calls from {s['callers']} caller(s); statuses: "
           + ", ".join(f"{k} {v}" for k, v in sorted(s["statuses"].items())),
           f"denials by role: {s['denials_by_role'] or 'none'}; writes: {s['writes']['total']} "
           f"{s['writes']['by_tool'] or ''}", "",
           f"{'tool':24} {'calls':>6} {'errors':>7} {'p50 ms':>8} {'p95 ms':>8}"]
    for tool, t in s["tools"].items():
        out.append(f"{tool:24} {t['calls']:>6} {100 * t['error_rate']:>6.1f}% {t['p50_ms']:>8.1f} {t['p95_ms']:>8.1f}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="claims-desk-audit", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", type=Path, nargs="?", default=Path("var/audit.jsonl"))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not args.path.exists():
        print(f"no audit log at {args.path}", file=sys.stderr)
        return 1
    lines = [json.loads(line) for line in args.path.read_text().splitlines() if line.strip()]
    s = summarize(lines)
    print(json.dumps(s, indent=2) if args.json else render(s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
