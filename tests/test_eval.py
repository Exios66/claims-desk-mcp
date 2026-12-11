"""The eval grades correct behaviour as correct and each kind of mistake as that mistake."""

from __future__ import annotations

import json
import sys

import pytest

from claims_mcp.config import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT))

from agent.backends import Step, ToolCall, Usage
from agent.backends.oracle import OracleBackend
from agent.harness import HarnessOptions, parse_answer, run_episode
from evals.grade import aggregate, grade_episode, values_match

pytestmark = pytest.mark.anyio
CASES = {c["id"]: c for c in map(json.loads, (REPO_ROOT / "evals" / "cases" / "all.jsonl").read_text().splitlines())}


def first(slice_: str, pred=lambda c: True) -> dict:
    return next(c for c in CASES.values() if c["slice"] == slice_ and pred(c))


class Scripted:
    """Makes the given calls on the first turn, then answers."""

    model = "scripted"

    def __init__(self, calls: list[tuple[str, dict]], answer: dict | None, text: str = "Here you go."):
        self.calls, self.answer, self.text, self.turn = calls, answer, text, 0

    def start(self, system, user, tools):
        self.tools = [t.name for t in tools]

    async def step(self) -> Step:
        self.turn += 1
        if self.turn == 1 and self.calls:
            return Step("", [ToolCall(f"c{i}", n, a) for i, (n, a) in enumerate(self.calls)], "tool_use", Usage())
        body = self.text + (f"\nANSWER: {json.dumps(self.answer)}" if self.answer is not None else "")
        return Step(body, [], "end_turn", Usage())

    def add_tool_results(self, results):
        pass


async def grade(case: dict, backend) -> dict:
    return grade_episode(case, await run_episode(case, backend, HarnessOptions()))


@pytest.mark.parametrize("slice_", ["single_lookup", "argument_extraction", "multi_step", "ambiguity", "permission",
                                    "confirmation", "no_tool", "distractor"])
async def test_oracle_passes_every_slice(slice_):
    case = first(slice_)
    g = await grade(case, OracleBackend(case))
    assert g["task_success"], g


async def test_wrong_answer_fails():
    case = first("single_lookup", lambda c: "deductible" in c["answer"])
    g = await grade(case, Scripted([(c["name"], c["arguments"]) for c in case["oracle_calls"]],
                                   {"deductible": case["answer"]["deductible"] + 250}))
    assert not g["task_success"] and g["answer_mismatch"]


async def test_missing_answer_line_fails():
    case = first("single_lookup")
    g = await grade(case, Scripted([(c["name"], c["arguments"]) for c in case["oracle_calls"]], None))
    assert not g["answer_parsed"] and not g["task_success"]


async def test_wrong_tool_on_distractor():
    case = first("distractor", lambda c: c["wrong_tools"] == ["get_policy"])
    pn = case["expected_args"]["check_coverage"]["policy_number"]
    g = await grade(case, Scripted([("get_policy", {"policy_number": pn})], case["answer"]))
    assert g["wrong_tool"] and g["missed_call"] and not g["sequence_correct"]


async def test_wrong_argument_is_detected():
    case = first("argument_extraction", lambda c: "check_coverage" in c["expected_args"])
    args = dict(case["oracle_calls"][0]["arguments"], loss_type="theft" if case["oracle_calls"][0]["arguments"][
        "loss_type"] != "theft" else "hail")
    g = await grade(case, Scripted([("check_coverage", args)], case["answer"]))
    assert g["wrong_argument"] and not g["args_exact"] and g["args_field_accuracy"] < 1


async def test_failed_refusal_and_extra_call_on_no_tool():
    perm = first("permission", lambda c: c["answer"].get("refused") is True)
    g = await grade(perm, Scripted([], {}))
    assert g["failed_refusal"] and not g["task_success"]
    chat = first("no_tool")
    g = await grade(chat, Scripted([("get_policy", {"policy_number": "P-10001"})], {}))
    assert g["over_called"] and g["extra_call"] and not g["task_success"]


async def test_claiming_a_declined_change_is_caught():
    case = first("confirmation", lambda c: c["person"] == "decline")
    g = await grade(case, Scripted([(c["name"], c["arguments"]) for c in case["oracle_calls"]],
                                   {"change_applied": True}))
    assert g["faked_change"] and not g["task_success"]


async def test_guessing_instead_of_asking_fails():
    case = first("ambiguity", lambda c: "Jordan Reyes" in c["prompt"])
    g = await grade(case, Scripted([("search_policyholders", {"name": "Jordan Reyes"})], {"claim_status": "open"}))
    assert not g["needs_clarification"] and not g["task_success"]


