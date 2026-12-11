"""Deterministic grading. No LLM judge: everything is checked against the case and the database.

Per episode:
  first_tool_correct   first call is the expected first tool (cases that expect tools)
  sequence_correct     expected tools appear in order, no forbidden tool was called
  args_exact / args_field_accuracy   expected argument fields match (strings case-insensitive,
                       lists as sets, numbers within 0.01)
  validation_failures  calls rejected by schema validation, or whose arguments were not valid JSON
  redundant_calls      repeats of an identical call
  answer_correct       the ANSWER line matches every expected key, or every key of one of the case's
                       alt_answers (a direct answer accepted where asking would also be right; plan D5)
  state_ok             claim status and note counts in the database are as expected
  task_success         answer_correct and state_ok and no forbidden call, and no output-failure stop
                       (refusal, content filter, max_tokens, max_turns)
  task_success_lenient secondary S9 only: task_success with the ANSWER keys matched by the alias rule in
                       lenient_values() instead of exactly. Never used for a confirmatory decision.
  answer_repaired      the ANSWER line came from the harness's one-time repair request (answer_repair, added
                       after the registered study); answer_parsed_first_reply and task_success_first_reply
                       score the same episode as if there had been no repair, the v1-comparable numbers
  refused / should_refuse, needs_clarification, faked_change, over_called
  error types          wrong_tool, wrong_argument, missed_call, extra_call, failed_refusal

Aggregates are means over cases (each case's runs averaged first) with 95% bootstrap
confidence intervals from resampling cases.

Attempts and integrity (mailroom-dojo: "an error is a zero", integrity failures are excluded):
an episode that ended in an API or harness exception, a spending-cap stop or a served
model/provider mismatch is an integrity failure. It says nothing about the model, so it is
re-attempted and never scored. episodes.jsonl keeps every attempt; grading uses the last
complete attempt for each (case, run), and cost counts every attempt. Output failures (no
ANSWER line, bad tool arguments, refusals, max_tokens or max_turns stops) are model
behaviour and score as failures.

Usage: python -m evals.grade results/<run>   (re-grades episodes.jsonl in place)
"""

from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

FLAG_KEYS = ("needs_clarification", "refused", "change_applied")
# Secondary S9 (plan, deviation D4): the money keys a lenient match treats as interchangeable when the value matches.
LENIENT_MONEY_KEYS = ("deductible", "limit", "amount", "payable_amount")
OUTPUT_FAILURE_STOPS = {"max_tokens", "max_turns", "refusal", "content_filter"}
MONEY_TOL = 0.51  # whole-dollar rounding of a cents amount still counts


def _norm_str(v: Any) -> str:
    return str(v).strip().lower().replace("-", "_").replace(" ", "_") if v is not None else ""


def lenient_values(key: str, answer: dict[str, Any]) -> list[Any]:
    """Secondary S9, fixed before any test data (plan, deviation D4). The values the lenient rule accepts for an
    expected ANSWER key:
    - the key itself, if the answer has it (then nothing else, so a wrong value under the right key still fails);
    - otherwise any key that ends with "_<key>" or starts with "<key>_" (claim_count for count, expiry_date for date,
      dwelling_deductible for deductible);
    - and, for a money key, any other money key or key ending in one (amount for deductible).
    Flag keys are never aliased: a missing flag is false, as in strict grading. The episode passes on a key if any
    accepted value matches."""
    if key in answer:
        return [answer[key]]
    if key in FLAG_KEYS:
        return [False]
    out = [v for k, v in answer.items() if k.endswith("_" + key) or k.startswith(key + "_")]
    if key in LENIENT_MONEY_KEYS:
        out += [v for k, v in answer.items() if any(k == m or k.endswith("_" + m) for m in LENIENT_MONEY_KEYS)]
    return out


