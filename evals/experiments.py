"""The four experiments of input/ideas/model-comparison-plan.md, as data, with a cost estimate first.

  1-models        every roster model (evals/models.yaml) at baseline settings; H1 compares each with the reference
  2-descriptions  full tool descriptions vs one-liners           (ablation models)
  3-toolbox       8 tools vs 25 (17 decoys)                       (ablation models)
  4-results       structured JSON tool results vs prose           (ablation models)

Each arm is one `evals.run` configuration. Arms that share settings (every experiment's baseline is
experiment 1's run for that model) run once. An arm already in results/ with the same settings,
pinned endpoint and case file is reused when complete and resumed when partial.

  python -m evals.experiments                                   # dry run on the test split: plan and cost
  python -m evals.experiments --split dev --runs 1              # dry run of the dev pilot
  python -m evals.experiments --split dev --runs 1 --run --max-cost 1.25
  python -m evals.experiments --run --max-cost 4                # test runs (needs the prereg-v1 tag)

The estimate uses measured cost per attempt from earlier runs of the same model (billed where
the provider reported it) when there are any, else a token count of the prompt and tool
definitions with assumed turns and output and no prompt caching (marked "heuristic", ±50%).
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

from agent.prices import cost_usd  # noqa: E402
from evals.registry import prereg, roster  # noqa: E402

RESULTS = ROOT / "results"
POST_STUDY_INDEX = "v2"  # index suffix for runs made after the registered study (see main)


@dataclass(frozen=True)
class Arm:
    model: str
    backend: str = "openrouter"
    descriptions: str = "full"
    decoys: bool = False
    result_format: str = "json"
    split: str = "test"
    runs: int = field(default_factory=lambda: prereg("runs.runs_per_case"))
    effort: str = field(default_factory=lambda: prereg("runs.reasoning_effort"))
    # Post-study fixes (case study, "After the study"): on for new runs; the registered v1 runs had both off.
    answer_repair: bool = True
    prompt_cache: bool = True

    @property
    def endpoint(self) -> str | None:
        m = roster().get(self.model) if self.backend == "openrouter" else None
        return m.endpoint if m else None

    @property
    def key(self) -> tuple:
        from evals.run import PROMPT_SHA256

        return (self.model, self.backend, self.descriptions, self.decoys, self.result_format, self.split, self.runs,
                self.effort if self.backend in ("anthropic", "openrouter") else None, self.endpoint,
                prereg("runs.max_turns"), prereg("runs.max_tokens"), PROMPT_SHA256, self.answer_repair,
                self.prompt_cache)

    @property
    def label(self) -> str:
        bits = [self.descriptions, "25 tools" if self.decoys else "8 tools", self.result_format]
        return f"{self.model} ({', '.join(bits)})"


@dataclass
class Experiment:
    name: str
    question: str
    arms: list[Arm] = field(default_factory=list)


def plan(models: list[str], ablation_models: list[str], runs: int, split: str, backend: str = "openrouter",
         effort: str = "medium") -> list[Experiment]:
    exps = [
        Experiment("1-models", "H1: is each low-cost model non-inferior to the reference on task success?"),
        Experiment("2-descriptions", "H2: do full tool descriptions beat one-liners?"),
        Experiment("3-toolbox", "H3: does first-tool selection degrade from 8 to 25 tools?"),
        Experiment("4-results", "H4: do structured results beat prose on tool-using cases?"),
    ]
    a = dict(runs=runs, split=split, backend=backend, effort=effort)
    models_exp, descriptions_exp, toolbox_exp, results_exp = exps
    for m in models:
        models_exp.arms.append(Arm(m, **a))
    for m in ablation_models:
        base = Arm(m, **a)
        descriptions_exp.arms += [base, Arm(m, descriptions="terse", **a)]
        toolbox_exp.arms += [base, Arm(m, decoys=True, **a)]
        results_exp.arms += [base, Arm(m, result_format="text", **a)]
    return exps


# ---------------------------------------------------------------- existing results


def cases_sha(split: str) -> str:
    return hashlib.sha256((ROOT / "evals" / "cases" / f"{split}.jsonl").read_bytes()).hexdigest()


def existing_runs() -> list[tuple[Path, dict, dict | None]]:
    out = []
    for cfg in sorted(RESULTS.glob("*/config.json")):
        try:
            c = json.loads(cfg.read_text())
        except json.JSONDecodeError:
            continue
        s = cfg.parent / "summary.json"
        out.append((cfg.parent, c, json.loads(s.read_text()) if s.exists() else None))
    return out


def config_key(c: dict) -> tuple:
    """Everything that changes what a model sees or may answer; a run is reused only if all of it matches."""
    backend = c.get("backend")
    return (c.get("model"), backend, c.get("descriptions"), bool(c.get("decoys")), c.get("result_format"),
            c.get("split"), c.get("runs"), c.get("effort") if backend in ("anthropic", "openrouter") else None,
            (c.get("endpoint") or {}).get("endpoint"), c.get("max_turns"), c.get("max_tokens"),
            c.get("prompt_sha256"), bool(c.get("answer_repair")), bool(c.get("prompt_cache")))


def _matches(arm: Arm, c: dict) -> bool:
    from evals.run import PREREG_TAG

    if arm.split == "test" and PREREG_TAG not in (c.get("git_tags") or []):
        return False  # test arms count only if run from the frozen tag
    return bool(config_key(c) == arm.key and c.get("cases_sha256") == cases_sha(arm.split) and c.get("case_ids")
                and not c.get("limited") and not c.get("tag"))


def _final(c: dict, s: dict | None) -> bool:
    return bool((s and s.get("complete")) or c.get("final"))


def find_existing(arm: Arm, runs) -> Path | None:
    """A finished run of this arm: complete, or final after its registered resume passes."""
    for path, c, s in reversed(runs):
        if _matches(arm, c) and _final(c, s):
            return path
    return None


def find_partial(arm: Arm, runs) -> tuple[Path, int] | None:
    """An unfinished run of this arm and how many (case, run) pairs it still needs."""
    for path, c, s in reversed(runs):
        if _matches(arm, c) and not _final(c, s):
            left = c.get("remaining_pairs")
            if left is None:
                left = len(c["case_ids"]) * c["runs"] - (s or {}).get("n_episodes", 0)
            return path, left
    return None


def measured_cost_per_attempt(model: str, runs) -> float | None:
    total, n = 0.0, 0
    for path, c, _ in runs:
        if c.get("model") != model:
            continue
        for line in (path / "episodes.jsonl").read_text().splitlines() if (path / "episodes.jsonl").exists() else []:
            try:
                ep = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ep.get("cost_usd") is not None:
                total += ep["cost_usd"]
                n += 1
    return total / n if n else None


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


def heuristic_cost_per_episode(arm: Arm, cases: list[dict]) -> float | None:
    """No prompt caching assumed (OpenRouter providers differ), so this errs high."""
    base = prompt_tokens(arm.decoys, arm.descriptions)
    total = 0.0
    for c in cases:
        turns = 1 + len(c["oracle_calls"])  # roughly one model call per tool call, plus the answer
        result_tokens = 350 if arm.result_format == "json" else 300
        out = 450  # reasoning + text + tool call per turn, at medium effort
        inp = sum(base + 60 + t * (result_tokens + out) for t in range(turns))
        per = cost_usd(arm.model, inp, out * turns)
        if per is None:
            return None
        total += per
    return total / len(cases)


def estimate(arm: Arm, runs, pairs: int) -> tuple[float | None, str]:
    per = measured_cost_per_attempt(arm.model, runs)
    if per is not None:
        return per * pairs, "measured"
    cases = [json.loads(line) for line in (ROOT / "evals" / "cases" / f"{arm.split}.jsonl").read_text().splitlines()]
    per = heuristic_cost_per_episode(arm, cases)
    return (None, "no price") if per is None else (per * pairs, "heuristic ±50%")


def c1_suggestion(rows, cap: float) -> list[str]:
    """Calibration rule C1: H1 candidates to drop, in the registered order, until the projection fits the cap."""
    total = sum(cost or 0 for *_, cost, _b in rows)
    drops = []
    for model in roster().c1_drop_order:
        if total <= cap:
            break
        saving = sum(cost or 0 for a, *_, cost, _b in rows if a.model == model)
        if saving:
            drops.append(model)
            total -= saving
    return drops


# ---------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", default=",".join(roster().active_ids))
    ap.add_argument("--ablation-models", default=",".join(roster().ablation_ids))
    ap.add_argument("--runs", type=int, default=prereg("runs.runs_per_case"))
    ap.add_argument("--split", default="test", choices=["dev", "test"])
    ap.add_argument("--only", help="comma-separated experiment names")
    ap.add_argument("--run", action="store_true", help="actually run (spends money); default is a dry run")
    ap.add_argument("--max-cost", type=float, default=None,
                    help="cap for this invocation, checked per call; never more than what is left of the phase cap "
                         "(dev: budget.pilot_usd, test: budget.test_usd) and the registered total")
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--deviation", help="reason for a test-split run off the prereg-v1 tag (logged)")
    args = ap.parse_args()
    for m in args.models.split(",") + args.ablation_models.split(","):
        if roster().get(m) is None:
            ap.error(f"unknown model {m}; the roster is evals/models.yaml")
    exps = plan(args.models.split(","), args.ablation_models.split(","), args.runs, args.split,
                effort=prereg("runs.reasoning_effort"))
    if args.only:
        exps = [e for e in exps if e.name in set(args.only.split(","))]

    runs = existing_runs()
    unique: dict[tuple, Arm] = {}
    for e in exps:
        for a in e.arms:
            unique.setdefault(a.key, a)
    rows, total = [], 0.0
    for a in unique.values():
        n_cases = sum(1 for _ in (ROOT / "evals" / "cases" / f"{a.split}.jsonl").open())
        have, part = find_existing(a, runs), find_partial(a, runs)
        if have:
            rows.append((a, have, None, 0.0, f"reuse {have.name}"))
            continue
        pairs = part[1] if part else n_cases * a.runs
        cost, basis = estimate(a, runs, pairs)
        if part:
            basis = f"resume {part[0].name} ({pairs} left), {basis}"
        total += cost or 0.0
        rows.append((a, None, part[0] if part else None, cost, basis))

    print(f"{'arm':62} {'est. cost':>10}  basis")
    for a, _have, _part, cost, basis in rows:
        print(f"{a.label:62} {'n/a' if cost is None else f'${cost:,.2f}':>10}  {basis}")
    print(f"{'total (new or resumed runs only)':62} {'$' + format(total, ',.2f'):>10}")
    for e in exps:
        print(f"  {e.name}: {e.question} ({len(e.arms)} arms)")
    if args.split == "test":
        cap = prereg("budget.test_usd")
        drops = c1_suggestion([(a, h, p, c, b) for a, h, p, c, b in rows], cap)
        if total > cap:
            print(f"\nC1: projected ${total:.2f} is over the ${cap:.2f} test cap. Registered drop order would remove: "
                  f"{', '.join(drops) or 'nothing more (stop and ask the user)'}.")
    from evals.run import recorded_spend

    phase_cap = prereg("budget.test_usd" if args.split == "test" else "budget.pilot_usd")
    phase_spent = recorded_spend(RESULTS, lambda c: c.get("split") == args.split and not c.get("tag"))
    total_spent = recorded_spend(RESULTS)
    cap = min(phase_cap - phase_spent, prereg("budget.total_usd") - total_spent,
              args.max_cost if args.max_cost is not None else float("inf"))
    print(f"\nRecorded spend: ${phase_spent:.4f} on this phase (cap ${phase_cap:.2f}), ${total_spent:.4f} in all "
          f"(cap ${prereg('budget.total_usd'):.2f}). This invocation may spend ${max(0.0, cap):.4f}.")
    if not args.run:
        print("Dry run: nothing was spent. Add --run (and --max-cost) to run the new arms.")
        return
    if cap <= 0:
        raise SystemExit("nothing left under the registered caps")

    from evals.run import main_async, resume_async

    spent = 0.0
    # The registered study's index (experiments-<split>.json) is what compare and report read for v1; runs made
    # with the post-study harness get their own, so a new --run can never overwrite the v1 record.
    index_path = RESULTS / f"experiments-{args.split}-{POST_STUDY_INDEX}.json"
    index: dict[str, Any] = json.loads(index_path.read_text()) if index_path.exists() else {}
    done: dict[tuple, Path] = {a.key: have for a, have, *_ in rows if have}
    stopped = False
    for a, have, part, _cost, _ in rows:
        if have:
            continue
        left = max(0.0, cap - spent)
        if left <= 0:
            stopped = True
            break
        if part:
            out = asyncio.run(resume_async(part, max_cost=left, concurrency=args.concurrency,
                                           deviation=args.deviation))
        else:
            ns = argparse.Namespace(
                backend=a.backend, model=a.model, base_url=None, split=a.split, runs=a.runs,
                concurrency=args.concurrency, effort=a.effort, strict=False, descriptions=a.descriptions,
                result_format=a.result_format, max_turns=prereg("runs.max_turns"),
                max_tokens=prereg("runs.max_tokens"), decoys=a.decoys, cases=None, slice=None, limit=None,
                tag="", out=None, max_cost=left, retries=prereg("runs.episode_retries"),
                retry_delay=prereg("runs.retry_delay_s"), deviation=args.deviation,
                answer_repair=a.answer_repair, prompt_cache=a.prompt_cache)
            out = asyncio.run(main_async(ns))
        cfg = json.loads((out / "config.json").read_text())
        spent += cfg["sessions"][-1]["spent_usd"]
        if cfg["status"] == "complete" or cfg.get("final"):
            done[a.key] = out
        if cfg["status"] == "stopped":
            stopped = True
            break
    for e in exps:
        index[e.name] = {"question": e.question, "split": args.split, "arms": [
            {"label": a.label, "model": a.model, "descriptions": a.descriptions, "decoys": a.decoys,
             "result_format": a.result_format, "results": done[a.key].name if a.key in done else None}
            for a in e.arms]}
    index_path.write_text(json.dumps(index, indent=2) + "\n")
    print(f"spent ${spent:.4f} this invocation{' (stopped at the cap)' if stopped else ''}; "
          f"index: {index_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