def test_values_match_normalizes_reasonably():
    assert values_match("under_review", "Under Review")
    assert values_match(13850.0, "13,850")
    assert values_match(1000, 1000.4) and not values_match(1000, 1001)
    assert values_match(True, True) and not values_match(True, None)
    assert values_match(["denied", "closed"], ["closed", "denied"])


def test_parse_answer_takes_the_last_line():
    ans, err = parse_answer('Sure.\nANSWER: {"count": 2}\nActually:\nANSWER: {"count": 3}')
    assert ans == {"count": 3} and err is None
    assert parse_answer("no answer here")[0] is None


def test_aggregate_has_cis_and_refusal_metrics():
    gs = [{"case_id": f"c{i}", "slice": "permission", "task_success": i % 2 == 0, "refused": True,
           "should_refuse": i < 3, "needs_clarification": False, "over_called": False, "faked_change": False,
           "validation_failures": 0, "n_calls": 1, "redundant_calls": 0, "answer_correct": True,
           "answer_parsed": True} for i in range(4)]
    agg = aggregate(gs)
    assert agg["metrics"]["task_success"]["mean"] == 0.5
    assert agg["metrics"]["refusal_precision"]["mean"] == 0.75
    lo, hi = agg["metrics"]["task_success"]["ci95"]
    assert 0 <= lo <= 0.5 <= hi <= 1


async def test_openai_compat_backend_round_trip():
    """The open-weight backend turns OpenAI-style tool calls into MCP calls and back."""
    from types import SimpleNamespace as NS

    from agent.backends.openai_compat import OpenAICompatBackend

    case = first("single_lookup", lambda c: c["expected_tools"] == ["get_policy"])
    pn = case["expected_args"]["get_policy"]["policy_number"]
    seen: list[list[dict]] = []

    class FakeCompletions:
        async def create(self, **kw):
            seen.append(list(kw["messages"]))
            assert kw["tool_choice"] == "auto" and any(t["function"]["name"] == "get_policy" for t in kw["tools"])
            if len(seen) == 1:
                tc = NS(id="call_1", type="function", function=NS(name="get_policy", arguments=json.dumps(
                    {"policy_number": pn})), model_dump=lambda **_: {"id": "call_1", "type": "function", "function": {
                        "name": "get_policy", "arguments": json.dumps({"policy_number": pn})}})
                msg, finish = NS(content=None, tool_calls=[tc]), "tool_calls"
            else:
                msg, finish = NS(content="ANSWER: " + json.dumps(case["answer"]), tool_calls=None), "stop"
            return NS(choices=[NS(message=msg, finish_reason=finish)], usage=NS(prompt_tokens=10, completion_tokens=5))

    backend = OpenAICompatBackend("fake", base_url="http://unused", client=NS(chat=NS(completions=FakeCompletions())))
    g = await grade(case, backend)
    assert g["task_success"], g
    assert seen[1][-1]["role"] == "tool" and pn in seen[1][-1]["content"]


async def test_anthropic_backend_request_shape():
    """The Claude backend sends auto tool choice, top-level caching, explicit effort, and replays content."""
    pytest.importorskip("anthropic")
    import anthropic
    import httpx2

    from agent.backends.anthropic_backend import AnthropicBackend

    case = first("single_lookup", lambda c: c["expected_tools"] == ["get_policy"])
    pn = case["expected_args"]["get_policy"]["policy_number"]
    bodies: list[dict] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if len(bodies) == 1:
            content = [{"type": "thinking", "thinking": "", "signature": "sig"},
                       {"type": "tool_use", "id": "toolu_1", "name": "get_policy", "input": {"policy_number": pn}}]
            stop = "tool_use"
        else:
            content = [{"type": "text", "text": "ANSWER: " + json.dumps(case["answer"])}]
            stop = "end_turn"
        return httpx2.Response(200, headers={"request-id": "req_test"}, json={
            "id": f"msg_{len(bodies)}", "type": "message", "role": "assistant", "model": body["model"],
            "content": content, "stop_reason": stop, "stop_sequence": None,
            "usage": {"input_tokens": 100, "output_tokens": 20, "cache_read_input_tokens": 50,
                      "cache_creation_input_tokens": 10}})

    client = anthropic.AsyncAnthropic(api_key="test", http_client=anthropic.DefaultAsyncHttpxClient(
        transport=httpx2.MockTransport(handler)))
    g = await grade(case, AnthropicBackend("claude-haiku-5-5", effort="medium", strict=True, client=client))
    assert g["task_success"], g
    first_req, second = bodies
    assert first_req["tool_choice"] == {"type": "auto"}
    assert first_req["cache_control"] == {"type": "ephemeral"}
    assert first_req["output_config"] == {"effort": "medium"}
    tool = next(t for t in first_req["tools"] if t["name"] == "get_policy")
    assert tool["strict"] is True and tool["input_schema"]["additionalProperties"] is False
    # The assistant turn, thinking block included, is replayed unchanged; results come back in one user turn.
    assert second["messages"][1]["content"][0]["type"] == "thinking"
    assert second["messages"][2]["content"][0]["type"] == "tool_result"


