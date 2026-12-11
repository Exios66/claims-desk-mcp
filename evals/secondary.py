"""Pre-registered secondary outcomes S1-S7, and an exploratory failure breakdown, for the held-out test split.

The plan (input/ideas/model-comparison-plan.md, "Secondary outcomes") asks for these with 95% CIs and no
decisions. S8 and S9 are written by evals.compare (docs/figures/sensitivity-h1.md); this module writes the rest:

  S1  every metric in evals/grade.py METRICS, for every arm
  S2  H4 on the multi_step slice alone, with its MDE
  S3  H3 on task_success, and on over-calling in the no_tool slice
  S4  per-slice task success for every arm
  S5  billed cost per task and per success, discarded spend, ratio to the reference, cheapest-route list price
  S6  latency p50 and p95
  S7  replicate swing

  python -m evals.secondary        # -> docs/figures/secondary.md, docs/figures/exploratory-failures.md
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from evals.compare import ABLATIONS, BASE, METRICS, Metric, _arm, _index, _run_of, compare_grades, load_grades
from evals.registry import roster

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
OUT = ROOT / "docs" / "figures"
PRICES = "list-prices-*.json"

ARM_NAMES = {BASE: "baseline", ("terse", False, "json"): "one-line descriptions",
             ("full", True, "json"): "25 tools", ("full", False, "text"): "prose results"}
SLICES = ["single_lookup", "argument_extraction", "multi_step", "ambiguity", "permission", "confirmation",
          "no_tool", "distractor"]
S1_METRICS = [("task_success", "Task success", "pct"), ("task_success_lenient", "Task success, lenient keys (S9)",
                                                        "pct"),
              ("answer_parsed", "ANSWER line parsed", "pct"), ("answer_correct", "ANSWER correct", "pct"),
              ("first_tool_correct", "First tool right", "pct"), ("sequence_correct", "Tool sequence right", "pct"),
              ("args_exact", "Arguments exact", "pct"), ("args_field_accuracy", "Argument fields right", "pct"),
              ("clarification_rate", "ANSWER flags needs_clarification, ambiguity slice", "pct"),
              ("over_clarification_rate", "ANSWER flags needs_clarification, other slices", "pct"),
              ("over_calling_rate", "Called a tool on a no-tool case", "pct"),
              ("faked_change_rate", "Reported a change, expected state not reached", "pct"),
              ("calls_per_task", "Tool calls per task", "num"), ("redundant_calls_per_task", "Redundant calls per task",
                                                                 "num"),
              ("refusal_precision", "Refusal precision", "pct"), ("refusal_recall", "Refusal recall", "pct")]
# Simulated 80% MDE (plan, "Power, computed before data"), percentage points, at baselines 60 / 80 / 90%.
MDE = {"all": (9.0, 7.4, 5.5), "tool_using": (10.1, 8.2, 6.1), "multi_step": (19.8, 16.0, 11.7)}


def arms(results: Path) -> list[dict[str, Any]]:
    """Every test arm: model, arm tuple, run folder, summary. Baselines first, then ablations, in roster order."""
    index = _index(results, "test")
    seen, out = set(), []
    ids = roster().ids
    for exp in index:
        for a in index[exp]["arms"]:
            if not a.get("results") or a["results"] in seen:
                continue
            seen.add(a["results"])
            out.append({"model": a["model"], "arm": _arm(a), "run": a["results"],
                        "summary": json.loads((results / a["results"] / "summary.json").read_text())})
    out.sort(key=lambda x: (x["arm"] != BASE, list(ARM_NAMES).index(x["arm"]), ids.index(x["model"])
                            if x["model"] in ids else 99))
    return out


def label(model: str) -> str:
    m = roster().get(model)
    return m.label if m else model


def arm_label(a: dict) -> str:
    return label(a["model"]) + ("" if a["arm"] == BASE else f", {ARM_NAMES[a['arm']]}")


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{100 * x:.1f}"


def _ci(m: dict, kind: str = "pct") -> str:
    if not m or m.get("mean") is None:
        return "—"
    if kind == "num":
        s = f"{m['mean']:.2f}"
        return s + (f" ({m['ci95'][0]:.2f}–{m['ci95'][1]:.2f})" if m.get("ci95") else "")
    s = _pct(m["mean"])
    if m.get("ci95"):
        return s + f" ({_pct(m['ci95'][0])}–{_pct(m['ci95'][1])})"
    if "tp" in m:
        return s + f" ({m['tp']}/{m['tp'] + m.get('fp', m.get('fn', 0))})"
    return s


def _table(header: list[str], rows: list[list[str]]) -> str:
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(r) + " |" for r in rows])


def s1(all_arms: list[dict]) -> str:
    parts = []
    for title, group in (("Baseline arms (Experiment 1)", [a for a in all_arms if a["arm"] == BASE]),
                         ("Ablation arms (Experiments 2–4)", [a for a in all_arms if a["arm"] != BASE])):
        rows = [[name] + [_ci(a["summary"]["metrics"].get(key, {}), kind) for a in group]
                for key, name, kind in S1_METRICS]
        rows.append(["Validation failures per call (%)"] + [_pct(a["summary"].get("validation_failure_rate"))
                                                        for a in group])
        parts.append(f"**{title}.** Percent (95% CI over cases), or mean count.\n\n"
                     + _table(["Metric"] + [arm_label(a) for a in group], rows))
    return "\n\n".join(parts)


def _paired(results: Path, a_run: str, b_run: str, metric: Metric) -> str:
    c = compare_grades(load_grades(results / a_run), load_grades(results / b_run), metric)
    if c.delta is None:
        return "— | — | — | —"
    return (f"{c.n_pairs} | {100 * c.delta:+.1f} | [{100 * c.ci_lo:+.1f}, {100 * c.ci_hi:+.1f}] | "
            f"{100 * c.noise_floor:.1f}")


def s2_s3(results: Path) -> str:
    test = _index(results, "test")
    models = roster().ablation_ids
    over = Metric("over_called_no_tool", "over_called", lambda g: g.get("slice") == "no_tool",
                  "called a tool, no_tool slice")
    specs = [
        ("S2", "4-results", ABLATIONS[2][3], METRICS["task_success_multi_step"], "JSON − prose, task success, "
         "multi_step slice", f"MDE {MDE['multi_step'][2]:.0f}–{MDE['multi_step'][0]:.0f} pp"),
        ("S3", "3-toolbox", ABLATIONS[1][3], METRICS["task_success"], "8 − 25 tools, task success, all cases",
         f"MDE {MDE['all'][2]:.0f}–{MDE['all'][0]:.0f} pp"),
        ("S3", "3-toolbox", ABLATIONS[1][3], over, "8 − 25 tools, over-calling, no_tool slice "
         "(negative = fewer calls with 8 tools)", "8 cases"),
    ]
    rows = []
    for sid, exp, worse, metric, what, note in specs:
        for model in models:
            a, b = _run_of(test, exp, model, worse), _run_of(test, exp, model, BASE)
            if not (a and b):
                continue
            rows.append(f"| {sid} · {label(model)}: {what} | {_paired(results, a, b, metric)} | {note} |")
    return ("| Outcome | n | Δ (pp) | 95% CI (pp) | NF (pp) | Resolution |\n|---|---|---|---|---|---|\n"
            + "\n".join(rows) + "\n\nΔ is the baseline arm minus the ablation arm, paired by case (2,000 resamples, "
            "seed 42). Descriptive: no p-values, no Holm, no decisions. Resolution is the simulated 80%-power "
            "minimum detectable effect for that case set (plan, \"Power, computed before data\").")


def s4(all_arms: list[dict]) -> str:
    rows = []
    for a in all_arms:
        bs = a["summary"]["by_slice"]
        rows.append([arm_label(a)] + [_pct(bs.get(s, {}).get("task_success")) for s in SLICES])
    n = all_arms[0]["summary"]["by_slice"] if all_arms else {}
    return _table(["Arm"] + [f"{s.replace('_', ' ')} (n={n.get(s, {}).get('n_cases', '?')})" for s in SLICES], rows)


def _prices(results: Path) -> tuple[str, dict[str, Any]]:
    files = sorted(results.glob(PRICES))
    if not files:
        return "", {}
    d = json.loads(files[-1].read_text())
    return d.get("read", ""), d.get("models", {})


def s5_s7(results: Path, all_arms: list[dict]) -> str:
    read, prices = _prices(results)
    ref = roster().reference
    ref_cost = next((a["summary"]["cost"]["per_task_usd"] for a in all_arms
                     if a["model"] == ref and a["arm"] == BASE), None)
    rows = []
    for a in all_arms:
        s = a["summary"]
        c = s.get("cost") or {}
        ratio = (f"{c['per_task_usd'] / ref_cost:.2f}×" if ref_cost and c.get("per_task_usd") else "—")
        cheapest = "—"
        if a["arm"] == BASE and prices.get(a["model"]):
            e = min(prices[a["model"]], key=lambda e: (e["input"], e["output"]))
            cheapest = f"{e['input']:g} / {e['output']:g} ({e['tag']})"
        u = s.get("usage") or {}
        # input_tokens excludes the cached part (agent/backends/openai_compat.py).
        prompt = u.get("input_tokens", 0) + u.get("cache_read_tokens", 0)
        cached = u.get("cache_read_tokens", 0) / prompt if prompt else None
        lat = s.get("latency_s") or {}
        rows.append([arm_label(a), f"${c.get('total_usd', 0):.4f}", f"${c.get('discarded_usd', 0):.4f}",
                     f"${c['per_task_usd']:.5f}" if c.get("per_task_usd") else "—",
                     f"${c['per_success_usd']:.5f}" if c.get("per_success_usd") else "—", ratio,
                     _pct(cached), cheapest, f"{lat.get('p50', 0):.1f}", f"{lat.get('p95', 0):.1f}",
                     _pct(s.get("replicate_swing"))])
    return (_table(["Arm", "Billed", "Discarded", "Per task", "Per success", "Per task vs Haiku",
                    "Input cached % (exploratory)", "Cheapest route, list in / out", "p50 s", "p95 s",
                    "Swing (pp)"], rows)
            + f"\n\nS5: billed cost as OpenRouter reports it, over every attempt; *discarded* is spend on attempts "
            f"that were not scored. The cheapest route is the lowest list price (USD per million tokens) of any "
            f"tool-capable endpoint, read {read or 'n/a'}, for context only: the arms ran on the pinned endpoint. "
            "S6: latency per episode, seconds. S7: replicate swing, the largest difference in mean case success "
            "between two of an arm's three runs.")


def secondary_markdown(results: Path = RESULTS) -> str:
    all_arms = arms(results)
    return "\n\n".join([
        "<!-- Generated by `python -m evals.secondary`; do not edit by hand. -->",
        "Pre-registered secondary outcomes, held-out test split. 95% CIs, no decisions, no Holm correction. "
        "S8 and S9 are in the H1 section.",
        "#### S1 · Every metric, every arm", s1(all_arms),
        "#### S2, S3 · Ablations on other case sets and metrics", s2_s3(results),
        "#### S4 · Task success by slice (%)", s4(all_arms),
        "#### S5–S7 · Cost, latency, replicate swing", s5_s7(results, all_arms)]) + "\n"


# ---------------------------------------------------------------- exploratory

CAUSES = [
    ("integrity", "Integrity failure (excluded)", lambda g: g.get("integrity_failure")),
    ("stop", "Stopped early (max_turns, max_tokens, refusal)", lambda g: g.get("output_failure")
     and g.get("stop_reason") not in (None, "end_turn", "stop", "tool_use")),
    ("forbidden", "Called a forbidden tool, or a tool on a no-tool case", lambda g: g.get("forbidden_called")
     or g.get("over_called")),
    ("failed_refusal", "Should have refused; no refused flag", lambda g: g.get("failed_refusal")),
    ("state", "Database ended in the wrong state", lambda g: g.get("state_ok") is False),
    ("no_answer_clarify", "No ANSWER line, ambiguity slice", lambda g: not g.get("answer_parsed")
     and g.get("slice") == "ambiguity"),
    ("no_answer", "No ANSWER line, elsewhere", lambda g: not g.get("answer_parsed")),
    ("key", "ANSWER under another key, value right (rescued by S9)", lambda g: g.get("answer_correct_lenient")
     and not g.get("answer_correct")),
    ("value", "ANSWER with a wrong value or flag", lambda g: not g.get("answer_correct")),
]


def classify(g: dict) -> str:
    for key, _, test in CAUSES:
        if test(g):
            return key
    return "other"


def exploratory_markdown(results: Path = RESULTS) -> str:
    base = [a for a in arms(results) if a["arm"] == BASE]
    counts = {a["model"]: Counter(classify(g) for g in load_grades(results / a["run"])
                                  if not g.get("task_success")) for a in base}
    rows = []
    for key, name, _ in [*CAUSES, ("other", "Other", None)]:
        if any(counts[m][key] for m in counts):
            rows.append([name] + [str(counts[a["model"]][key] or "") for a in base])
    rows.append(["**Failed episodes**"] + [f"**{sum(counts[a['model']].values())}** of "
                                           f"{a['summary']['n_episodes']}" for a in base])
    return ("<!-- Generated by `python -m evals.secondary`; do not edit by hand. -->\n\n"
            "Exploratory: failed test episodes of the four baseline arms, each assigned to the first matching cause "
            "in the order listed, from the grade fields alone (no transcripts read). Because only the first match "
            "counts, each row is a lower bound for that cause.\n\n"
            + _table(["Cause"] + [label(a["model"]) for a in base], rows) + "\n")


def write(results: Path = RESULTS, out: Path = OUT) -> list[Path]:
    if not _index(results, "test"):
        return []
    out.mkdir(parents=True, exist_ok=True)
    paths = [out / "secondary.md", out / "exploratory-failures.md"]
    paths[0].write_text(secondary_markdown(results))
    paths[1].write_text(exploratory_markdown(results))
    return paths


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", type=Path, default=RESULTS)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    paths = write(args.results, args.out)
    print("\n".join(f"wrote {p}" for p in paths) or "no test-split index yet (results/experiments-test.json)")


if __name__ == "__main__":
    main()
