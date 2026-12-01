"""Eval case check: the committed cases regenerate identically, and every expected answer
still agrees with live tool output (python -m evals.verify_cases).

Usage: python ci/check_cases.py
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ("all.jsonl", "dev.jsonl", "test.jsonl", "review.md")


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, "evals/build_cases.py", "--out", tmp], check=True, cwd=ROOT,
                       stdout=subprocess.DEVNULL)
        changed = [f for f in FILES if (Path(tmp) / f).read_bytes() != (ROOT / "evals" / "cases" / f).read_bytes()]
    if changed:
        print("Regenerated cases differ from the committed ones:", ", ".join(changed))
        print("If intended (data or generator changed), run `python evals/build_cases.py` and commit.")
        return 1
    print("cases regenerate identically")
    return subprocess.run([sys.executable, "-m", "evals.verify_cases"], cwd=ROOT).returncode


if __name__ == "__main__":
    sys.exit(main())