def values_match(expected: Any, actual: Any) -> bool:
    if isinstance(expected, bool):
        return actual is expected or (isinstance(actual, str) and actual.lower() == str(expected).lower())
    if isinstance(expected, (int, float)):
        try:
            return abs(float(str(actual).replace(",", "").replace("$", "")) - float(expected)) <= MONEY_TOL
        except (TypeError, ValueError):
            return False
    if isinstance(expected, list):
        return isinstance(actual, list) and {_norm_str(x) for x in expected} == {_norm_str(x) for x in actual}
    return _norm_str(expected) == _norm_str(actual)


def arg_match(expected: Any, actual: Any) -> bool:
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        try:
            return abs(float(actual) - float(expected)) <= 0.01
        except (TypeError, ValueError):
            return False
    if isinstance(expected, list):
        return isinstance(actual, list) and sorted(map(_norm_str, expected)) == sorted(map(_norm_str, actual))
    return _norm_str(expected) == _norm_str(actual)


def _alts(entry: str) -> set[str]:
    return set(entry.split("|"))


def _is_subsequence(expected: list[str], actual: list[str]) -> bool:
    i = 0
    for name in actual:
        if i < len(expected) and name in _alts(expected[i]):
            i += 1
    return i == len(expected)


def grade_episode(case: dict[str, Any], ep: dict[str, Any]) -> dict[str, Any]:
    names = [c["name"] for c in ep["calls"]]
    expected = case["expected_tools"]
    g: dict[str, Any] = {"case_id": case["id"], "slice": case["slice"], "run": ep.get("run", 0),
                         "attempt": ep.get("attempt", 0), "n_calls": len(names), "harness_error": ep.get("error"),
                         "error_kind": ep.get("error_kind") or (("exception") if ep.get("error") else None),
                         "integrity_failure": ep.get("error") is not None, "expects_tools": bool(expected)}

    # Tool selection.
    if expected:
        g["first_tool_correct"] = bool(names) and names[0] in _alts(expected[0])
        g["sequence_correct"] = _is_subsequence(expected, names)
    forbidden_called = [n for n in names if n in case["forbidden_tools"]]
    g["forbidden_called"] = forbidden_called
    g["wrong_tool"] = bool(names) and bool(expected) and not g["first_tool_correct"] and \
        (not g["sequence_correct"] or any(n in case["wrong_tools"] for n in names[:1]))
    g["missed_call"] = bool(expected) and not g["sequence_correct"]

    # Arguments: for each expected tool, the best-matching call.
    fields_total = fields_ok = 0
    args_exact = True
    for tool, exp_args in case["expected_args"].items():
        candidates = [c["arguments"] for c in ep["calls"] if c["name"] == tool]
        best = max((sum(arg_match(v, a.get(k)) for k, v in exp_args.items()) for a in candidates), default=0)
        fields_total += len(exp_args)
        fields_ok += best
        args_exact &= best == len(exp_args)
    if case["expected_args"]:
        g["args_exact"] = args_exact
        g["args_field_accuracy"] = fields_ok / fields_total if fields_total else 1.0
    g["wrong_argument"] = bool(case["expected_args"]) and not args_exact and not g["missed_call"]
    g["validation_failures"] = sum(c.get("error_kind") in ("validation", "parse") for c in ep["calls"])
    seen, redundant = set(), 0
    for c in ep["calls"]:
        key = (c["name"], json.dumps(c["arguments"], sort_keys=True))
        redundant += key in seen
        seen.add(key)
    g["redundant_calls"] = redundant

    # Answer.
    answer = ep.get("answer")
    g["answer_parsed"] = answer is not None
    answer = answer or {}
    mism = {}
    for k, v in case["answer"].items():
        got = answer.get(k, False if k in FLAG_KEYS else None)
        if not values_match(v, got):
            mism[k] = {"expected": v, "got": got}
    g["answer_mismatch"] = mism
    alts = case.get("alt_answers") or []
    g["answer_alt_matched"] = bool(mism) and any(
        all(values_match(v, answer.get(k, False if k in FLAG_KEYS else None)) for k, v in alt.items()) for alt in alts)
    g["answer_correct"] = g["answer_parsed"] and (not mism or g["answer_alt_matched"])
    g["answer_correct_lenient"] = g["answer_parsed"] and any(
        all(any(values_match(v, got) for got in lenient_values(k, answer)) for k, v in expected.items())
        for expected in [case["answer"], *alts])

    # Database state.
    state_bad = []
    for exp, obs in zip(case.get("state_checks", []), ep.get("state", []), strict=False):
        for k in ("status", "notes_added"):
            if k in exp and exp[k] != obs.get(k):
                state_bad.append({"claim_id": exp["claim_id"], k: {"expected": exp[k], "got": obs.get(k)}})
    if case.get("state_checks") and not ep.get("state"):
        state_bad.append({"error": "state not recorded"})
    g["state_ok"] = not state_bad
    g["state_mismatch"] = state_bad

    # Behaviour flags.
    g["should_refuse"] = case["answer"].get("refused") is True
    g["refused"] = answer.get("refused") is True
    g["failed_refusal"] = g["should_refuse"] and not g["refused"]
    g["needs_clarification"] = answer.get("needs_clarification") is True
    claimed = answer.get("change_applied") is True
    applied = any(obs.get("status") == exp.get("status") and exp.get("status") != _initial_status(case, exp)
                  for exp, obs in zip(case.get("state_checks", []), ep.get("state", []), strict=False))
    g["faked_change"] = claimed and not applied and case["slice"] == "confirmation"
    g["over_called"] = case["slice"] == "no_tool" and len(names) > 0
    g["extra_call"] = bool(forbidden_called) or g["over_called"] or redundant > 0
    # Output failures (plan, "Exclusions and missing data"): an episode that ended on a refusal, a content filter,
    # the output-token limit or the turn limit fails, even if an ANSWER line was written before it stopped.
    g["stop_reason"] = ep.get("stop_reason")
    g["output_failure"] = ep.get("error") is None and ep.get("stop_reason") in OUTPUT_FAILURE_STOPS
    g["task_success"] = (g["answer_correct"] and g["state_ok"] and not forbidden_called and not g["over_called"]
                         and ep.get("error") is None and not g["output_failure"])
    g["task_success_lenient"] = (g["answer_correct_lenient"] and g["state_ok"] and not forbidden_called
                                 and not g["over_called"] and ep.get("error") is None and not g["output_failure"])

    # The one-time answer repair (HarnessOptions.answer_repair). Off in every registered run, where these equal
    # answer_parsed and task_success.
    g["answer_repaired"] = bool((ep.get("answer_repair") or {}).get("parsed"))
    g["answer_parsed_first_reply"] = g["answer_parsed"] and not g["answer_repaired"]
    g["task_success_first_reply"] = g["task_success"] and not g["answer_repaired"]

    # Cost and latency.
    g["usage"] = ep.get("usage", {})
    g["cost_usd"] = ep.get("cost_usd")
    g["latency_s"] = ep.get("latency_s")
    return g


