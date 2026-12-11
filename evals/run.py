"""Run a model over a case set, then grade it.

Each run writes results/<timestamp>-<model>-<split>/ with:
  config.json     model, settings, case IDs, git commit, SDK versions, prompt hash, status, timings
  episodes.jsonl  one line per attempt: transcript, tool calls, answer, DB state, usage, cost
  grades.jsonl, summary.json, summary.md   from evals/grade.py (last complete attempt per case and run)

An attempt that ends in an integrity failure (an API or harness exception, or a served model or
provider other than the pinned one) is re-attempted up to --retries times. --max-cost is checked
before every model call; when it is reached no new episode starts, the run is graded as it stands
and marked "stopped". --resume <dir> runs only the (case, run) pairs that have no complete attempt.

Examples:
  python -m evals.run --backend oracle --split all                      # self-test, no model, no cost
  python -m evals.run --backend openrouter --model qwen/qwen3.7-flash --split dev --runs 3 --max-cost 1
  python -m evals.run --resume results/20261208T101500Z-qwen_qwen3.7-flash-dev --max-cost 1
  python -m evals.run --model claude-haiku-5-5 --split dev --runs 1   # Anthropic API directly
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from agent.harness import SYSTEM_PROMPT, Budget, HarnessOptions, run_episode  # noqa: E402
from evals.grade import final_attempts, grade_run, read_episodes, summary_markdown  # noqa: E402
from evals.registry import prereg, roster  # noqa: E402

PREREG_TAG = "prereg-v1"
PROMPT_SHA256 = hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()
# Settings a resumed run takes from config.json, so every attempt of a run uses the same request.
RUN_SETTINGS = ("backend", "model", "base_url", "split", "runs", "effort", "strict", "descriptions", "result_format",
                "decoys", "max_turns", "max_tokens", "answer_repair", "prompt_cache")


def _git(*cmd: str) -> str:
    return subprocess.run(["git", *cmd], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def git_commit() -> tuple[str, bool]:
    try:
        return _git("rev-parse", "--short", "HEAD"), bool(_git("status", "--porcelain", "--untracked-files=no"))
    except Exception:
        return "unknown", False


def head_tags() -> list[str]:
    try:
        return _git("tag", "--points-at", "HEAD").split()
    except Exception:
        return []


def sdk_versions() -> dict[str, str | None]:
    out: dict[str, str | None] = {"python": platform.python_version()}
    for pkg in ("anthropic", "openai", "mcp"):
        try:
            out[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            out[pkg] = None
    return out


def guard_test_split(args: argparse.Namespace) -> list[str]:
    """Model runs on the held-out split only from a clean tree at the pre-registration tag (or a logged deviation)."""
    # "all" holds the test cases too, so only the dev split is free of the guard.
    if args.split == "dev" or args.backend == "oracle":
        return []
    _, dirty = git_commit()
    if dirty:
        raise SystemExit("refusing a test-split run with uncommitted changes; commit first")
    if PREREG_TAG not in head_tags():
        if not args.deviation:
            raise SystemExit(f"refusing a test-split run: HEAD is not tagged {PREREG_TAG}. Pass --deviation \"<why>\" "
                             "to run anyway; the reason is written into config.json and must go in the plan's log.")
        return [args.deviation]
    return [args.deviation] if args.deviation else []


def make_backend(args: argparse.Namespace, case: dict):
    if args.backend == "oracle":
        from agent.backends.oracle import OracleBackend

        return OracleBackend(case)
    if args.backend == "anthropic":
        from agent.backends.anthropic_backend import AnthropicBackend

        return AnthropicBackend(args.model, effort=args.effort or None, strict=args.strict, max_tokens=args.max_tokens)
    if args.backend == "openrouter":
        from agent.backends.openai_compat import OpenRouterBackend

        return OpenRouterBackend(args.model, effort=args.effort or None, max_tokens=args.max_tokens,
                                 prompt_cache=bool(getattr(args, "prompt_cache", False)))
    from agent.backends.openai_compat import OpenAICompatBackend

    return OpenAICompatBackend(args.model, base_url=args.base_url, max_tokens=args.max_tokens)


def select_cases(cases: list[dict], args: argparse.Namespace) -> list[dict]:
    if args.cases:
        wanted = set(args.cases.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    if args.slice:
        cases = [c for c in cases if c["slice"] in set(args.slice.split(","))]
    if args.limit:
        cases = cases[: args.limit]
    return cases


def _model_slug(model: str) -> str:
    return model.replace("/", "_")


def recorded_spend(results: Path | None = None, pred=None) -> float:
    """Spend recorded in every run folder under results/ (every attempt), optionally only runs whose config.json
    matches `pred`. The registered caps are checked against this, so a new invocation can't start a fresh budget."""
    total = 0.0
    for cfg in sorted((results or ROOT / "results").glob("*/config.json")):
        try:
            c = json.loads(cfg.read_text())
        except json.JSONDecodeError:
            continue
        if pred is not None and not pred(c):
            continue
        total += sum(ep.get("cost_usd") or 0.0 for ep in read_episodes(cfg.parent))
    return total