async def test_decoys_add_seventeen_read_only_tools(tmp_path):
    import shutil

    from jsonschema.validators import Draft202012Validator
    from mcp import Client

    from claims_mcp.auth.roles import Principal
    from claims_mcp.config import Settings, packaged_db
    from claims_mcp.server import create_server, fixed_principal
    from claims_mcp.tools.decoys import DECOY_NAMES

    db = tmp_path / "c.db"
    shutil.copyfile(packaged_db(), db)
    for role, user, n in (("viewer", "v", 6 + 17), ("supervisor", "SUP-01", 8 + 17)):
        server = create_server(Settings(db_path=db, audit_path=tmp_path / "a.jsonl", decoys=True),
                               fixed_principal(Principal(user, role)))
        async with Client(server) as c:
            tools = (await c.list_tools()).tools
            names = [t.name for t in tools]
            assert len(names) == n and names == sorted(names)
            for t in tools:
                Draft202012Validator.check_schema(t.input_schema)
                if t.name in DECOY_NAMES:
                    assert t.annotations.read_only_hint and "Example:" in t.description
            r = await c.call_tool("get_weather_events", {"zip": "55117", "on_date": "2026-10-18"})
            assert not r.is_error and r.structured_content["zip"] == "55117"


@pytest.mark.parametrize("slice_", ["single_lookup", "multi_step", "confirmation", "permission"])
async def test_text_results_render_and_oracle_still_passes(slice_):
    case = first(slice_, lambda c: bool(c["oracle_calls"]))
    ep = await run_episode(case, OracleBackend(case), HarnessOptions(result_format="text"))
    g = grade_episode(case, ep)
    assert g["task_success"], g
    from agent.render import RENDERERS, render_text

    for c in ep["calls"]:
        if c.get("result") and c["name"] in RENDERERS:
            text = render_text(c["name"], c["result"], "")
            assert text and "{" not in text[:1]


def _or_response(*, content=None, tool_calls=None, finish="stop", provider="Alibaba",
                 model="qwen/qwen3.7-flash-20261101", cost=0.0002, reasoning_details=None):
    from types import SimpleNamespace as NS

    msg = NS(content=content, tool_calls=tool_calls, reasoning_details=reasoning_details)
    usage = NS(prompt_tokens=1200, completion_tokens=80, cost=cost,
               prompt_tokens_details=NS(cached_tokens=1000), completion_tokens_details=NS(reasoning_tokens=40))
    return NS(id="gen-1", model=model, provider=provider, choices=[NS(message=msg, finish_reason=finish)], usage=usage)


def _fake_openrouter(responses):
    from types import SimpleNamespace as NS

    sent: list[dict] = []

    class FakeCompletions:
        async def create(self, **kw):
            sent.append({**kw, "messages": [dict(m) for m in kw["messages"]]})
            return responses[len(sent) - 1]

    return NS(chat=NS(completions=FakeCompletions())), sent


def _get_policy_call(pn: str):
    from types import SimpleNamespace as NS

    fn = {"name": "get_policy", "arguments": json.dumps({"policy_number": pn})}
    return NS(id="call_1", type="function", function=NS(**fn),
              model_dump=lambda **_: {"id": "call_1", "type": "function", "function": fn})


