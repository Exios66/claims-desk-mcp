"""Paired comparisons and the pre-registered decision rules (evals/compare.py)."""

from __future__ import annotations

import json
import random
import sys

import pytest

from claims_mcp.config import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT))

from evals.compare import (
    METRICS,
    Comparison,
    compare_grades,
    confirmatory,
    decide_noninferiority,
    decide_superiority,
    holm,
    mcnemar,
    paired_bootstrap,
    percentile_indices,
    sensitivity_h1,
)
from evals.registry import prereg, roster


def grades(pattern: dict[str, list[bool | None]], **extra) -> list[dict]:
    """{case: [run0, run1, ...]}; None marks an integrity failure."""
    out = []
    for cid, runs in pattern.items():
        for r, ok in enumerate(runs):
            out.append({"case_id": cid, "run": r, "slice": "single_lookup", "expects_tools": True,
                        "integrity_failure": ok is None, "task_success": bool(ok), "first_tool_correct": bool(ok),
                        **extra})
    return out


def test_identical_runs_give_zero_and_p_one():
    g = grades({f"c{i}": [i % 3 == 0] * 3 for i in range(30)})
    c = compare_grades(g, g, METRICS["task_success"])
    assert (c.delta, c.ci_lo, c.ci_hi, c.p, c.a_only, c.b_only) == (0.0, 0.0, 0.0, 1.0, 0, 0)
    assert c.noise_floor == 0.0


def test_known_shift_has_the_right_sign():
    a = grades({f"c{i}": [i < 10] * 3 for i in range(30)})
    b = grades({f"c{i}": [i < 20] * 3 for i in range(30)})
    c = compare_grades(a, b, METRICS["task_success"])
    assert c.delta == pytest.approx(10 / 30, abs=1e-4)
    assert c.ci_lo > 0 and c.b_only == 10 and c.a_only == 0 and c.p < 0.01
    back = compare_grades(b, a, METRICS["task_success"])
    assert back.delta == -c.delta and back.ci_hi < 0


def test_matches_mailroom_dojo_numbers():
    """Inputs and outputs from mailroom-dojo's paired_bootstrap_delta and outcome_flip_test, run on the same data."""
    rng = random.Random(7)
    a = {f"c{i:03d}": rng.choice([0, 1 / 3, 2 / 3, 1]) for i in range(102)}
    b = {k: min(1, v + rng.choice([0, 0, 1 / 3])) for k, v in a.items()}
    ids = sorted(a)
    assert paired_bootstrap([b[k] - a[k] for k in ids]) == (0.0719, 0.0458, 0.098)
    assert mcnemar([a[k] > 0.5 for k in ids], [b[k] > 0.5 for k in ids]) == (0, 7, 0.015625)


@pytest.mark.parametrize(("n_boot", "alpha", "expected"),
                         [(2000, 0.05, (49, 1949)), (20, 0.05, (0, 19)), (100, 0.05, (1, 97)), (1000, 0.1, (49, 949))])
def test_percentile_indices_match_mailroom_dojo(n_boot, alpha, expected):
    assert percentile_indices(n_boot, alpha) == expected


def test_mcnemar_exact():
    assert mcnemar([False] * 6, [True] * 6) == (0, 6, pytest.approx(2 / 64))
    assert mcnemar([True, False], [False, True])[2] == 1.0


def test_holm_order_and_monotonicity():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm([0.5]) == [0.5]
    assert holm([0.001, 0.9, 0.02, 0.03]) == pytest.approx([0.004, 0.9, 0.06, 0.06])


def cmp(lo: float, hi: float, nf: float = 0.0) -> Comparison:
    return Comparison("a", "b", "task_success", 102, [], 0.8, 0.8, (lo + hi) / 2, lo, hi, 0, 0, 0.5, nf, nf, nf)