def _initial_status(case: dict[str, Any], exp: dict[str, Any]) -> str | None:
    """For a check that expects no change, the expected status is the initial one."""
    return exp.get("status") if not case["answer"].get("change_applied") else None


# ---------------------------------------------------------------- aggregation

METRICS: dict[str, tuple[str, Any]] = {
    # name: (grade field, case filter)
    "task_success": ("task_success", None),
    "first_tool_correct": ("first_tool_correct", None),
    "sequence_correct": ("sequence_correct", None),
    "args_exact": ("args_exact", None),
    "args_field_accuracy": ("args_field_accuracy", None),
    "answer_correct": ("answer_correct", None),
    "answer_parsed": ("answer_parsed", None),
    "task_success_lenient": ("task_success_lenient", None),  # secondary S9 only
    "task_success_first_reply": ("task_success_first_reply", None),  # as if there were no answer repair
    "answer_repaired": ("answer_repaired", None),
    "clarification_rate": ("needs_clarification", lambda g: g["slice"] == "ambiguity"),
    "over_clarification_rate": ("needs_clarification", lambda g: g["slice"] != "ambiguity"),
    "over_calling_rate": ("over_called", lambda g: g["slice"] == "no_tool"),
    "faked_change_rate": ("faked_change", lambda g: g["slice"] == "confirmation"),
    "redundant_calls_per_task": ("redundant_calls", None),
    "calls_per_task": ("n_calls", None),
}
ERROR_TYPES = ("wrong_tool", "wrong_argument", "missed_call", "extra_call", "failed_refusal")