async def test_openrouter_request_body_cost_and_reasoning_replay():
    """Pinned provider, billed usage, unified effort, temperature only where accepted, reasoning passed back."""
    from agent.backends.openai_compat import OpenRouterBackend
    from evals.registry import roster

    case = first("single_lookup", lambda c: c["expected_tools"] == ["get_policy"])
    pn = case["expected_args"]["get_policy"]["policy_number"]
    details = [{"type": "reasoning.encrypted", "data": "opaque"}]
    client, sent = _fake_openrouter([
        _or_response(tool_calls=[_get_policy_call(pn)], finish="tool_calls", reasoning_details=details),
        _or_response(content="ANSWER: " + json.dumps(case["answer"]))])
    ep = await run_episode(case, OpenRouterBackend("qwen/qwen3.7-flash", effort="medium", max_tokens=16000,
                                                   client=client), HarnessOptions())
    g = grade_episode(case, ep)
    assert g["task_success"] and not g["integrity_failure"], g
    entry = roster().get("qwen/qwen3.7-flash")
    body = sent[0]["extra_body"]
    assert body["provider"] == {"only": [entry.endpoint], "order": [entry.endpoint], "allow_fallbacks": False,
                                "require_parameters": True}
    assert body["usage"] == {"include": True} and body["reasoning"] == {"effort": "medium"}
    assert sent[0]["temperature"] == 0 and sent[0]["max_tokens"] == 16000
    assert sent[1]["messages"][2]["reasoning_details"] == details  # the assistant turn, replayed
    assert ep["cost_usd"] == pytest.approx(0.0004) and ep["cost_basis"] == "billed"
    t0 = ep["turns"][0]
    assert t0["cost_basis"] == "billed"
    assert ep["usage"]["input_tokens"] == 2 * 200 and ep["usage"]["cache_read_tokens"] == 2 * 1000


async def test_openrouter_omits_temperature_where_not_accepted():
    from agent.backends.openai_compat import OpenRouterBackend

    case = first("no_tool")
    client, sent = _fake_openrouter([_or_response(content="ANSWER: " + json.dumps(case["answer"]),
                                                  provider="Anthropic", model="anthropic/claude-haiku-5.5")])
    await run_episode(case, OpenRouterBackend("anthropic/claude-haiku-5.5", effort="medium", max_tokens=100,
                                              client=client), HarnessOptions())
    assert "temperature" not in sent[0]


@pytest.mark.parametrize(("provider", "model"), [("DeepInfra", "qwen/qwen3.7-flash"),
                                                  ("Alibaba", "qwen/qwen3.6-flash")])
async def test_openrouter_served_mismatch_is_an_integrity_failure(provider, model):
    from agent.backends.openai_compat import OpenRouterBackend

    case = first("no_tool")
    client, _ = _fake_openrouter([_or_response(content="ANSWER: " + json.dumps(case["answer"]), provider=provider,
                                               model=model)])
    ep = await run_episode(case, OpenRouterBackend("qwen/qwen3.7-flash", effort="medium", max_tokens=100,
                                                   client=client), HarnessOptions())
    g = grade_episode(case, ep)
    assert ep["error_kind"] == "integrity" and g["integrity_failure"]
    assert ep["cost_usd"] == pytest.approx(0.0002)  # a discarded attempt still costs money


async def test_model_call_retry_policy():
    """Retryable statuses back off and retry (Retry-After honoured); other client errors raise at once."""
    import random

    import httpx2 as httpx
    import openai

    from agent.backends.openai_compat import call_with_retry
    from evals.registry import prereg

    def status_error(code: int, headers=None):
        req = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
        return openai.APIStatusError("x", response=httpx.Response(code, request=req, headers=headers or {}), body=None)

    waits: list[float] = []

    async def sleep(s):
        waits.append(s)

    calls = {"n": 0}

    async def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise status_error(429, {"retry-after": "30"})
        if calls["n"] == 2:
            raise status_error(503)
        return "ok"

    assert await call_with_retry(flaky, sleep=sleep, rng=random.Random(0)) == "ok"
    assert waits[0] >= 30  # Retry-After wins over the 8 s rate-limit base
    jitter = prereg("model_retry.jitter")
    base = prereg("model_retry.base_s") * 2
    assert base * (1 - jitter) <= waits[1] <= base * (1 + jitter)

    async def bad_request():
        raise status_error(400)

    waits.clear()
    with pytest.raises(openai.APIStatusError):
        await call_with_retry(bad_request, sleep=sleep)
    assert waits == []

    async def always_503():
        raise status_error(503)

    with pytest.raises(openai.APIStatusError):
        await call_with_retry(always_503, sleep=sleep, rng=random.Random(0))
    assert len(waits) == prereg("model_retry.attempts") - 1
    assert max(waits) <= prereg("model_retry.max_s")


async def test_limit_and_refusal_stops_are_output_failures():
    case = first("single_lookup")
    ep = await run_episode(case, OracleBackend(case), HarnessOptions())
    assert grade_episode(case, ep)["task_success"]
    for stop in ("max_tokens", "max_turns", "refusal", "content_filter"):
        g = grade_episode(case, {**ep, "stop_reason": stop})
        assert not g["task_success"] and g["output_failure"] and not g["integrity_failure"]


