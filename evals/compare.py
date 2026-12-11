"""Paired comparisons of two eval runs, and the confirmatory table of input/ideas/model-comparison-plan.md.

Statistics are mailroom-dojo's (packages/dojo/.../statistics/paired.py), ported without numpy/scipy:

  paired percentile bootstrap   per-case differences B - A, cases paired by ID in sorted order, resampled
                                n_boot times with random.Random(seed).randrange; bounds at sorted positions
                                lo = max(0, round(alpha/2 * B) - 1), hi = min(B - 1, round((1 - alpha/2) * B) - 1)
  exact McNemar                 on per-case majority pass/fail; p = min(1, 2 * BinomCDF(min flips)), 1 with no flips
  noise floor                   the larger of the two arms' replicate swings on the metric
  Holm                          within a family (added here: mailroom-dojo has none)

A case's value in an arm is the mean of its complete runs. Integrity failures (API/harness errors,
served-model mismatches) are never scored; a case with no complete run in either arm is left out of
both (mailroom-dojo "integrity excluded from both"). Every number comes from evals/prereg.yaml.

  python -m evals.compare results/A results/B --metric task_success
  python -m evals.compare --confirmatory          # results/experiments-test.json -> docs/figures/confirmatory.md
                                                  # (and sensitivity-h1.md, secondaries S8 and S9)
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals.grade import replicate_swing  # noqa: E402
from evals.registry import prereg, roster  # noqa: E402

RESULTS = ROOT / "results"
OUT = ROOT / "docs" / "figures"


# ---------------------------------------------------------------- metrics


@dataclass(frozen=True)
class Metric:
    name: str
    field: str
    filt: Callable[[dict], bool] | None
    label: str


METRICS: dict[str, Metric] = {m.name: m for m in [
    Metric("task_success", "task_success", None, "task success, all cases"),
    Metric("task_success_tool_using", "task_success", lambda g: bool(g.get("expects_tools")),
           "task success, tool-using cases"),
    Metric("first_tool_correct", "first_tool_correct", lambda g: bool(g.get("expects_tools")),
           "first tool right, tool-using cases"),
    Metric("task_success_multi_step", "task_success", lambda g: g.get("slice") == "multi_step",
           "task success, multi_step slice"),
    Metric("task_success_non_ambiguity", "task_success", lambda g: g.get("slice") != "ambiguity",
           "task success, all cases but the ambiguity slice"),
    Metric("task_success_lenient", "task_success_lenient", None,
           "task success, ANSWER keys matched by alias (evals/grade.py lenient_values)"),
]}

# Secondary H1 analyses: no Holm, no decision. S8 by deviation D3, S9 by deviation D4, both before any test data.
SENSITIVITY = [
    ("S8", "task_success_non_ambiguity",
     "H1 repeated without the ambiguity slice, to show how much that slice moves H1 (its dev cases had a generator "
     "flaw, corrected by D5 before any test data)."),
    ("S9", "task_success_lenient", "H1 repeated with ANSWER keys matched by a fixed alias rule (claim_count for count, "
                                   "expiry_date for date, amount for deductible, ...), written after the dev pilot."),
]


def load_grades(run_dir: Path) -> list[dict]:
    return [json.loads(line) for line in (Path(run_dir) / "grades.jsonl").read_text().splitlines() if line.strip()]


def case_runs(grades: list[dict], metric: Metric) -> tuple[dict[str, list[float]], set[str]]:
    """({case: values of its complete runs}, every case in scope, complete or not)."""
    values: dict[str, list[float]] = defaultdict(list)
    scope: set[str] = set()
    for g in grades:
        if metric.filt is not None and not metric.filt(g):
            continue
        scope.add(g["case_id"])
        if not g.get("integrity_failure") and g.get(metric.field) is not None:
            values[g["case_id"]].append(float(g[metric.field]))
    return dict(values), scope


# ---------------------------------------------------------------- statistics (mailroom-dojo)


def percentile_indices(n_boot: int, alpha: float) -> tuple[int, int]:
    lo = max(0, round((alpha / 2) * n_boot) - 1)
    hi = min(n_boot - 1, round((1 - alpha / 2) * n_boot) - 1)
    return lo, hi


def resample_means(values: list[float], n_boot: int, rng: random.Random) -> list[float]:
    n = len(values)
    return [math.fsum(values[i] for i in (rng.randrange(n) for _ in range(n))) / n for _ in range(n_boot)]


def paired_bootstrap(diffs: list[float], *, n_boot: int | None = None, alpha: float | None = None,
                     seed: int | None = None) -> tuple[float, float, float] | None:
    """(mean difference, CI low, CI high), each rounded to 4 places; None with fewer than two pairs."""
    n_boot = prereg("statistics.n_boot") if n_boot is None else n_boot
    alpha = prereg("statistics.alpha") if alpha is None else alpha
    seed = prereg("statistics.seed") if seed is None else seed
    if len(diffs) < 2:
        return None
    means = sorted(resample_means(diffs, n_boot, random.Random(seed)))
    lo, hi = percentile_indices(n_boot, alpha)
    return round(math.fsum(diffs) / len(diffs), 4), round(means[lo], 4), round(means[hi], 4)


def binom_cdf_half(k: int, n: int) -> float:
    return math.fsum(math.comb(n, i) for i in range(k + 1)) / 2**n


def mcnemar(pass_a: list[bool], pass_b: list[bool]) -> tuple[int, int, float]:
    """(a_only, b_only, exact two-sided p). a_only: right in A, wrong in B."""
    a_only = sum(a and not b for a, b in zip(pass_a, pass_b, strict=True))
    b_only = sum(b and not a for a, b in zip(pass_a, pass_b, strict=True))
    flips = a_only + b_only
    p = 1.0 if flips == 0 else min(1.0, 2.0 * binom_cdf_half(min(a_only, b_only), flips))
    return a_only, b_only, p


def holm(pvalues: list[float]) -> list[float]:
    """Holm-adjusted p-values, in the input order."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