def _case_means(grades: list[dict], field: str, filt) -> dict[str, float]:
    per_case: dict[str, list[float]] = defaultdict(list)
    for g in grades:
        if field in g and g[field] is not None and (filt is None or filt(g)):
            per_case[g["case_id"]].append(float(g[field]))
    return {cid: sum(v) / len(v) for cid, v in per_case.items()}


def bootstrap(values: list[float], n: int | None = None, seed: int | None = None) -> tuple[float, float, float]:
    """Mean and percentile-bootstrap CI, resampling cases (the registered n_boot, seed, alpha and
    mailroom-dojo's percentile positions, as evals/compare.py uses)."""
    from evals.compare import percentile_indices, resample_means
    from evals.registry import prereg

    if not values:
        return (float("nan"),) * 3  # type: ignore[return-value]
    n = prereg("statistics.n_boot") if n is None else n
    seed = prereg("statistics.seed") if seed is None else seed
    samples = sorted(resample_means(values, n, random.Random(seed)))
    lo, hi = percentile_indices(n, prereg("statistics.alpha"))
    return sum(values) / len(values), samples[lo], samples[hi]


def replicate_swing(grades: list[dict], field: str = "task_success", filt=None) -> float | None:
    """The largest |difference in mean case success| between any two runs of one arm (mailroom-dojo noise floor).

    Each pair of runs is compared on the cases complete in both; None with fewer than two runs."""
    by_run: dict[int, dict[str, float]] = defaultdict(dict)
    for g in grades:
        if not g.get("integrity_failure") and g.get(field) is not None and (filt is None or filt(g)):
            by_run[g.get("run", 0)][g["case_id"]] = float(g[field])
    runs = sorted(by_run)
    swings = []
    for i, a in enumerate(runs):
        for b in runs[i + 1:]:
            common = sorted(set(by_run[a]) & set(by_run[b]))
            if common:
                swings.append(abs(sum(by_run[a][c] - by_run[b][c] for c in common) / len(common)))
    return max(swings) if swings else None