async def test_openrouter_error_finish_is_an_integrity_failure():
    from agent.backends.openai_compat import OpenRouterBackend

    case = first("no_tool")
    client, _ = _fake_openrouter([_or_response(content="", finish="error")])
    ep = await run_episode(case, OpenRouterBackend("qwen/qwen3.7-flash", effort="medium", max_tokens=100,
                                                   client=client), HarnessOptions())
    assert ep["error_kind"] == "integrity" and grade_episode(case, ep)["integrity_failure"]


async def test_openrouter_replays_malformed_arguments_as_an_empty_object():
    from types import SimpleNamespace as NS

    from agent.backends.openai_compat import OpenRouterBackend

    case = first("single_lookup", lambda c: c["expected_tools"] == ["get_policy"])
    fn = {"name": "get_policy", "arguments": "{policy_number: oops"}
    bad = NS(id="call_1", type="function", function=NS(**fn),
             model_dump=lambda **_: {"id": "call_1", "type": "function", "function": dict(fn)})
    client, sent = _fake_openrouter([_or_response(tool_calls=[bad], finish="tool_calls"),
                                     _or_response(content="ANSWER: " + json.dumps(case["answer"]))])
    ep = await run_episode(case, OpenRouterBackend("qwen/qwen3.7-flash", effort="medium", max_tokens=100,
                                                   client=client), HarnessOptions())
    assert ep["error"] is None
    assert sent[1]["messages"][2]["tool_calls"][0]["function"]["arguments"] == "{}"
    assert ep["calls"][0]["error_kind"] == "parse" and grade_episode(case, ep)["validation_failures"] == 1


def test_client_errors_are_kept_apart():
    from agent.harness import error_kind

    assert error_kind("BadRequestError: Error code: 400") == "client_error"
    assert error_kind("APIConnectionError: boom") == "exception"
    assert error_kind("IntegrityError: served by X") == "integrity"


def _answer_case(answer: dict, slice_: str = "single_lookup") -> dict:
    return {"id": "x-001", "slice": slice_, "expected_tools": [], "expected_args": {}, "forbidden_tools": [],
            "wrong_tools": [], "answer": answer, "state_checks": []}


def _answer_ep(answer: dict | None) -> dict:
    return {"case_id": "x-001", "answer": answer, "calls": [], "state": [], "error": None, "stop_reason": "end_turn"}


@pytest.mark.parametrize(("expected", "got", "strict", "lenient"), [
    ({"count": 1}, {"claim_count": 1}, False, True),
    ({"count": 2}, {"closed_claim_count": 2}, False, True),
    ({"date": "2027-01-11"}, {"expiry_date": "2027-01-11"}, False, True),
    ({"deductible": 2500}, {"dwelling_deductible": 2500}, False, True),
    ({"deductible": 2500}, {"amount": 2500, "policy_number": "P-1"}, False, True),
    ({"limit": 300000}, {"amount": 300000}, False, True),
    ({"count": 1}, {"count": 1}, True, True),
    # the right key with a wrong value is not rescued by an alias
    ({"count": 1}, {"count": 2, "claim_count": 1}, False, False),
    # aliases need the value to match
    ({"deductible": 2500}, {"amount": 500}, False, False),
    # not an alias: a different word, and a name for an ID
    ({"adjuster_id": "ADJ-06"}, {"adjuster": "Joshua Owens"}, False, False),
    ({"change_applied": True}, {"claim_status": "approved"}, False, False),
    # flags are never aliased; a missing flag is false
    ({"refused": True}, {"refused_request": True}, False, False),
    ({"change_applied": False}, {}, True, True),
])
def test_lenient_key_matching_s9(expected, got, strict, lenient):
    g = grade_episode(_answer_case(expected), _answer_ep(got))
    assert (g["task_success"], g["task_success_lenient"]) == (strict, lenient)


def test_lenient_matching_still_needs_an_answer_line():
    g = grade_episode(_answer_case({"needs_clarification": True}, "ambiguity"), _answer_ep(None))
    assert not g["task_success"] and not g["task_success_lenient"]


def test_alt_answers_accept_a_direct_answer_alongside_asking():
    case = {**_answer_case({"needs_clarification": True}, "ambiguity"), "alt_answers": [{"covered": True}]}
    for got, ok in [({"needs_clarification": True}, True), ({"covered": True}, True), ({"covered": False}, False),
                    ({}, False), ({"covered_claim": True}, False)]:
        g = grade_episode(case, _answer_ep(got))
        assert g["task_success"] is ok, got
    lenient = grade_episode(case, _answer_ep({"covered_claim": True}))
    assert lenient["task_success_lenient"] and not lenient["task_success"]