# ---------------------------------------------------------------- one comparison


@dataclass
class Comparison:
    a: str
    b: str
    metric: str
    n_pairs: int
    excluded: list[str]
    mean_a: float | None
    mean_b: float | None
    delta: float | None  # B - A
    ci_lo: float | None
    ci_hi: float | None
    a_only: int
    b_only: int
    p: float
    noise_floor: float
    swing_a: float | None
    swing_b: float | None
    degraded: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compare_grades(grades_a: list[dict], grades_b: list[dict], metric: Metric, *, a: str = "A",
                   b: str = "B") -> Comparison:
    vals_a, scope_a = case_runs(grades_a, metric)
    vals_b, scope_b = case_runs(grades_b, metric)
    paired = sorted(set(vals_a) & set(vals_b))
    excluded = sorted((scope_a | scope_b) - set(paired))
    mean_a = {c: math.fsum(vals_a[c]) / len(vals_a[c]) for c in paired}
    mean_b = {c: math.fsum(vals_b[c]) / len(vals_b[c]) for c in paired}
    boot = paired_bootstrap([mean_b[c] - mean_a[c] for c in paired])
    majority = prereg("statistics.majority")
    a_only, b_only, p = mcnemar([mean_a[c] > majority for c in paired], [mean_b[c] > majority for c in paired])
    # The noise floor is measured on the same cases as the comparison.
    keep = set(paired)
    sa = replicate_swing([g for g in grades_a if g["case_id"] in keep], metric.field, metric.filt)
    sb = replicate_swing([g for g in grades_b if g["case_id"] in keep], metric.field, metric.filt)
    return Comparison(
        a=a, b=b, metric=metric.name, n_pairs=len(paired), excluded=excluded,
        mean_a=round(math.fsum(mean_a.values()) / len(paired), 4) if paired else None,
        mean_b=round(math.fsum(mean_b.values()) / len(paired), 4) if paired else None,
        delta=boot[0] if boot else None, ci_lo=boot[1] if boot else None, ci_hi=boot[2] if boot else None,
        a_only=a_only, b_only=b_only, p=p, noise_floor=max(sa or 0.0, sb or 0.0), swing_a=sa, swing_b=sb)


def compare_runs(a: Path, b: Path, metric: str) -> Comparison:
    c = compare_grades(load_grades(a), load_grades(b), METRICS[metric], a=Path(a).name, b=Path(b).name)
    for path in (a, b):
        s = Path(path) / "summary.json"
        if s.exists() and json.loads(s.read_text()).get("degraded"):
            c.degraded.append(Path(path).name)
    return c