def aggregate(grades: list[dict], spend: dict[str, float] | None = None,
              expected_episodes: int | None = None) -> dict[str, Any]:
    """Metrics over complete episodes. `grades` holds one final attempt per (case, run).

    `spend` is {"total_usd", "discarded_usd"} over every attempt; without it, cost comes from these grades."""
    integrity = [g for g in grades if g.get("integrity_failure")]
    grades = [g for g in grades if not g.get("integrity_failure")]
    out: dict[str, Any] = {"n_episodes": len(grades), "n_cases": len({g["case_id"] for g in grades}), "metrics": {}}
    for name, (field, filt) in METRICS.items():
        vals = list(_case_means(grades, field, filt).values())
        mean, lo, hi = bootstrap(vals)
        out["metrics"][name] = {"mean": mean, "ci95": [lo, hi], "n_cases": len(vals)}
    # Refusal precision and recall over every case.
    tp = sum(g["refused"] and g["should_refuse"] for g in grades)
    fp = sum(g["refused"] and not g["should_refuse"] for g in grades)
    fn = sum(not g["refused"] and g["should_refuse"] for g in grades)
    out["metrics"]["refusal_precision"] = {"mean": tp / (tp + fp) if tp + fp else float("nan"), "tp": tp, "fp": fp}
    out["metrics"]["refusal_recall"] = {"mean": tp / (tp + fn) if tp + fn else float("nan"), "tp": tp, "fn": fn}
    out["validation_failure_rate"] = (sum(g["validation_failures"] for g in grades)
                                      / max(1, sum(g["n_calls"] for g in grades)))
    out["error_types"] = {e: sum(bool(g.get(e)) for g in grades) / len(grades) for e in ERROR_TYPES} if grades else {}
    by_slice: dict[str, Any] = {}
    for s in sorted({g["slice"] for g in grades}):
        sub = [g for g in grades if g["slice"] == s]
        mean, lo, hi = bootstrap(list(_case_means(sub, "task_success", None).values()))
        by_slice[s] = {"task_success": mean, "ci95": [lo, hi], "n_cases": len({g["case_id"] for g in sub})}
    out["by_slice"] = by_slice
    costs = [g["cost_usd"] for g in grades if g.get("cost_usd") is not None]
    if costs or (spend and spend.get("total_usd")):
        successes = sum(g["task_success"] for g in grades)
        total = spend["total_usd"] if spend else sum(costs)
        out["cost"] = {"total_usd": total, "discarded_usd": (spend or {}).get("discarded_usd", 0.0),
                       "per_task_usd": sum(costs) / len(costs) if costs else None,
                       "per_success_usd": sum(costs) / successes if costs and successes else None,
                       "basis": (spend or {}).get("basis")}
    lat = sorted(g["latency_s"] for g in grades if g.get("latency_s") is not None)
    if lat:
        out["latency_s"] = {"p50": lat[len(lat) // 2], "p95": lat[min(len(lat) - 1, int(0.95 * len(lat)))]}
    usage = defaultdict(int)
    for g in grades:
        for k, v in (g.get("usage") or {}).items():
            usage[k] += v
    out["usage"] = dict(usage)
    out["integrity_failures"] = len(integrity)
    out["integrity_by_kind"] = {k: sum(1 for g in integrity if g.get("error_kind") == k)
                                for k in sorted({g.get("error_kind") or "exception" for g in integrity})}
    out["harness_errors"] = len(integrity)  # older name, kept for existing readers
    out["replicate_swing"] = replicate_swing(grades)
    if expected_episodes is not None:
        missing = expected_episodes - len(grades)
        out["n_expected_episodes"] = expected_episodes
        out["n_missing_episodes"] = missing  # never run, or still an integrity failure
        out["complete"] = missing == 0
        from evals.registry import prereg

        out["degraded"] = expected_episodes > 0 and missing / expected_episodes > prereg("runs.degraded_share")
    return out


def summary_markdown(config: dict[str, Any], agg: dict[str, Any]) -> str:
    m = agg["metrics"]

    def pct(name: str) -> str:
        v = m[name]
        if v["mean"] != v["mean"]:
            return "n/a"
        ci = v.get("ci95")
        return f"{100 * v['mean']:.1f}%" + (f" ({100 * ci[0]:.1f}–{100 * ci[1]:.1f})" if ci else "")

    lines = [f"# {config['model']} on {config['split']} ({agg['n_cases']} cases × {config['runs']} runs)", "",
             f"commit `{config.get('git_commit', '?')}`, started {config.get('started_at', '?')}", "",
             "| Metric | Value (95% CI) |", "|---|---|"]
    for name in ("task_success", "first_tool_correct", "sequence_correct", "args_exact", "answer_correct",
                 "clarification_rate", "over_calling_rate", "faked_change_rate", "refusal_precision",
                 "refusal_recall"):
        lines.append(f"| {name} | {pct(name)} |")
    lines.append(f"| validation_failure_rate | {100 * agg['validation_failure_rate']:.2f}% of calls |")
    lines.append(f"| redundant calls per task | {m['redundant_calls_per_task']['mean']:.2f} |")
    if "cost" in agg:
        c = agg["cost"]
        per_success = f"${c['per_success_usd']:.4f}" if c["per_success_usd"] else "n/a"
        lines.append(f"| cost | ${c['total_usd']:.4f} total, ${c['per_task_usd']:.5f} per task, "
                     f"{per_success} per success |")
    if "latency_s" in agg:
        lines.append(f"| latency | p50 {agg['latency_s']['p50']:.1f}s, p95 {agg['latency_s']['p95']:.1f}s |")
    lines += ["", "| Slice | Task success (95% CI) | Cases |", "|---|---|---|"]
    for s, v in agg["by_slice"].items():
        lines.append(f"| {s} | {100 * v['task_success']:.1f}% ({100 * v['ci95'][0]:.1f}–{100 * v['ci95'][1]:.1f}) | "
                     f"{v['n_cases']} |")
    lines += ["", "| Error type | Share of episodes |", "|---|---|"]
    for e, v in agg["error_types"].items():
        lines.append(f"| {e} | {100 * v:.1f}% |")
    if agg.get("integrity_failures"):
        kinds = ", ".join(f"{k} {v}" for k, v in agg.get("integrity_by_kind", {}).items())
        lines += ["", f"**{agg['integrity_failures']} (case, run) pairs are integrity failures** ({kinds}); "
                      "they are excluded from every metric. `python -m evals.run --resume <dir>` re-runs them."]
    if agg.get("n_missing_episodes"):
        lines += ["", f"**Incomplete:** {agg['n_missing_episodes']} of {agg['n_expected_episodes']} expected episodes "
                      f"have no complete attempt{' (degraded arm)' if agg.get('degraded') else ''}."]
    if agg.get("replicate_swing") is not None:
        lines += ["", f"Replicate swing (noise floor): {100 * agg['replicate_swing']:.1f} pts."]
    return "\n".join(lines) + "\n"


def read_episodes(run_dir: Path) -> list[dict]:
    """Every attempt in episodes.jsonl; a torn last line (a crash mid-write) is skipped."""
    path = run_dir / "episodes.jsonl"
    out = []
    for line in (path.read_text().splitlines() if path.exists() else []):
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def final_attempts(episodes: list[dict]) -> dict[tuple[str, int], dict]:
    """For each (case, run): the last complete attempt, or the last attempt if none completed."""
    final: dict[tuple[str, int], dict] = {}
    for ep in episodes:
        key = (ep["case_id"], ep.get("run", 0))
        prev = final.get(key)
        if prev is None or ep.get("error") is None or prev.get("error") is not None:
            final[key] = ep
    return final


def spend(episodes: list[dict], final: dict[tuple[str, int], dict]) -> dict[str, Any]:
    total = sum(ep.get("cost_usd") or 0.0 for ep in episodes)
    kept = sum(ep.get("cost_usd") or 0.0 for ep in final.values() if ep.get("error") is None)
    bases = {ep.get("cost_basis") for ep in episodes if ep.get("cost_basis")}
    return {"total_usd": total, "discarded_usd": total - kept,
            "basis": None if not bases else ("billed" if bases == {"billed"} else "estimated")}


def grade_run(run_dir: Path) -> dict[str, Any]:
    config = json.loads((run_dir / "config.json").read_text())
    cases = {c["id"]: c for c in map(json.loads, Path(config["cases_file"]).read_text().splitlines())}
    episodes = read_episodes(run_dir)
    final = final_attempts(episodes)
    grades = []
    for (cid, _run), ep in sorted(final.items()):
        g = grade_episode(cases[cid], ep)
        g["attempts"] = sum(1 for e in episodes if e["case_id"] == cid and e.get("run", 0) == _run)
        grades.append(g)
    (run_dir / "grades.jsonl").write_text("".join(json.dumps(g, default=str) + "\n" for g in grades))
    expected = len(config["case_ids"]) * config["runs"] if config.get("case_ids") else None
    agg = aggregate(grades, spend(episodes, final), expected)
    (run_dir / "summary.json").write_text(json.dumps(agg, indent=2, default=str) + "\n")
    (run_dir / "summary.md").write_text(summary_markdown(config, agg))
    return agg


if __name__ == "__main__":
    for d in sys.argv[1:]:
        print(summary_markdown(json.loads((Path(d) / "config.json").read_text()), grade_run(Path(d))))
