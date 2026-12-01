"""Data reproducibility check.

Rebuilds the database from the committed staging CSVs (the SynthETIC outputs)
into a scratch folder and checks its contents match the committed
data/claims.db and data/fixtures.json, ignoring the build timestamp. This
needs the ``data`` extra (insurance-datasets, faker, pandas, numpy) but not R.

Usage:
    python ci/check_data.py
    python ci/check_data.py --digest data/claims.db   # print one database's content digest
"""

from __future__ import annotations

import argparse
import hashlib
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOLATILE_META = {"built_at"}


def digest(db: Path) -> dict[str, str]:
    """sha256 per table over rows in primary-key order."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    out = {}
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    for t in tables:
        h = hashlib.sha256()
        for row in con.execute(f'SELECT * FROM "{t}" ORDER BY 1, 2'):
            if t == "meta" and row[0] in VOLATILE_META:
                continue
            h.update(repr(tuple(row)).encode())
        out[t] = h.hexdigest()[:16]
    con.close()
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--digest", type=Path)
    args = ap.parse_args()
    if args.digest:
        for t, h in digest(args.digest).items():
            print(f"{t:24s} {h}")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, str(ROOT / "data" / "build.py"), "db", "--out", tmp], check=True,
                       cwd=ROOT, stdout=subprocess.DEVNULL)
        committed, rebuilt = digest(ROOT / "data" / "claims.db"), digest(Path(tmp) / "claims.db")
        same_fixtures = (Path(tmp) / "fixtures.json").read_text() == (ROOT / "data" / "fixtures.json").read_text()
    bad = [t for t in committed if committed[t] != rebuilt.get(t)]
    if bad or not same_fixtures:
        print("Rebuilt data differs from the committed data:")
        for t in bad:
            print(f"  table {t}: committed {committed[t]} rebuilt {rebuilt.get(t)}")
        if not same_fixtures:
            print("  data/fixtures.json differs")
        print("If the change is intended, run `python data/build.py db` and commit the result.")
        return 1
    print(f"data reproducible: {len(committed)} tables match the committed database")
    return 0


if __name__ == "__main__":
    sys.exit(main())