# ---------------------------------------------------------------- decision rules (plan, "Decision rules")


def decide_superiority(c: Comparison, p_holm: float, *, ceiling: bool = False) -> str:
    """H2-H4. B is the arm predicted better."""
    if c.ci_lo is None or c.ci_hi is None:
        return "no data"
    if c.ci_lo > max(0.0, c.noise_floor) and p_holm < prereg("statistics.alpha"):
        return "supported"
    if ceiling:
        return "ceiling-limited"
    if c.ci_hi < prereg("statistics.sesoi"):
        return "refuted"
    return "inconclusive"


def decide_noninferiority(c: Comparison, p_holm: float) -> str:
    """H1. A is the reference, B the candidate; the rules are checked in the plan's order."""
    if c.ci_lo is None or c.ci_hi is None:
        return "no data"
    if c.ci_lo > -prereg("statistics.ni_margin"):
        return "non-inferior"
    if c.ci_hi < 0 and p_holm < prereg("statistics.alpha"):
        return "inferior"
    return "inconclusive"


def superior_flag(c: Comparison) -> bool:
    return c.ci_lo is not None and c.ci_lo > max(0.0, c.noise_floor)


# ---------------------------------------------------------------- the confirmatory family

# (family, experiment, metric, arm predicted worse (A), arm predicted better (B)); arms as (descriptions, decoys,
# result_format). H1 is built from the roster.
BASE = ("full", False, "json")
ABLATIONS = [
    ("H2", "2-descriptions", "task_success", ("terse", False, "json"), BASE),
    ("H3", "3-toolbox", "first_tool_correct", ("full", True, "json"), BASE),
    ("H4", "4-results", "task_success_tool_using", ("full", False, "text"), BASE),
]


def _arm(a: dict) -> tuple:
    return (a["descriptions"], bool(a["decoys"]), a["result_format"])


def _index(results: Path, split: str) -> dict[str, Any]:
    path = results / f"experiments-{split}.json"
    return json.loads(path.read_text()) if path.exists() else {}


def _run_of(index: dict, exp: str, model: str, arm: tuple) -> str | None:
    for a in index.get(exp, {}).get("arms", []):
        if a["model"] == model and _arm(a) == arm:
            return a.get("results")
    return None


def ceiling_flags(results: Path) -> dict[tuple[str, str], float]:
    """{(family, model): dev-pilot score} for ablation models at or above the ceiling on the family's metric."""
    dev = _index(results, "dev")
    out = {}
    for fam, _exp, metric, _a, _b in ABLATIONS:
        for model in roster().ablation_ids:
            run = _run_of(dev, "1-models", model, BASE)
            if not run:
                continue
            m = METRICS[metric]
            vals, _ = case_runs(load_grades(results / run), m)
            if vals:
                score = math.fsum(math.fsum(v) / len(v) for v in vals.values()) / len(vals)
                if score >= prereg("statistics.ceiling"):
                    out[(fam, model)] = score
    return out


@dataclass
class Row:
    family: str
    model: str
    test: str
    comparison: Comparison | None
    p_holm: float | None = None
    decision: str = "not run"
    note: str = ""