def test_noninferiority_boundaries():
    margin = prereg("statistics.ni_margin")
    assert decide_noninferiority(cmp(-margin + 0.0001, 0.05), 1.0) == "non-inferior"
    assert decide_noninferiority(cmp(-margin, 0.05), 1.0) == "inconclusive"  # strictly above the margin
    assert decide_noninferiority(cmp(-0.2, -0.01), 0.01) == "inferior"
    assert decide_noninferiority(cmp(-0.2, -0.01), 0.06) == "inconclusive"  # Holm p must also be below alpha
    assert decide_noninferiority(cmp(-0.2, 0.0), 0.01) == "inconclusive"  # the upper bound must be below zero


def test_superiority_rules_and_ceiling():
    sesoi = prereg("statistics.sesoi")
    assert decide_superiority(cmp(0.03, 0.12, nf=0.02), 0.01) == "supported"
    assert decide_superiority(cmp(0.01, 0.12, nf=0.02), 0.01) == "inconclusive"  # below the noise floor
    assert decide_superiority(cmp(0.03, 0.12), 0.06) == "inconclusive"  # Holm p too high
    assert decide_superiority(cmp(-0.05, sesoi - 0.001), 0.5) == "refuted"
    assert decide_superiority(cmp(-0.05, sesoi - 0.001), 0.5, ceiling=True) == "ceiling-limited"
    assert decide_superiority(cmp(0.03, 0.12, nf=0.02), 0.01, ceiling=True) == "supported"


def test_integrity_failures_are_excluded_from_both_arms():
    a = grades({"c1": [True] * 3, "c2": [None, None, None], "c3": [False, None, False]})
    b = grades({"c1": [True] * 3, "c2": [True] * 3, "c3": [True] * 3})
    c = compare_grades(a, b, METRICS["task_success"])
    assert c.n_pairs == 2 and c.excluded == ["c2"]
    assert c.mean_a == 0.5 and c.mean_b == 1.0  # c3 counts in A on its two complete runs


def test_metric_filters_tool_using_cases():
    a = grades({"t": [True] * 3}) + grades({"n": [False] * 3}, expects_tools=False)
    c = compare_grades(a, a, METRICS["task_success_tool_using"])
    assert c.n_pairs == 1


def write_run(root, name: str, model: str, pattern: dict, *, descriptions="full", decoys=False, fmt="json"):
    d = root / name
    d.mkdir()
    (d / "grades.jsonl").write_text("".join(json.dumps(g) + "\n" for g in grades(pattern)))
    (d / "summary.json").write_text(json.dumps({"complete": True, "degraded": False}))
    return {"model": model, "descriptions": descriptions, "decoys": decoys, "result_format": fmt, "results": name}


def test_confirmatory_decides_every_registered_test(tmp_path):
    r = roster()
    good = {f"c{i}": [True] * 3 for i in range(60)}
    worse = {f"c{i}": [i >= 20] * 3 for i in range(60)}
    idx: dict = {e: {"arms": []} for e in ("1-models", "2-descriptions", "3-toolbox", "4-results")}
    for m in r.ids:
        idx["1-models"]["arms"].append(write_run(tmp_path, f"{m.replace('/', '_')}-base", m, good))
    for m in r.ablation_ids:
        slug = m.replace("/", "_")
        idx["2-descriptions"]["arms"].append(write_run(tmp_path, f"{slug}-t", m, worse, descriptions="terse"))
        idx["3-toolbox"]["arms"].append(write_run(tmp_path, f"{slug}-d", m, good, decoys=True))
        idx["4-results"]["arms"].append(write_run(tmp_path, f"{slug}-x", m, worse, fmt="text"))
        for e in ("2-descriptions", "3-toolbox", "4-results"):
            idx[e]["arms"].append({**idx["1-models"]["arms"][r.ids.index(m)]})
    (tmp_path / "experiments-test.json").write_text(json.dumps(idx))
    rows = confirmatory(tmp_path)
    # H1: every active candidate against the reference; H2-H4: one test per ablation model each (9 since D3)
    assert len(rows) == (len(r.active_ids) - 1) + 3 * len(r.ablation_ids) == 9
    by = {(row.family, row.model): row.decision for row in rows}
    assert all(by[("H1", m)] == "non-inferior" for m in r.ids if m != r.reference)
    assert all(by[("H2", m)] == "supported" for m in r.ablation_ids)
    assert all(by[("H3", m)] == "refuted" for m in r.ablation_ids)
    assert all(by[("H4", m)] == "supported" for m in r.ablation_ids)