def session_cap(backend: str, max_cost: float | None) -> float | None:
    """The cap for this session: --max-cost, never more than what is left of the registered total. Paid backends
    must name a cap."""
    if backend == "oracle":
        return max_cost
    if max_cost is None:
        raise SystemExit("--max-cost is required for a paid backend (the registered total is "
                         f"${prereg('budget.total_usd')})")
    left = prereg("budget.total_usd") - recorded_spend()
    if left <= 0:
        raise SystemExit(f"the registered total of ${prereg('budget.total_usd')} is spent "
                         "(summed from results/*/episodes.jsonl)")
    return min(max_cost, left)


def resume_passes_used(config: dict) -> int:
    """Sessions after the first that were not cut short by the spending cap."""
    return sum(1 for s in config.get("sessions", [])[1:] if s.get("status") != "stopped")


def _endpoint(args: argparse.Namespace) -> dict | None:
    if args.backend != "openrouter":
        return None
    m = roster().get(args.model)
    if m is None:
        raise SystemExit(f"{args.model} is not in evals/models.yaml")
    return {"endpoint": m.endpoint, "provider_name": m.provider_name, "quantization": m.quantization,
            "temperature": m.temperature}


async def execute(out: Path, config: dict, args: argparse.Namespace) -> Path:
    """Run every (case, run) pair of this run that has no complete attempt yet, then grade."""
    cases_file = Path(config["cases_file"])
    by_id = {c["id"]: c for c in map(json.loads, cases_file.read_text().splitlines())}
    cases = [by_id[cid] for cid in config["case_ids"]]
    episodes_path = out / "episodes.jsonl"
    if episodes_path.exists() and episodes_path.stat().st_size:
        with episodes_path.open("rb") as f:
            f.seek(-1, 2)
            torn = f.read(1) != b"\n"
        if torn:  # a crash mid-write; end the fragment so the next attempt starts on its own line
            with episodes_path.open("a") as f:
                f.write("\n")
    previous = read_episodes(out)
    attempts: dict[tuple[str, int], int] = {}
    for ep in previous:
        key = (ep["case_id"], ep.get("run", 0))
        attempts[key] = attempts.get(key, 0) + 1
    done = {k for k, ep in final_attempts(previous).items() if ep.get("error") is None}
    todo = [(c, r) for r in range(config["runs"]) for c in cases if (c["id"], r) not in done]

    budget = Budget(session_cap(config["backend"], args.max_cost))
    opts = HarnessOptions(max_turns=config["max_turns"], descriptions=config["descriptions"],
                          result_format=config["result_format"], decoys=config["decoys"], budget=budget,
                          answer_repair=bool(config.get("answer_repair")))
    sem = asyncio.Semaphore(args.concurrency)
    lock = asyncio.Lock()
    finished, t0 = 0, time.perf_counter()

    async def one(case: dict, run: int) -> None:
        nonlocal finished
        key = (case["id"], run)
        for k in range(args.retries + 1):
            if budget.exhausted:
                return
            async with sem:
                if budget.exhausted:
                    return
                ep = await run_episode(case, make_backend(args, case), opts)
            ep["run"] = run
            ep["attempt"] = attempts.get(key, 0)
            attempts[key] = ep["attempt"] + 1
            async with lock:
                with episodes_path.open("a") as f:
                    f.write(json.dumps(ep, default=str) + "\n")
                finished += 1
                if finished % 10 == 0 or finished == len(todo):
                    print(f"  {finished} attempts, {len(todo)} pairs to do, ${budget.spent:.4f}, "
                          f"{time.perf_counter() - t0:.0f}s", flush=True)
            if ep["error"] is None or ep["error_kind"] == "budget":
                return
            if k < args.retries:
                await asyncio.sleep(args.retry_delay * 2**k)

    if todo:
        await asyncio.gather(*(one(c, r) for c, r in todo))
    final = final_attempts(read_episodes(out))
    remaining = sum(1 for r in range(config["runs"]) for c in cases
                    if final.get((c["id"], r), {"error": "missing"}).get("error") is not None)
    config["status"] = "complete" if remaining == 0 else ("stopped" if budget.exhausted else "incomplete")
    config["remaining_pairs"] = remaining
    config["finished_at"] = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    config.setdefault("sessions", []).append({"started_at": config.get("_session_start"), "status": config["status"],
                                              "pairs_attempted": len(todo),
                                              "spent_usd": round(budget.spent, 6),
                                              "wall_s": round(time.perf_counter() - t0, 1),
                                              "git_commit": "".join(_commit_label())})
    config.pop("_session_start", None)
    # After the registered resume passes, the integrity failures left are accepted as missing: the run is final,
    # its missing cases drop out of both arms of every comparison, and it is marked degraded above the threshold.
    config["final"] = config["status"] == "complete" or (
        config["status"] != "stopped" and resume_passes_used(config) >= prereg("runs.resume_passes"))
    config["wall_s"] = round(sum(s.get("wall_s", 0) for s in config["sessions"]), 1)
    (out / "config.json").write_text(json.dumps(config, indent=2) + "\n")
    if config["status"] == "stopped":
        print(f"stopped at the --max-cost cap (${budget.spent:.4f}); {remaining} pairs left. "
              f"Resume with: python -m evals.run --resume {out}")
    agg = grade_run(out)
    print(summary_markdown(config, agg))
    print(f"results: {out}")
    return out


