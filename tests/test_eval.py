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