def test_incomplete_family_is_not_decided(tmp_path):
    r = roster()
    idx = {"1-models": {"arms": [write_run(tmp_path, "ref", r.reference, {"c": [True] * 3}),
                                 write_run(tmp_path, "one", r.ids[1], {"c": [True] * 3})]}}
    (tmp_path / "experiments-test.json").write_text(json.dumps(idx))
    rows = [row for row in confirmatory(tmp_path) if row.family == "H1"]
    assert {row.decision for row in rows} == {"family incomplete", "not run"}


def test_sensitivity_h1_leaves_out_the_ambiguity_slice_and_decides_nothing(tmp_path):
    r = roster()
    cand = next(m for m in r.active_ids if m != r.reference)
    ref = [{"case_id": f"c{i}", "run": k, "slice": "ambiguity" if i < 10 else "single_lookup", "expects_tools": True,
            "integrity_failure": False, "task_success": True, "first_tool_correct": True}
           for i in range(40) for k in range(3)]
    # the candidate fails only the ten ambiguity cases
    other = [{**g, "task_success": g["slice"] != "ambiguity"} for g in ref]
    for name, gs in (("ref", ref), ("cand", other)):
        (tmp_path / name).mkdir()
        (tmp_path / name / "grades.jsonl").write_text("".join(json.dumps(g) + "\n" for g in gs))
        (tmp_path / name / "summary.json").write_text(json.dumps({"complete": True, "degraded": False}))
    arms = [{"model": m, "descriptions": "full", "decoys": False, "result_format": "json", "results": n}
            for m, n in ((r.reference, "ref"), (cand, "cand"))]
    (tmp_path / "experiments-test.json").write_text(json.dumps({"1-models": {"arms": arms}}))
    strict = next(row for row in confirmatory(tmp_path) if row.model == cand)
    sens = next(row for row in sensitivity_h1(tmp_path) if row.model == cand)
    assert strict.comparison.delta == pytest.approx(-0.25) and strict.comparison.n_pairs == 40
    assert sens.comparison.delta == 0 and sens.comparison.n_pairs == 30
    assert sens.family == "S8" and sens.p_holm is None and "no decision" in sens.decision


def test_write_confirmatory_writes_both_secondary_h1_analyses(tmp_path):
    from evals.compare import write_confirmatory

    r = roster()
    cand = next(m for m in r.active_ids if m != r.reference)
    ref = [{"case_id": f"c{i}", "run": k, "slice": "single_lookup", "expects_tools": True, "integrity_failure": False,
            "task_success": True, "task_success_lenient": True, "first_tool_correct": True}
           for i in range(30) for k in range(3)]
    # the candidate fails ten cases strictly, but only on the key name, so S9 sees no difference
    other = [{**g, "task_success": int(g["case_id"][1:]) >= 10} for g in ref]
    for name, gs in (("ref", ref), ("cand", other)):
        (tmp_path / name).mkdir()
        (tmp_path / name / "grades.jsonl").write_text("".join(json.dumps(g) + "\n" for g in gs))
        (tmp_path / name / "summary.json").write_text(json.dumps({"complete": True, "degraded": False}))
    arms = [{"model": m, "descriptions": "full", "decoys": False, "result_format": "json", "results": n}
            for m, n in ((r.reference, "ref"), (cand, "cand"))]
    (tmp_path / "experiments-test.json").write_text(json.dumps({"1-models": {"arms": arms}}))
    write_confirmatory(tmp_path, tmp_path / "out")
    recs = {(x["family"], x["model"]): x for x in json.loads((tmp_path / "out" / "sensitivity-h1.json").read_text())}
    assert recs[("S9", cand)]["comparison"]["delta"] == 0
    assert recs[("S8", cand)]["comparison"]["delta"] == pytest.approx(-1 / 3, abs=1e-4)
    text = (tmp_path / "out" / "sensitivity-h1.md").read_text()
    assert "## S8" in text and "## S9" in text