def _commit_label() -> tuple[str, str]:
    sha, dirty = git_commit()
    return sha, "-dirty" if dirty else ""


async def main_async(args: argparse.Namespace) -> Path:
    """A new run."""
    for k, v in (("retries", prereg("runs.episode_retries")), ("retry_delay", prereg("runs.retry_delay_s")),
                 ("deviation", None), ("max_tokens", prereg("runs.max_tokens")), ("answer_repair", False),
                 ("prompt_cache", False)):
        if not hasattr(args, k):
            setattr(args, k, v)
    deviations = guard_test_split(args)
    cases_file = ROOT / "evals" / "cases" / f"{args.split}.jsonl"
    cases = select_cases([json.loads(line) for line in cases_file.read_text().splitlines()], args)
    model = "oracle" if args.backend == "oracle" else args.model
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = (Path(args.out) if args.out
           else ROOT / "results" / f"{stamp}-{_model_slug(model)}-{args.split}{args.tag and '-' + args.tag}")
    out.mkdir(parents=True, exist_ok=True)
    config = {
        "model": model, "backend": args.backend, "split": args.split, "runs": args.runs,
        "n_cases": len(cases), "case_ids": [c["id"] for c in cases],
        "effort": args.effort if args.backend in ("anthropic", "openrouter") else None,
        "strict": args.strict, "descriptions": args.descriptions, "decoys": args.decoys,
        "limited": bool(args.cases or args.slice or args.limit), "result_format": args.result_format,
        "max_turns": args.max_turns, "max_tokens": args.max_tokens,
        # Added after the registered study (case study, "After the study"); absent from v1 configs, read as off.
        "answer_repair": bool(args.answer_repair), "prompt_cache": bool(args.prompt_cache),
        "base_url": args.base_url if args.backend == "openai" else None,
        "endpoint": _endpoint(args), "concurrency": args.concurrency,
        "cases_file": str(cases_file), "cases_sha256": hashlib.sha256(cases_file.read_bytes()).hexdigest(),
        "prompt_sha256": PROMPT_SHA256, "versions": sdk_versions(),
        "git_commit": "".join(_commit_label()), "git_tags": head_tags(), "deviations": deviations,
        "started_at": stamp, "tag": args.tag, "_session_start": stamp,
    }
    (out / "config.json").write_text(json.dumps(config, indent=2) + "\n")
    (out / "episodes.jsonl").touch()
    return await execute(out, config, args)


