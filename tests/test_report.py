"""The report builds every figure and table from run folders (synthetic numbers here)."""

from __future__ import annotations

import json
import sys

import pytest

from claims_mcp.config import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT))
pytest.importorskip("matplotlib")

from evals.report import build, from_index

MODELS = {"claude-haiku-5-5": 0.004, "claude-sonnet-5-5": 0.05, "qwen3-8b": None}


def fake_run(root, name, model, ts, **cfg):
    d = root / name
    d.mkdir()
    m = {"mean": ts, "ci95": [ts - 0.05, min(1, ts + 0.05)]}
    summ = {"n_episodes": 30, "metrics": {k: m for k in ("task_success", "first_tool_correct", "sequence_correct",
                                                             "args_exact")},
            "by_slice": {"multi_step": {"task_success": ts, "ci95": [ts - 0.1, ts]}},
            "error_types": {"wrong_tool": 0.05, "wrong_argument": 0.04, "missed_call": 0.03, "extra_call": 0.02,
                            "failed_refusal": 0.0}}
    if MODELS[model]:
        summ["cost"] = {"total_usd": 1.0, "per_task_usd": MODELS[model], "per_success_usd": MODELS[model] / ts}
    config = {"model": model, "backend": "openai" if model == "qwen3-8b" else "anthropic", "descriptions": "full",
              "decoys": False, "result_format": "json", "wall_s": 600, **cfg}
    (d / "config.json").write_text(json.dumps(config))
    (d / "summary.json").write_text(json.dumps(summ))
    return name


def test_build_all_figures(tmp_path):
    res = tmp_path / "results"
    res.mkdir()
    idx = {e: {"question": e, "arms": []} for e in ("1-models", "2-descriptions", "3-toolbox", "4-results")}
    for model in MODELS:
        base = fake_run(res, f"{model}-b", model, 0.8)
        idx["1-models"]["arms"].append({"results": base})
        if model.startswith("claude"):
            idx["2-descriptions"]["arms"] += [{"results": base}, {"results": fake_run(res, f"{model}-t", model, 0.7,
                                                                                         descriptions="terse")}]
            idx["3-toolbox"]["arms"] += [{"results": base}, {"results": fake_run(res, f"{model}-d", model, 0.7,
                                                                                    decoys=True)}]
            idx["4-results"]["arms"] += [{"results": base}, {"results": fake_run(res, f"{model}-x", model, 0.75,
                                                                                    result_format="text")}]
    (res / "experiments.json").write_text(json.dumps(idx))
    out = tmp_path / "figs"
    made = build(from_index(res), out)
    assert set(made) == {"success-by-model", "error-types", "cost-vs-success", "descriptions", "toolbox-size",
                         "result-format", "results"}
    for stem in made:
        if stem != "results":
            assert (out / f"{stem}-light.svg").exists() and (out / f"{stem}-dark.svg").exists()
            assert "|" in (out / f"{stem}.md").read_text()
    assert "Qwen3-8B" in (out / "results.md").read_text()
