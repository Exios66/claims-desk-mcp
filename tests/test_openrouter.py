"""OpenRouter path: request fields, reasoning passed back, reported cost, spend-cap guards. No network."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from claims_mcp.config import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT))

from agent.backends.openai_compat import OPENROUTER_BASE_URL, OpenAICompatBackend, is_openrouter
from agent.harness import HarnessOptions, run_episode
from agent.prices import episode_cost
from evals.grade import grade_episode

pytestmark = pytest.mark.anyio
CASES = {c["id"]: c for c in map(json.loads, (REPO_ROOT / "evals" / "cases" / "all.jsonl").read_text().splitlines())}


class FakeToolCall(SimpleNamespace):
    def model_dump(self, exclude_none: bool = False) -> dict:
        return {"id": self.id, "type": "function",
                "function": {"name": self.function.name, "arguments": self.function.arguments}}


def response(content: str, calls: list[tuple[str, dict]] | None = None, *, cost: float | None = 0.001,
              reasoning: list | None = None, provider: str = "Fake") -> SimpleNamespace:
    tcs = [FakeToolCall(id=f"call_{i}", function=SimpleNamespace(name=n, arguments=json.dumps(a)))
           for i, (n, a) in enumerate(calls or [])]
    msg = SimpleNamespace(content=content, tool_calls=tcs or None, reasoning_details=reasoning)
    usage = SimpleNamespace(prompt_tokens=1000, completion_tokens=200, cost=cost,
                            completion_tokens_details=SimpleNamespace(reasoning_tokens=120))
    finish = "tool_calls" if tcs else "stop"
    return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason=finish)], usage=usage,
                           provider=provider)


class FakeClient:
    """Replays scripted responses and records each request."""

    def __init__(self, responses: list[SimpleNamespace]):
        self.responses = list(responses)
        self.requests: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def create(self, **kwargs):
        self.requests.append(json.loads(json.dumps(kwargs, default=lambda o: o.__dict__)))
        return self.responses.pop(0)


def backend(client: FakeClient, **kw) -> OpenAICompatBackend:
    return OpenAICompatBackend("some/model", base_url=OPENROUTER_BASE_URL, client=client, **kw)


def test_openrouter_request_fields():
    b = backend(FakeClient([]), reasoning_effort="medium", providers=["anthropic"])
    assert b.request_extras() == {
        "usage": {"include": True}, "reasoning": {"effort": "medium"},
        "provider": {"require_parameters": True, "order": ["anthropic"], "allow_fallbacks": False}}


def test_unpinned_still_requires_tool_support():
    assert backend(FakeClient([])).request_extras()["provider"] == {"require_parameters": True}


def test_vllm_endpoint_gets_no_openrouter_fields():
    b = OpenAICompatBackend("qwen3-8b", base_url="https://example.modal.run/v1", client=FakeClient([]),
                            reasoning_effort="medium")
    assert b.request_extras() == {}


async def test_episode_records_reported_cost_reasoning_and_provider():
    case = CASES["single_lookup-001"]
    oracle = case["oracle_calls"]
    answer = "ANSWER: " + json.dumps(case["answer"])
    details = [{"type": "reasoning.text", "text": "look it up", "signature": "sig"}]
    client = FakeClient([
        response("", [(c["name"], c["arguments"]) for c in oracle], cost=0.0004, reasoning=details),
        response(f"Done.\n{answer}", cost=0.0002),
    ])
    ep = await run_episode(case, backend(client, reasoning_effort="medium"), HarnessOptions())
    assert ep["error"] is None
    # Reasoning blocks from turn 1 go back unchanged in the turn-2 request.
    assistant = [m for m in client.requests[1]["messages"] if m["role"] == "assistant"]
    assert assistant[0]["reasoning_details"] == details
    assert client.requests[0]["extra_body"]["reasoning"] == {"effort": "medium"}
    u = ep["usage"]
    assert u["model_calls"] == 2 and u["cost_reported_calls"] == 2 and u["reasoning_tokens"] == 240
    assert episode_cost("some/model", u) == pytest.approx(0.0006)
    assert ep["turns"][0]["provider"] == "Fake"
    assert grade_episode(case, ep)["task_success"]


async def test_missing_reported_cost_falls_back_or_is_unknown():
    case = CASES["no_tool-001"]
    client = FakeClient([response("Sure.\nANSWER: {}", cost=None)])
    ep = await run_episode(case, backend(client), HarnessOptions())
    u = ep["usage"]
    assert u["cost_reported_calls"] == 0
    assert episode_cost("your/luna-model", u) is None  # not in the price table: unknown
    assert episode_cost("qwen/qwen4-35b-a3b", u) == pytest.approx((1000 * 0.06 + 200 * 0.36) / 1e6)


def test_no_tokens_costs_nothing():
    assert episode_cost("your/luna-model", {"input_tokens": 0, "output_tokens": 0}) == 0.0


def test_call_without_usage_data_is_unknown_cost():
    usage = {"input_tokens": 1000, "output_tokens": 200, "model_calls": 2, "cost_reported_calls": 0,
             "unreported_input_tokens": 1000, "unreported_output_tokens": 200, "unaccounted_calls": 1}
    assert episode_cost("qwen/qwen4-35b-a3b", usage) is None  # one call came back with no usage at all


def test_mixed_calls_keep_reported_cost_and_price_the_rest():
    usage = {"input_tokens": 2000, "output_tokens": 400, "model_calls": 2, "cost_reported_calls": 1,
             "reported_cost_usd": 0.01, "unreported_input_tokens": 1000, "unreported_output_tokens": 200}
    assert episode_cost("qwen/qwen4-35b-a3b", usage) == pytest.approx(0.01 + (1000 * 0.06 + 200 * 0.36) / 1e6)
    assert episode_cost("your/luna-model", usage) is None  # unreported call, no list price


@pytest.mark.parametrize("url, expected", [
    (OPENROUTER_BASE_URL, True),
    ("https://eu.openrouter.ai/api/v1", True),
    ("https://openrouter.ai.evil.example/api/v1", False),
    ("https://evil.example/openrouter.ai/api/v1", False),
    ("https://evil.example/?u=openrouter.ai", False),
    ("http://localhost:8000/v1", False),
    (None, False),
])
def test_openrouter_detection_matches_the_host_only(url, expected):
    assert is_openrouter(url) is expected


def _run_cli(*args: str, key: bool = True) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "OPENROUTER_API_KEY"}
    if key:
        env["OPENROUTER_API_KEY"] = "test-key-not-used"
    return subprocess.run([sys.executable, "-m", "evals.run", *args], cwd=REPO_ROOT, env=env,
                          capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize(("args", "key", "message"), [
    (["--backend", "openrouter", "--max-cost", "1"], True, "--model is required"),
    (["--backend", "openrouter", "--model", "some/model"], True, "--max-cost is required"),
    (["--backend", "openrouter", "--model", "some/model", "--max-cost", "1"], False, "OPENROUTER_API_KEY"),
    (["--backend", "openrouter", "--model", "openai/gpt-6-luna-decisions", "--max-cost", "1"], True,
     "can't call tools"),
])
def test_openrouter_runs_refuse_to_start_without_guards(args, key, message):
    r = _run_cli(*args, key=key)
    assert r.returncode == 2 and message in r.stderr, r.stderr


def test_report_names_and_colours_openrouter_models():
    from evals import report

    def run(model: str):
        return report.Run(REPO_ROOT, {"model": model, "split": "all", "runs": 3, "backend": "openrouter"},
                          {"metrics": {}, "by_slice": {}})

    runs = [run("anthropic/claude-haiku-5.5"), run("qwen/qwen4-35b-a3b"), run("your/luna-model")]
    report.assign_colors(runs)
    t = report.THEMES["light"]
    colours = [report.color(t, r.model) for r in runs]
    assert colours[0] == t["series"]["claude-haiku-5-5"]
    assert len(set(colours)) == 3 and t["other"] not in colours
    assert report.name("anthropic/claude-haiku-5.5") == "Haiku 5.5"
    titles = report.section_titles(runs)
    assert "All 200 cases, three runs per case" in titles["success-by-model"][1]
    assert "GPU" not in titles["cost-vs-success"][1]


def _run_args(tmp_path, backend_name: str, *, limit: int, max_cost: float, concurrency: int = 1) -> SimpleNamespace:
    return SimpleNamespace(
        backend=backend_name, model="unpriced/model", base_url="http://localhost:8000/v1", provider=None,
        split="dev", runs=1, concurrency=concurrency, effort="", strict=False, descriptions="full",
        result_format="json", max_turns=3, decoys=False, cases=None, slice="no_tool", limit=limit, tag="",
        out=str(tmp_path / "run"), max_cost=max_cost)


def _patch_backend(monkeypatch, cost: float | None, delay: float = 0.0) -> None:
    import evals.run as run_mod

    class SlowClient(FakeClient):
        async def create(self, **kwargs):
            await asyncio.sleep(delay)
            return await super().create(**kwargs)

    def make(args, case):
        base = OPENROUTER_BASE_URL if args.backend == "openrouter" else args.base_url
        return OpenAICompatBackend(args.model, base_url=base, client=SlowClient([response("Done.", cost=cost)]))

    monkeypatch.setattr(run_mod, "make_backend", make)


def _episodes(tmp_path) -> int:
    return len((tmp_path / "run" / "episodes.jsonl").read_text().splitlines())


# asyncio re-raises SystemExit from a task straight out of the loop, so these drive main_async with asyncio.run.
def test_self_hosted_runs_ignore_unknown_token_cost(tmp_path, monkeypatch):
    from evals.run import main_async

    _patch_backend(monkeypatch, cost=None)
    asyncio.run(main_async(_run_args(tmp_path, "openai", limit=3, max_cost=1.0)))  # GPU-billed: no token price expected
    assert _episodes(tmp_path) == 3


def test_openrouter_run_stops_on_unknown_cost(tmp_path, monkeypatch):
    from evals.run import main_async

    _patch_backend(monkeypatch, cost=None)
    with pytest.raises(SystemExit, match="no cost known"):
        asyncio.run(main_async(_run_args(tmp_path, "openrouter", limit=3, max_cost=1.0)))
    assert _episodes(tmp_path) == 1


def test_cap_stops_new_episodes(tmp_path, monkeypatch):
    from evals.run import main_async

    _patch_backend(monkeypatch, cost=0.01)
    with pytest.raises(SystemExit, match="over --max-cost"):
        asyncio.run(main_async(_run_args(tmp_path, "openrouter", limit=5, max_cost=0.015)))
    assert _episodes(tmp_path) == 2


def test_in_flight_episodes_finish_and_are_recorded(tmp_path, monkeypatch):
    from evals.run import main_async

    # Three start together; the first to finish passes the cap, the other two still finish and are recorded,
    # and nothing new starts.
    _patch_backend(monkeypatch, cost=0.01, delay=0.05)
    with pytest.raises(SystemExit, match=r"over --max-cost.*0\.0300 recorded over 3 episodes"):
        asyncio.run(main_async(_run_args(tmp_path, "openrouter", limit=6, max_cost=0.005, concurrency=3)))
    assert _episodes(tmp_path) == 3


@pytest.mark.parametrize("cap", ["nan", "inf", "0", "-1"])
def test_spend_cap_must_be_positive_and_finite(cap):
    r = _run_cli("--backend", "openrouter", "--model", "qwen/qwen4-35b-a3b", "--max-cost", cap)
    assert r.returncode != 0 and "--max-cost must be a positive number" in r.stderr