def confirmatory(results: Path = RESULTS) -> list[Row]:
    test = _index(results, "test")
    r = roster()
    rows: list[Row] = []
    for model in r.active_ids:  # models dropped by rule C1 are not in the family, so Holm's m shrinks with them
        if model == r.reference:
            continue
        a, b = _run_of(test, "1-models", r.reference, BASE), _run_of(test, "1-models", model, BASE)
        cmp = compare_runs(results / a, results / b, "task_success") if a and b else None
        rows.append(Row("H1", model, f"{r.get(model).label} vs {r.get(r.reference).label}, task success", cmp))
    for fam, exp, metric, worse, better in ABLATIONS:
        for model in r.ablation_ids:
            a, b = _run_of(test, exp, model, worse), _run_of(test, exp, model, better)
            cmp = compare_runs(results / a, results / b, metric) if a and b else None
            rows.append(Row(fam, model, f"{r.get(model).label}: {METRICS[metric].label}", cmp))
    ceilings = ceiling_flags(results)
    for fam in sorted({row.family for row in rows}):
        fam_rows = [row for row in rows if row.family == fam]
        done = [row for row in fam_rows if row.comparison is not None]
        if len(done) < len(fam_rows):
            # Holm needs the whole family; until every test has run, nothing in it is decided.
            for row in done:
                row.decision, row.note = "family incomplete", "Holm needs every test in the family"
            continue
        for row, ph in zip(done, holm([row.comparison.p for row in done]), strict=True):
            row.p_holm = ph
            c = row.comparison
            if fam == "H1":
                row.decision = decide_noninferiority(c, ph)
                notes = []
                if superior_flag(c):
                    notes.append("also superior (no decision)")
                if row.decision == "non-inferior" and c.ci_hi is not None and c.ci_hi < 0 and ph < prereg(
                        "statistics.alpha"):
                    notes.append("worse than the reference, within the margin")
                row.note = "; ".join(notes)
            else:
                ceiling = (fam, row.model) in ceilings
                row.decision = decide_superiority(c, ph, ceiling=ceiling)
                notes = []
                if ceiling:
                    notes.append(f"ceiling: dev pilot {100 * ceilings[(fam, row.model)]:.1f}%")
                if row.decision == "supported" and c.ci_hi is not None and c.ci_hi < prereg("statistics.sesoi"):
                    notes.append("smaller than the smallest effect of interest")
                row.note = "; ".join(notes)
            if c.degraded:
                row.note = "; ".join(filter(None, [row.note, "degraded: " + ", ".join(c.degraded)]))
    return rows


def sensitivity_h1(results: Path = RESULTS, metric: str = "task_success_non_ambiguity",
                   family: str = "S8") -> list[Row]:
    """A secondary H1 analysis (SENSITIVITY): each candidate against the reference on `metric`. Δ and CI only: no
    Holm, no decision, and it never changes an H1 decision."""
    test = _index(results, "test")
    r = roster()
    rows = []
    for model in r.active_ids:
        if model == r.reference:
            continue
        a, b = _run_of(test, "1-models", r.reference, BASE), _run_of(test, "1-models", model, BASE)
        cmp = compare_runs(results / a, results / b, metric) if a and b else None
        rows.append(Row(family, model, f"{r.get(model).label} vs {r.get(r.reference).label}, {METRICS[metric].label}",
                        cmp, decision="no decision (secondary)" if cmp else "not run"))
    return rows


def sensitivity_markdown(rows: list[Row], note: str = "") -> str:
    r = roster()
    lines = ["| Candidate vs {ref} | n | Δ (pp) | 95% CI (pp) | NF (pp) | Lower bound above −{m:.0f} pp? |".format(
        ref=r.get(r.reference).label, m=100 * prereg("statistics.ni_margin")), "|---|--:|--:|--:|--:|---|"]
    for row in rows:
        c = row.comparison
        if c is None:
            lines.append(f"| {_label(row.model)} | — | — | — | — | not run |")
            continue
        ci = "—" if c.ci_lo is None else f"[{_pp(c.ci_lo)},\u00a0{_pp(c.ci_hi)}]"
        within = "—" if c.ci_lo is None else ("yes" if c.ci_lo > -prereg("statistics.ni_margin") else "no")
        lines.append(f"| {_label(row.model)} | {c.n_pairs} | {_pp(c.delta)} | {ci} | {100 * c.noise_floor:.1f} "
                     f"| {within} |")
    return "\n".join(lines) + (
        f"\n\n{note} Descriptive only: no Holm correction and no decision; the confirmatory H1 decisions stand as "
        "graded (strict grading, all cases).\n")


def _label(model: str) -> str:
    try:
        return roster().get(model).label
    except (KeyError, AttributeError):
        return model


def _p(x: float | None) -> str:
    return "—" if x is None else ("<0.001" if x < 0.001 else f"{x:.3f}")


def _pp(x: float | None) -> str:
    return "—" if x is None else f"{100 * x:+.1f}"


# What each family measures, for the table's footnote (the per-row label carries only the comparison).
FAMILY_METRIC = {"H1": "task success, all cases, candidate minus the reference",
                 "H2": "task success, all cases, full minus one-line descriptions",
                 "H3": "first tool right, tool-using cases, 8 minus 25 tools",
                 "H4": "task success, tool-using cases, JSON minus prose results"}


