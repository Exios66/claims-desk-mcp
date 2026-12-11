"""Secondary outcomes S1-S7 and the exploratory failure breakdown (synthetic run folders)."""

from __future__ import annotations

import json
import sys

from claims_mcp.config import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT))

from evals.registry import roster
from evals.secondary import arms, classify, exploratory_markdown, secondary_markdown, write

SLICE_OF = ["single_lookup", "ambiguity", "no_tool"]


def grades(ok_until: int, *, slice_of=SLICE_OF) -> list[dict]:
    out = []
    for i in range(12):
        sl = slice_of[i % len(slice_of)]
        for k in range(3):
            ok = i < ok_until
            out.append({"case_id": f"c{i:02d}", "run": k, "slice": sl, "expects_tools": sl != "no_tool",
                        "integrity_failure": False, "task_success": ok, "task_success_lenient": ok,
                        "first_tool_correct": True, "over_called": False, "answer_parsed": ok,
                        "answer_correct": ok, "answer_correct_lenient": ok, "state_ok": True})
    return out


def summary(ts: float, *, cost: float, cached: int) -> dict:
    m = {"mean": ts, "ci95": [ts - 0.1, min(1.0, ts + 0.1)]}
    return {"n_episodes": 36, "metrics": {"task_success": m, "first_tool_correct": m,
                                          "refusal_precision": {"mean": 1.0, "tp": 3, "fp": 0}},
            "by_slice": {s: {"task_success": ts, "n_cases": 4} for s in SLICE_OF},
            "cost": {"total_usd": cost * 36, "discarded_usd": 0.0, "per_task_usd": cost, "per_success_usd": cost / ts},
            "usage": {"input_tokens": 100, "output_tokens": 10, "cache_read_tokens": cached, "cache_write_tokens": 0},
            "latency_s": {"p50": 1.0, "p95": 2.0}, "replicate_swing": 0.02, "validation_failure_rate": 0.0}


def make_results(tmp_path):
    r = roster()
    abl = next(m for m in r.ablation_ids if m != r.reference)
    cand = next(m for m in r.active_ids if m not in (r.reference, abl))
    res = tmp_path / "results"
    res.mkdir()
    idx = {"1-models": {"arms": []}, "3-toolbox": {"arms": []}, "4-results": {"arms": []}}

    def run(name, model, ok_until, cost, cached, **arm):
        (res / name).mkdir()
        (res / name / "grades.jsonl").write_text("".join(json.dumps(g) + "\n" for g in grades(ok_until)))
        (res / name / "summary.json").write_text(json.dumps(summary(max(ok_until / 12, 0.01), cost=cost,
                                                                    cached=cached)))
        a = {"model": model, "descriptions": "full", "decoys": False, "result_format": "json", "results": name,
             **arm}
        return a

    base = {m: run(f"{m.replace('/', '_')}-b", m, 12 if m == r.reference else 9, 0.001 if m == r.reference
                   else 0.0002, 0 if m == r.reference else 300) for m in dict.fromkeys([r.reference, cand, abl])}
    idx["1-models"]["arms"] = list(base.values())
    idx["3-toolbox"]["arms"] = [base[abl], run("abl-d", abl, 8, 0.0003, 0, decoys=True)]
    idx["4-results"]["arms"] = [base[abl], run("abl-x", abl, 9, 0.0002, 0, result_format="text")]
    (res / "experiments-test.json").write_text(json.dumps(idx))
    (res / "list-prices-2026-01-01.json").write_text(json.dumps({"read": "2026-01-01", "models": {
        cand: [{"provider": "Cheap", "tag": "cheap/int4", "input": 0.01, "output": 0.02}]}}))
    return res, r, cand


def test_no_test_index_writes_nothing(tmp_path):
    assert write(tmp_path, tmp_path / "out") == []


def test_secondary_tables(tmp_path):
    res, r, _ = make_results(tmp_path)
    all_arms = arms(res)
    assert all_arms[0]["model"] == r.reference and all_arms[0]["arm"] == ("full", False, "json")
    assert all(a["arm"] == ("full", False, "json") for a in all_arms[:3])  # baselines come first
    md = secondary_markdown(res)
    for head in ("S1 · Every metric", "S2, S3", "S4 · Task success by slice", "S5–S7"):
        assert head in md
    assert "0.01 / 0.02 (cheap/int4)" in md and "read 2026-01-01" in md
    assert "| 75.0 |" in md  # cached share is cache / (uncached input + cache): 300 / 400
    assert "0.20×" in md  # cost per task relative to the reference
    assert "over-calling, no_tool slice" in md
    # S2 on the multi_step slice: no such cases here, so the row shows no numbers rather than invented ones
    assert "multi_step slice | — | — | — | — |" in md


def test_paths_written(tmp_path):
    res, _, _ = make_results(tmp_path)
    paths = write(res, tmp_path / "out")
    assert [p.name for p in paths] == ["secondary.md", "exploratory-failures.md"]
    assert "Failed episodes" in paths[1].read_text()


def test_failure_causes_take_the_first_match():
    base = {"answer_parsed": True, "answer_correct": False, "answer_correct_lenient": False, "state_ok": True,
            "slice": "single_lookup"}
    assert classify(base) == "value"
    assert classify({**base, "answer_correct_lenient": True}) == "key"
    assert classify({**base, "answer_parsed": False}) == "no_answer"
    assert classify({**base, "answer_parsed": False, "slice": "ambiguity"}) == "no_answer_clarify"
    assert classify({**base, "answer_parsed": False, "state_ok": False}) == "state"
    assert classify({**base, "integrity_failure": True, "state_ok": False}) == "integrity"


def test_exploratory_counts_only_failed_baseline_episodes(tmp_path):
    res, _, _ = make_results(tmp_path)
    md = exploratory_markdown(res)
    row = next(line for line in md.splitlines() if line.startswith("| **Failed episodes**"))
    cells = [c.strip() for c in row.strip("|").split("|")][1:]
    assert cells[0] == "**0** of 36"  # the reference never fails
    assert cells[1] == "**9** of 36"  # three failing cases x three runs


def test_results_section_orders_confirmatory_secondary_exploratory():
    from evals.report import results_section

    made = ["confirmatory", "sensitivity-h1", "secondary", "exploratory-failures", "success-by-model",
            "error-types", "result-format"]
    text = results_section(made, {})
    order = [text.index(h) for h in ("### Confirmatory tests", "### Secondary outcomes", "### Exploratory")]
    assert order == sorted(order)
    assert text.index("figures/result-format.md") > text.index("### Secondary outcomes")
    assert text.index("figures/error-types.md") > text.index("### Exploratory")
    assert "Degraded arms (more than the registered share of episodes never completed): none." in text
