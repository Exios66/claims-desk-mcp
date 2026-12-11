"""The runner: retries, the spending cap, resume, and the held-out split guard (evals/run.py). No network."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from typing import ClassVar

import pytest

from claims_mcp.config import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT))

from agent.backends.oracle import OracleBackend
from evals import run as runner
from evals.registry import prereg

pytestmark = pytest.mark.anyio
CASES = [json.loads(line) for line in (REPO_ROOT / "evals" / "cases" / "dev.jsonl").read_text().splitlines()]
IDS = [c["id"] for c in CASES if c["oracle_calls"]][:3]


def args(tmp_path, **kw) -> argparse.Namespace:
    base = dict(backend="oracle", model="oracle", base_url=None, split="dev", runs=1, concurrency=1, effort="",
                strict=False, descriptions="full", result_format="json", max_turns=15, max_tokens=1000, decoys=False,
                cases=",".join(IDS), slice=None, limit=None, tag="", out=str(tmp_path / "run"), max_cost=None,
                retries=2, retry_delay=0.0, deviation=None)
    base.update(kw)
    return argparse.Namespace(**base)


class Flaky(OracleBackend):
    """Raises on the first attempt of each case, then behaves like the oracle."""

    seen: ClassVar[Counter] = Counter()

    async def step(self):
        if Flaky.seen[self.case["id"]] == 0:
            Flaky.seen[self.case["id"]] += 1
            raise RuntimeError("503 from upstream")
        return await super().step()


class Priced(OracleBackend):
    """The oracle, billed a fixed amount per model call."""

    async def step(self):
        s = await super().step()
        s.detail["cost_usd"] = 0.01
        return s


def episodes(out) -> list[dict]:
    return [json.loads(line) for line in (out / "episodes.jsonl").read_text().splitlines()]


async def test_retry_then_success_is_graded_on_the_success(tmp_path, monkeypatch):
    Flaky.seen = Counter()
    monkeypatch.setattr(runner, "make_backend", lambda a, case: Flaky(case))
    out = await runner.main_async(args(tmp_path))
    eps = episodes(out)
    assert len(eps) == 2 * len(IDS)
    assert {(e["attempt"], e["error"] is None) for e in eps} == {(0, False), (1, True)}
    assert all(e["error_kind"] == "exception" for e in eps if e["attempt"] == 0)
    grades = [json.loads(line) for line in (out / "grades.jsonl").read_text().splitlines()]
    assert [g["attempt"] for g in grades] == [1] * len(IDS) and all(g["task_success"] for g in grades)
    summary = json.loads((out / "summary.json").read_text())
    assert summary["complete"] and summary["integrity_failures"] == 0
    assert json.loads((out / "config.json").read_text())["status"] == "complete"


async def test_cost_stop_then_resume_completes_without_duplicates(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "make_backend", lambda a, case: Priced(case))
    out = await runner.main_async(args(tmp_path, max_cost=0.025))
    config = json.loads((out / "config.json").read_text())
    assert config["status"] == "stopped" and config["remaining_pairs"] > 0
    assert config["sessions"][0]["spent_usd"] <= 0.025 + 0.01  # at most one call past the check
    assert not json.loads((out / "summary.json").read_text())["complete"]
    assert {e["error_kind"] for e in episodes(out) if e["error"]} == {"budget"}

    await runner.resume_async(out, max_cost=None, concurrency=1, retry_delay=0.0)
    config = json.loads((out / "config.json").read_text())
    assert config["status"] == "complete" and config["remaining_pairs"] == 0 and len(config["sessions"]) == 2
    complete = Counter((e["case_id"], e["run"]) for e in episodes(out) if e["error"] is None)
    assert set(complete) == {(cid, 0) for cid in IDS} and set(complete.values()) == {1}
    summary = json.loads((out / "summary.json").read_text())
    assert summary["complete"]
    # Spend counts every attempt, the stopped ones included.
    assert summary["cost"]["total_usd"] == pytest.approx(sum(e["cost_usd"] or 0 for e in episodes(out)))


async def test_resume_refuses_a_changed_case_file(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "make_backend", lambda a, case: OracleBackend(case))
    out = await runner.main_async(args(tmp_path))
    config = json.loads((out / "config.json").read_text())
    config["cases_sha256"] = "0" * 64
    (out / "config.json").write_text(json.dumps(config))
    with pytest.raises(SystemExit, match="changed"):
        await runner.resume_async(out, max_cost=None, concurrency=1)


def test_test_split_guard(monkeypatch):
    a = argparse.Namespace(split="test", backend="openrouter", deviation=None)
    monkeypatch.setattr(runner, "git_commit", lambda: ("abc1234", True))
    with pytest.raises(SystemExit, match="uncommitted"):
        runner.guard_test_split(a)
    monkeypatch.setattr(runner, "git_commit", lambda: ("abc1234", False))
    monkeypatch.setattr(runner, "head_tags", lambda: [])
    with pytest.raises(SystemExit, match="prereg-v1"):
        runner.guard_test_split(a)
    a.deviation = "smoke test"
    assert runner.guard_test_split(a) == ["smoke test"]
    monkeypatch.setattr(runner, "head_tags", lambda: ["prereg-v1"])
    a.deviation = None
    assert runner.guard_test_split(a) == []
    assert runner.guard_test_split(argparse.Namespace(split="dev", backend="openrouter", deviation=None)) == []


class Broken(OracleBackend):
    """Every attempt fails, as a deterministically rejected request would."""

    async def step(self):
        raise RuntimeError("400 from upstream")


async def test_run_is_final_after_the_registered_resume_passes(tmp_path, monkeypatch):

    monkeypatch.setattr(runner, "make_backend", lambda a, case: Broken(case))
    out = await runner.main_async(args(tmp_path, retries=0))
    for _ in range(prereg("runs.resume_passes")):
        assert not json.loads((out / "config.json").read_text())["final"]
        await runner.resume_async(out, max_cost=None, concurrency=1, retries=0, retry_delay=0.0)
    config = json.loads((out / "config.json").read_text())
    assert config["final"] and config["status"] == "incomplete"
    assert len(episodes(out)) == len(IDS) * (1 + prereg("runs.resume_passes"))  # bounded re-attempts
    with pytest.raises(SystemExit, match="final"):
        await runner.resume_async(out, max_cost=None, concurrency=1)
    summary = json.loads((out / "summary.json").read_text())
    assert summary["degraded"] and summary["n_missing_episodes"] == len(IDS)


async def test_torn_last_line_does_not_swallow_the_next_attempt(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "make_backend", lambda a, case: Broken(case))
    out = await runner.main_async(args(tmp_path, retries=0))
    with (out / "episodes.jsonl").open("a") as f:
        f.write('{"case_id": "torn')  # a crash mid-write
    monkeypatch.setattr(runner, "make_backend", lambda a, case: OracleBackend(case))
    await runner.resume_async(out, max_cost=None, concurrency=1, retries=0)
    assert json.loads((out / "config.json").read_text())["status"] == "complete"


def test_paid_runs_need_a_cap_within_the_registered_total(monkeypatch):
    with pytest.raises(SystemExit, match="max-cost"):
        runner.session_cap("openrouter", None)
    total = prereg("budget.total_usd")
    monkeypatch.setattr(runner, "recorded_spend", lambda *a, **k: total - 0.5)
    assert runner.session_cap("openrouter", 4.0) == pytest.approx(0.5)
    monkeypatch.setattr(runner, "recorded_spend", lambda *a, **k: total)
    with pytest.raises(SystemExit, match="spent"):
        runner.session_cap("openrouter", 4.0)
    assert runner.session_cap("oracle", None) is None


def test_split_all_is_guarded_like_test(monkeypatch):
    monkeypatch.setattr(runner, "git_commit", lambda: ("abc1234", False))
    monkeypatch.setattr(runner, "head_tags", lambda: [])
    with pytest.raises(SystemExit, match="prereg-v1"):
        runner.guard_test_split(argparse.Namespace(split="all", backend="openrouter", deviation=None))