def confirmatory_markdown(rows: list[Row]) -> str:
    r = roster()
    ref = r.get(r.reference).label
    lines = ["| Test | Model | n | Δ (pp) | 95% CI (pp) | NF (pp) | p (Holm) | Decision |",
             "|---|---|--:|--:|--:|--:|--:|---|"]
    for row in rows:
        c = row.comparison
        model = _label(row.model) + (f" vs {ref}" if row.family == "H1" else "")
        if c is None:
            lines.append(f"| {row.family} | {model} | — | — | — | — | — | not run |")
            continue
        ci = "—" if c.ci_lo is None else f"[{_pp(c.ci_lo)},\u00a0{_pp(c.ci_hi)}]"
        decision = f"**{row.decision}**" + (f"<br><small>{row.note}</small>" if row.note else "")
        lines.append(f"| {row.family} | {model} | {c.n_pairs} | {_pp(c.delta)} | {ci} | {100 * c.noise_floor:.1f} "
                     f"| {_p(c.p)}\u00a0({_p(row.p_holm)}) | {decision} |")
    ni = 100 * prereg("statistics.ni_margin")
    sesoi = 100 * prereg("statistics.sesoi")
    measures = "; ".join(f"{fam}: {what}" for fam, what in FAMILY_METRIC.items() if any(x.family == fam for x in rows))
    return "\n".join(lines) + (
        f"\n\nWhat each Δ measures — {measures}. "
        f"In every case the arm predicted better comes first; Δ is in percentage points of per-case success. "
        f"CI: paired percentile bootstrap, {prereg('statistics.n_boot')} resamples, seed "
        f"{prereg('statistics.seed')}. p: exact McNemar on majority pass/fail, with the Holm-adjusted value (within "
        f"each family) in brackets. NF: noise floor. H1 non-inferiority margin −{ni:.0f} pp; H2–H4 smallest effect "
        f"of interest +{sesoi:.0f} pp.\n")


def write_confirmatory(results: Path = RESULTS, out: Path = OUT) -> Path | None:
    rows = confirmatory(results)
    if not any(row.comparison for row in rows):
        return None
    out.mkdir(parents=True, exist_ok=True)
    path = out / "confirmatory.md"
    path.write_text("Confirmatory tests, held-out test split (pre-registered in input/ideas/"
                    "model-comparison-plan.md).\n\n" + confirmatory_markdown(rows))
    (out / "confirmatory.json").write_text(json.dumps(
        [{"family": r.family, "model": r.model, "test": r.test, "p_holm": r.p_holm, "decision": r.decision,
          "note": r.note, "comparison": r.comparison.to_dict() if r.comparison else None} for r in rows],
        indent=2) + "\n")
    sections, records = [], []
    for fam, metric, note in SENSITIVITY:
        sens = sensitivity_h1(results, metric, fam)
        sections.append(f"#### {fam}\n\n" + sensitivity_markdown(sens, f"Secondary analysis {fam}: {note}"))
        records += [{"family": r.family, "model": r.model, "test": r.test,
                     "comparison": r.comparison.to_dict() if r.comparison else None} for r in sens]
    if any(rec["comparison"] for rec in records):
        (out / "sensitivity-h1.md").write_text("Secondary H1 analyses, held-out test split (no decisions).\n\n"
                                               + "\n".join(sections))
        (out / "sensitivity-h1.json").write_text(json.dumps(records, indent=2) + "\n")
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="*", type=Path, help="two run folders: A (reference / predicted worse) then B")
    ap.add_argument("--metric", default="task_success", choices=sorted(METRICS))
    ap.add_argument("--confirmatory", action="store_true", help="write docs/figures/confirmatory.md")
    ap.add_argument("--results", type=Path, default=RESULTS)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    if args.confirmatory:
        path = write_confirmatory(args.results, args.out)
        print(f"wrote {path}" if path else "no test-split comparisons yet (results/experiments-test.json)")
        return
    if len(args.runs) != 2:
        ap.error("give two run folders, or --confirmatory")
    c = compare_runs(args.runs[0], args.runs[1], args.metric)
    print(json.dumps(c.to_dict(), indent=2))


if __name__ == "__main__":
    main()