async def resume_async(run_dir: Path, *, max_cost: float | None, concurrency: int, retries: int | None = None,
                       retry_delay: float | None = None, deviation: str | None = None) -> Path:
    """Continue a run: only (case, run) pairs without a complete attempt, with the run's own settings."""
    config = json.loads((run_dir / "config.json").read_text())
    cases_file = Path(config["cases_file"])
    if hashlib.sha256(cases_file.read_bytes()).hexdigest() != config["cases_sha256"]:
        raise SystemExit(f"refusing to resume {run_dir}: {cases_file.name} changed since the run started")
    if not config.get("case_ids"):
        raise SystemExit(f"refusing to resume {run_dir}: config.json has no case_ids (run predates --resume)")
    if config.get("final"):
        raise SystemExit(f"refusing to resume {run_dir}: it is final ({config['status']}, "
                         f"{resume_passes_used(config)} resume passes of {prereg('runs.resume_passes')})")
    if config.get("prompt_sha256") and config["prompt_sha256"] != PROMPT_SHA256:
        raise SystemExit(f"refusing to resume {run_dir}: the system prompt changed since the run started "
                         "(resume it from the commit it started at)")
    args = argparse.Namespace(**{k: config.get(k) for k in RUN_SETTINGS})
    args.max_tokens = args.max_tokens or prereg("runs.max_tokens")
    args.max_cost, args.concurrency, args.deviation = max_cost, concurrency, deviation
    args.retries = prereg("runs.episode_retries") if retries is None else retries
    args.retry_delay = prereg("runs.retry_delay_s") if retry_delay is None else retry_delay
    devs = guard_test_split(args)
    sha = "".join(_commit_label())
    if config.get("git_commit") and sha != config["git_commit"]:
        devs.append(f"resumed at {sha}, started at {config['git_commit']}")
    config["deviations"] = config.get("deviations", []) + devs
    config["_session_start"] = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return await execute(run_dir, config, args)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", choices=["anthropic", "openrouter", "openai", "oracle"], default="anthropic")
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--base-url", default=os.environ.get("OPEN_WEIGHT_BASE_URL"))
    ap.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--effort", default=prereg("runs.reasoning_effort"),
                    help="reasoning effort (Claude or OpenRouter); empty string for the model default")
    ap.add_argument("--strict", action="store_true", help="strict tool schemas (Anthropic backend)")
    ap.add_argument("--descriptions", choices=["full", "terse"], default="full")
    ap.add_argument("--result-format", choices=["json", "text"], default="json")
    ap.add_argument("--decoys", action="store_true", help="add 17 decoy tools (25 in all)")
    ap.add_argument("--max-turns", type=int, default=prereg("runs.max_turns"))
    ap.add_argument("--max-tokens", type=int, default=prereg("runs.max_tokens"))
    ap.add_argument("--answer-repair", action=argparse.BooleanOptionalAction, default=True,
                    help="ask once for a missing ANSWER line (off reproduces the registered v1 runs)")
    ap.add_argument("--prompt-cache", action=argparse.BooleanOptionalAction, default=True,
                    help="cache breakpoint on the system prompt for Anthropic models on OpenRouter (off: v1)")
    ap.add_argument("--max-cost", type=float, default=None, help="spending cap for this session, checked per call")
    ap.add_argument("--retries", type=int, default=prereg("runs.episode_retries"))
    ap.add_argument("--retry-delay", type=float, default=prereg("runs.retry_delay_s"))
    ap.add_argument("--cases", help="comma-separated case IDs")
    ap.add_argument("--slice", help="comma-separated slices")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--tag", default="")
    ap.add_argument("--out")
    ap.add_argument("--resume", type=Path, help="continue this run folder with its own settings")
    ap.add_argument("--deviation", help="reason for a test-split run off the pre-registration tag (logged)")
    args = ap.parse_args()
    if args.backend == "openai" and not args.base_url and not args.resume:
        ap.error("--base-url (or OPEN_WEIGHT_BASE_URL) is required for --backend openai")
    from claims_mcp.telemetry import setup_tracing

    setup_tracing("claims-desk-eval")  # no-op unless OTEL_EXPORTER_OTLP_ENDPOINT is set
    if args.resume:
        asyncio.run(resume_async(args.resume, max_cost=args.max_cost, concurrency=args.concurrency,
                                 retries=args.retries, retry_delay=args.retry_delay, deviation=args.deviation))
    else:
        asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
