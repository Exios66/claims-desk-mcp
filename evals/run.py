"""Run a model over a case set, then grade it.

Each run writes results/<timestamp>-<model>-<split>/ with:
  config.json     model, settings, git commit, case-file hash, timings
  episodes.jsonl  one line per case and run: transcript, tool calls, answer, DB state, usage, cost
  grades.jsonl, summary.json, summary.md   from evals/grade.py

Examples:
  python -m evals.run --backend oracle --split all                      # self-test, no model, no cost
  python -m evals.run --model claude-haiku-5-5 --split dev --runs 3
  python -m evals.run --backend openai --model qwen3-8b --base-url https://<workspace>--claims-desk-llm-serve.modal.run/v1
  python -m evals.run --backend openrouter --model anthropic/claude-haiku-5.5 --provider anthropic \
      --split all --runs 3 --max-cost 1.75

OpenRouter runs need OPENROUTER_API_KEY and --max-cost. Cost is what OpenRouter reports for each call, so models
outside agent/prices.py are still capped; a run stops if a call's cost can't be known. Models served only through
OpenRouter's Decisions API (ids ending in -decisions) return probabilities, not tool calls, so they are refused.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from agent.backends.openai_compat import OPENROUTER_BASE_URL  # noqa: E402
from agent.harness import HarnessOptions, run_episode  # noqa: E402
from agent.prices import episode_cost  # noqa: E402
from evals.grade import grade_run, summary_markdown  # noqa: E402


def git_commit() -> tuple[str, bool]:
    try:
        sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = bool(
            subprocess.run(
                ["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True
            ).stdout.strip()
        )
        return sha, dirty
    except Exception:
        return "unknown", False


def make_backend(args: argparse.Namespace, case: dict):
    if args.backend == "oracle":
        from agent.backends.oracle import OracleBackend

        return OracleBackend(case)
    if args.backend == "anthropic":
        from agent.backends.anthropic_backend import AnthropicBackend

        return AnthropicBackend(args.model, effort=args.effort or None, strict=args.strict)
    from agent.backends.openai_compat import OpenAICompatBackend

    if args.backend == "openrouter":
        return OpenAICompatBackend(args.model, base_url=OPENROUTER_BASE_URL, reasoning_effort=args.effort or None,
                                   providers=providers(args))
    return OpenAICompatBackend(args.model, base_url=args.base_url)


def providers(args: argparse.Namespace) -> list[str]:
    return [p.strip() for p in (getattr(args, "provider", None) or "").split(",") if p.strip()]


async def main_async(args: argparse.Namespace) -> Path:
    cases_file = ROOT / "evals" / "cases" / f"{args.split}.jsonl"
    cases = [json.loads(line) for line in cases_file.read_text().splitlines()]
    if args.cases:
        wanted = set(args.cases.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    if args.slice:
        cases = [c for c in cases if c["slice"] in set(args.slice.split(","))]
    if args.limit:
        cases = cases[: args.limit]

    model = "oracle" if args.backend == "oracle" else args.model
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = (
        Path(args.out) if args.out else ROOT / "results" / f"{stamp}-{model}-{args.split}{args.tag and '-' + args.tag}"
    )
    out.mkdir(parents=True, exist_ok=True)
    sha, dirty = git_commit()
    opts = HarnessOptions(max_turns=args.max_turns, descriptions=args.descriptions, result_format=args.result_format,
                          decoys=args.decoys)
    config = {
        "model": model,
        "backend": args.backend,
        "split": args.split,
        "runs": args.runs,
        "n_cases": len(cases),
        "effort": args.effort if args.backend in ("anthropic", "openrouter") else None,
        "providers": providers(args) if args.backend == "openrouter" else None,
        "strict": args.strict,
        "descriptions": args.descriptions,
        "decoys": args.decoys,
        "limited": bool(args.cases or args.slice or args.limit),
        "result_format": args.result_format,
        "max_turns": args.max_turns,
        "base_url": {"openai": args.base_url, "openrouter": OPENROUTER_BASE_URL}.get(args.backend),
        "concurrency": args.concurrency,
        "cases_file": str(cases_file),
        "cases_sha256": hashlib.sha256(cases_file.read_bytes()).hexdigest(),
        "git_commit": sha + ("-dirty" if dirty else ""),
        "started_at": stamp,
        "tag": args.tag,
    }
    (out / "config.json").write_text(json.dumps(config, indent=2) + "\n")

    sem = asyncio.Semaphore(args.concurrency)
    lock = asyncio.Lock()
    done = 0
    total = len(cases) * args.runs
    t0 = time.perf_counter()
    spent = 0.0
    stopped = False
    stop_reason: str | None = None
    # Token-priced backends must know each episode's cost for --max-cost to hold. A self-hosted endpoint
    # (--backend openai, e.g. vLLM on Modal) bills GPU time, not tokens, so its unknown token cost is expected.
    token_priced = args.backend in ("anthropic", "openrouter")
    episodes_path = out / "episodes.jsonl"
    episodes_path.write_text("")

    async def one(case: dict, run: int) -> None:
        nonlocal done, spent, stopped, stop_reason
        async with sem:
            # Episodes check the cap before they start, so once it is hit only those already in flight
            # (at most --concurrency) can still add to the bill. They finish and are recorded before the run exits.
            if stopped:
                return
            ep = await run_episode(case, make_backend(args, case), opts)
        ep["run"] = run
        u = ep["usage"]
        ep["cost_usd"] = episode_cost(model, u)
        async with lock:
            with episodes_path.open("a") as f:
                f.write(json.dumps(ep, default=str) + "\n")
            done += 1
            if ep["cost_usd"] is None and args.max_cost and token_priced:
                stopped = True
                stop_reason = stop_reason or (
                    f"stopping: no cost known for {model} on case {case['id']}, so --max-cost can't be enforced "
                    "(add it to agent/prices.py or use a provider that reports cost)")
            spent += ep["cost_usd"] or 0.0
            if args.max_cost and spent > args.max_cost and not stopped:
                stopped = True
                stop_reason = f"stopping: spent ${spent:.2f}, over --max-cost ${args.max_cost:.2f}"
            if done % 10 == 0 or done == total:
                print(f"  {done}/{total} episodes, ${spent:.4f}, {time.perf_counter() - t0:.0f}s", flush=True)

    await asyncio.gather(*(one(c, r) for r in range(args.runs) for c in cases))
    if stop_reason:
        raise SystemExit(f"{stop_reason}; ${spent:.4f} recorded over {done} episodes in {episodes_path}")
    config["finished_at"] = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    config["wall_s"] = round(time.perf_counter() - t0, 1)
    (out / "config.json").write_text(json.dumps(config, indent=2) + "\n")
    agg = grade_run(out)
    print(summary_markdown(config, agg))
    print(f"results: {out}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", choices=["anthropic", "openai", "openrouter", "oracle"], default="anthropic")
    ap.add_argument("--model", help="model id; claude-haiku-5-5 by default for --backend anthropic, else required")
    ap.add_argument("--provider", help="OpenRouter only: comma-separated providers to pin, in order, no fallbacks")
    ap.add_argument("--base-url", default=os.environ.get("OPEN_WEIGHT_BASE_URL"))
    ap.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--effort", default="medium",
                    help="Claude effort, or OpenRouter reasoning effort; empty string for the model default")
    ap.add_argument("--strict", action="store_true", help="strict tool schemas")
    ap.add_argument("--descriptions", choices=["full", "terse"], default="full")
    ap.add_argument("--result-format", choices=["json", "text"], default="json")
    ap.add_argument("--decoys", action="store_true", help="add 17 decoy tools (25 in all)")
    ap.add_argument("--max-turns", type=int, default=15)
    ap.add_argument("--max-cost", type=float, default=None, help="stop the run once this many USD are spent")
    ap.add_argument("--cases", help="comma-separated case IDs")
    ap.add_argument("--slice", help="comma-separated slices")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--tag", default="")
    ap.add_argument("--out")
    args = ap.parse_args()
    if args.model is None:
        if args.backend in ("openai", "openrouter"):
            ap.error(f"--model is required for --backend {args.backend}")
        args.model = "claude-haiku-5-5"
    if args.backend == "openai" and not args.base_url:
        ap.error("--base-url (or OPEN_WEIGHT_BASE_URL) is required for --backend openai")
    if args.max_cost is not None and not (math.isfinite(args.max_cost) and args.max_cost > 0):
        ap.error("--max-cost must be a positive number of dollars")
    if args.backend == "openrouter":
        if not args.max_cost:
            ap.error("--max-cost is required for --backend openrouter")
        if args.model.endswith("-decisions"):
            ap.error(f"{args.model} is a Decisions API model: it answers named questions with probabilities and "
                     "can't call tools, so it can't run this eval")
        if not os.environ.get("OPENROUTER_API_KEY"):
            ap.error("set OPENROUTER_API_KEY for --backend openrouter")
    from claims_mcp.telemetry import setup_tracing

    setup_tracing("claims-desk-eval")  # no-op unless OTEL_EXPORTER_OTLP_ENDPOINT is set
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
