"""The four experiments, as data, with a cost estimate before anything runs.

  1-models        each model on the held-out test split, baseline settings
  2-descriptions  full tool descriptions vs one-liners, same tools
  3-toolbox       8 tools vs 25 (17 decoys)
  4-results       structured JSON tool results vs prose

Each arm is one `evals.run` configuration. Arms that share settings (every experiment's baseline is
experiment 1's run for that model) run once and are reused, and any arm already in results/ with
the same settings and case file is reused rather than re-run.

  python -m evals.experiments                 # dry run: plan and estimated cost, spends nothing
  python -m evals.experiments --run --max-cost 40
  python -m evals.experiments --run --only 1-models --models claude-haiku-5-5

The estimate uses measured tokens per episode from earlier runs of the same model when there are
any, else a token count of the prompt and tool definitions with assumed turns and output (marked
"heuristic", ±50%).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from agent.prices import PRICES, cost_usd  # noqa: E402

CLAUDE = ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"]
ABLATION_MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5"]  # Opus only in experiment 1, to keep spend down
RESULTS = ROOT / "results"


@dataclass(frozen=True)
class Arm:
    model: str
    backend: str = "anthropic"
    descriptions: str = "full"
    decoys: bool = False
    result_format: str = "json"
    split: str = "test"
    runs: int = 3
    effort: str = "medium"

    @property
    def key(self) -> tuple:
        return (self.model, self.backend, self.descriptions, self.decoys, self.result_format, self.split, self.runs,
                self.effort if self.backend == "anthropic" else None)

    @property
    def label(self) -> str:
        bits = [self.descriptions, "25 tools" if self.decoys else "8 tools", self.result_format]
        return f"{self.model} ({', '.join(bits)})"


@dataclass
class Experiment:
    name: str
    question: str
    arms: list[Arm] = field(default_factory=list)


def plan(models: list[str], open_weight: str | None, runs: int, split: str) -> list[Experiment]:
    exps = [
        Experiment("1-models", "How do models compare on every metric?"),
        Experiment("2-descriptions", "Do full tool descriptions beat one-liners on held-out cases?"),
        Experiment("3-toolbox", "How much does tool selection degrade from 8 to 25 tools?"),
        Experiment("4-results", "Do structured results improve multi-step success over prose?"),
    ]
    first = [m for m in models]
    for m in first:
        exps[0].arms.append(Arm(m, runs=runs, split=split))
    if open_weight:
        exps[0].arms.append(Arm(open_weight, backend="openai", runs=runs, split=split))
    for m in [m for m in models if m in ABLATION_MODELS] or models[:1]:
        base = Arm(m, runs=runs, split=split)
        exps[1].arms += [base, Arm(m, descriptions="terse", runs=runs, split=split)]
        exps[2].arms += [base, Arm(m, decoys=True, runs=runs, split=split)]
        exps[3].arms += [base, Arm(m, result_format="text", runs=runs, split=split)]
    return exps


# ---------------------------------------------------------------- existing results


def cases_sha(split: str) -> str:
    return hashlib.sha256((ROOT / "evals" / "cases" / f"{split}.jsonl").read_bytes()).hexdigest()


def existing_runs() -> list[tuple[Path, dict]]:
    out = []
    for cfg in sorted(RESULTS.glob("*/config.json")):
        try:
            c = json.loads(cfg.read_text())
        except json.JSONDecodeError:
            continue
        if (cfg.parent / "summary.json").exists():
            out.append((cfg.parent, c))
    return out


def find_existing(arm: Arm, runs: list[tuple[Path, dict]]) -> Path | None:
    sha = cases_sha(arm.split)
    for path, c in reversed(runs):
        key = (c.get("model"), c.get("backend"), c.get("descriptions"), bool(c.get("decoys")),
               c.get("result_format"), c.get("split"), c.get("runs"),
               c.get("effort") if c.get("backend") == "anthropic" else None)
        if key == arm.key and c.get("cases_sha256") == sha and c.get("n_cases") and not c.get("limited"):
            return path
    return None


def measured_usage(model: str, runs: list[tuple[Path, dict]]) -> dict[str, float] | None:
    """Mean tokens per episode across earlier runs of this model."""
    totals: dict[str, float] = {}
    n = 0
    for path, c in runs:
        if c.get("model") != model:
            continue
        for line in (path / "episodes.jsonl").read_text().splitlines():
            u = json.loads(line).get("usage") or {}
            for k, v in u.items():
                totals[k] = totals.get(k, 0) + v
            n += 1
    return {k: v / n for k, v in totals.items()} if n else None


# ---------------------------------------------------------------- heuristic estimate


def prompt_tokens(decoys: bool, descriptions: str) -> int:
    """Approximate tokens in the system prompt plus tool definitions (about 3.6 characters per token)."""
    import anyio
    from mcp import Client

    from agent.harness import SYSTEM_PROMPT
    from claims_mcp.auth.roles import Principal
    from claims_mcp.config import Settings, packaged_db
    from claims_mcp.server import create_server, fixed_principal

    async def size() -> int:
        settings = Settings(db_path=packaged_db(), audit_path=None, decoys=decoys,  # type: ignore[arg-type]
                            descriptions=descriptions)
        server = create_server(settings, fixed_principal(Principal("SUP-01", "supervisor")))
        async with Client(server) as c:
            tools = (await c.list_tools()).tools
            spec = json.dumps([{"name": t.name, "description": t.description, "input_schema": t.input_schema}
                               for t in tools])
            return len(spec) + len(SYSTEM_PROMPT) + len(c.instructions or "")

    return int(anyio.run(size) / 3.6)


def heuristic_usage(arm: Arm, cases: list[dict]) -> dict[str, float]:
    base = prompt_tokens(arm.decoys, arm.descriptions)
    per_ep: dict[str, float] = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0}
    for c in cases:
        turns = 1 + len(c["oracle_calls"])  # roughly one model call per tool call, plus the answer
        result_tokens = 350 if arm.result_format == "json" else 300
        out = 450  # thinking + text + tool call per turn, at medium effort
        for t in range(turns):
            history = 60 + t * (result_tokens + out)
            per_ep["cache_write_tokens" if t == 0 else "cache_read_tokens"] += base
            per_ep["input_tokens"] += history
            per_ep["output_tokens"] += out
    return {k: v / len(cases) for k, v in per_ep.items()}


def estimate(arm: Arm, runs: list[tuple[Path, dict]]) -> tuple[float | None, str]:
    cases = [json.loads(line) for line in (ROOT / "evals" / "cases" / f"{arm.split}.jsonl").read_text().splitlines()]
    episodes = len(cases) * arm.runs
    if arm.backend != "anthropic":
        return None, "GPU time on Modal (see report)"
    u = measured_usage(arm.model, runs)
    basis = "measured"
    if u is None:
        u = heuristic_usage(arm, cases)
        basis = "heuristic ±50%"
    per = cost_usd(arm.model, int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0)),
                   int(u.get("cache_read_tokens", 0)), int(u.get("cache_write_tokens", 0))) or 0.0
    return per * episodes, basis


# ---------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", default=",".join(CLAUDE))
    ap.add_argument("--open-weight", help="served model name for the open-weight arm, e.g. qwen3-8b")
    ap.add_argument("--base-url", help="OpenAI-compatible base URL for --open-weight")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--split", default="test", choices=["dev", "test", "all"])
    ap.add_argument("--only", help="comma-separated experiment names")
    ap.add_argument("--run", action="store_true", help="actually run (spends money); default is a dry run")
    ap.add_argument("--max-cost", type=float, default=None, help="stop before an arm that would exceed this total")
    ap.add_argument("--concurrency", type=int, default=8)
    args = ap.parse_args()
    for m in args.models.split(","):
        if m not in PRICES:
            ap.error(f"unknown model {m}; known: {', '.join(PRICES)}")
    exps = plan(args.models.split(","), args.open_weight, args.runs, args.split)
    if args.only:
        exps = [e for e in exps if e.name in set(args.only.split(","))]

    runs = existing_runs()
    unique: dict[tuple, Arm] = {}
    for e in exps:
        for a in e.arms:
            unique.setdefault(a.key, a)
    rows, total = [], 0.0
    for a in unique.values():
        have = find_existing(a, runs)
        cost, basis = (0.0, f"reuse {have.name}") if have else estimate(a, runs)
        total += cost or 0.0
        rows.append((a, have, cost, basis))

    print(f"{'arm':58} {'episodes':>9} {'est. cost':>11}  basis")
    for a, _have, cost, basis in rows:
        n = sum(1 for _ in (ROOT / "evals" / "cases" / f"{a.split}.jsonl").open()) * a.runs
        cost_s = "n/a" if cost is None else f"${cost:,.2f}"
        print(f"{a.label:58} {n:>9} {cost_s:>11}  {basis}")
    print(f"{'total (new runs only)':58} {'':>9} {'$' + format(total, ',.2f'):>11}")
    for e in exps:
        print(f"  {e.name}: {e.question} ({len(e.arms)} arms)")
    if not args.run:
        print("\nDry run: nothing was spent. Add --run (and --max-cost) to run the new arms.")
        return

    from evals.run import main_async

    spent = 0.0
    index_path = RESULTS / "experiments.json"
    index: dict[str, Any] = json.loads(index_path.read_text()) if index_path.exists() else {}
    done: dict[tuple, Path] = {a.key: have for a, have, _, _ in rows if have}
    for a, have, cost, _ in rows:
        if have:
            continue
        if args.max_cost is not None and spent + (cost or 0) > args.max_cost:
            print(f"stopping before {a.label}: estimated ${cost:.2f} would pass --max-cost ${args.max_cost:.2f}")
            break
        ns = argparse.Namespace(
            backend=a.backend, model=a.model, base_url=args.base_url, split=a.split, runs=a.runs,
            concurrency=args.concurrency, effort=a.effort, strict=False, descriptions=a.descriptions,
            result_format=a.result_format, max_turns=15, decoys=a.decoys, cases=None, slice=None, limit=None,
            tag="", out=None,
            max_cost=None if args.max_cost is None else max(0.0, args.max_cost - spent))
        out = asyncio.run(main_async(ns))
        done[a.key] = out
        summary = json.loads((out / "summary.json").read_text())
        spent += (summary.get("cost") or {}).get("total_usd", 0.0)
    for e in exps:
        index[e.name] = {"question": e.question, "arms": [
            {"label": a.label, "model": a.model, "descriptions": a.descriptions, "decoys": a.decoys,
             "result_format": a.result_format, "results": done[a.key].name if a.key in done else None}
            for a in e.arms]}
    index_path.write_text(json.dumps(index, indent=2) + "\n")
    print(f"spent ${spent:.2f}; index: {index_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
