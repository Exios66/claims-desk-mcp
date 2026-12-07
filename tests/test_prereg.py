"""The pre-registration registry: every number has a reason, and the analysis code reads them rather than
hard-coding them (input/ideas/model-comparison-plan.md, Task 1)."""

from __future__ import annotations

import ast
import sys

import pytest

from claims_mcp.config import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT))

from evals.registry import prereg, prereg_leaves, roster

# Literals that are structure, not registered choices: halves and doubles in formulas, list indices, rounding
# places. A registered value equal to one of these can't be told apart from it by value.
STRUCTURAL = {0.0, 1.0, 2.0, 4.0}
# (file, value): a literal that equals a registered number by coincidence, and why it is not that number.
COINCIDENCES = {
    ("evals/run.py", 8.0): "--concurrency default (not a registered setting; equals rate_limit_base_s)",
    ("evals/experiments.py", 8.0): "--concurrency default (not a registered setting; equals rate_limit_base_s)",
    ("evals/experiments.py", 60.0): "heuristic cost estimate: tokens per case prompt (not a registered setting)",
}
CHECKED = ["evals/compare.py", "evals/run.py", "evals/experiments.py", "agent/backends/openai_compat.py"]


def test_every_leaf_has_a_value_and_a_reason():
    leaves = prereg_leaves()
    assert leaves
    for key, leaf in leaves.items():
        assert set(leaf) == {"value", "reason"}, key
        assert isinstance(leaf["reason"], str) and len(leaf["reason"]) > 10, key


def test_the_registered_statistics_are_mailroom_dojos():
    assert (prereg("statistics.n_boot"), prereg("statistics.seed"), prereg("statistics.alpha")) == (2000, 42, 0.05)


@pytest.mark.parametrize("path", CHECKED)
def test_no_registered_number_is_hard_coded(path):
    registered: dict[float, list[str]] = {}
    for key, leaf in prereg_leaves().items():
        v = leaf["value"]
        if isinstance(v, (int, float)) and not isinstance(v, bool) and float(v) not in STRUCTURAL:
            registered.setdefault(float(v), []).append(key)
    hits = []
    for node in ast.walk(ast.parse((REPO_ROOT / path).read_text())):
        if (isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool)
                and float(node.value) in registered and (path, float(node.value)) not in COINCIDENCES):
            hits.append(f"line {node.lineno}: {node.value} (registered as {', '.join(registered[float(node.value)])})")
    assert not hits, f"{path} hard-codes registered numbers; read them with evals.registry.prereg:\n" + "\n".join(hits)


def test_roster_is_consistent():
    r = roster()
    assert r.reference in r.ids and len(set(r.ids)) == len(r.ids)
    assert r.get(r.reference).ablation and len(r.ablation_ids) == 2
    assert set(r.c1_drop_order) <= set(r.ids) - {r.reference} - set(r.ablation_ids)
    for m in r.models:
        assert m.endpoint and m.provider_name and m.reason
        assert m.price_input > 0 and m.price_output > 0
        assert m.temperature in (None, 0)
