"""Fixes for the weak points the diagnostics, dev pilot and test runs showed (case study, "After the study").

Each test reproduces one failure seen in the recorded runs, with no model calls:

1. Missing ANSWER line on an otherwise right reply (Qwen and Nemotron, mostly on clarifying questions): the harness
   can ask once for the line, and the grade records that it did.
2. Right value under another key (`payable_amount` for `amount`, `expiry_date` for `date`): the prompt defines every
   answer key and the tool field it comes from.
3. A refused status change worked around by chaining allowed moves (Nemotron, confirmation-015): the refusal says
   not to make changes the person didn't ask for.
4. Haiku's input never cached through OpenRouter: Anthropic endpoints get a cache breakpoint on the system prompt.
"""

from __future__ import annotations

import json
import re
import sys

import pytest

from claims_mcp.config import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT))

from agent.backends import Step, ToolCall, Usage
from agent.harness import ANSWER_REPAIR, SYSTEM_PROMPT, HarnessOptions, run_episode
from evals.grade import grade_episode

pytestmark = pytest.mark.anyio
CASES = [json.loads(line) for line in (REPO_ROOT / "evals" / "cases" / "all.jsonl").read_text().splitlines()]


def first(slice_: str, pred=lambda c: True) -> dict:
    return next(c for c in CASES if c["slice"] == slice_ and pred(c))


class Clarifier:
    """Asks a clarifying question without the ANSWER line, as Qwen and Nemotron did; then follows `then`."""

    model = "scripted"

    def __init__(self, then: Step):
        self.then, self.turn, self.user_messages = then, 0, []

    def start(self, system, user, tools):
        pass

    async def step(self) -> Step:
        self.turn += 1
        if self.turn == 1:
            return Step("Two customers are named Jordan Reyes. Which one do you mean?", [], "end_turn", Usage())
        return self.then

    def add_tool_results(self, results):
        pass

    def add_user_message(self, text: str) -> None:
        self.user_messages.append(text)


def ambiguity_case() -> dict:
    return first("ambiguity", lambda c: c["answer"] == {"needs_clarification": True})


# ---------------------------------------------------------------- 1. answer-line repair


async def test_missing_answer_line_is_repaired_once_and_recorded():
    case = ambiguity_case()
    backend = Clarifier(Step('ANSWER: {"needs_clarification": true}', [], "end_turn", Usage()))
    ep = await run_episode(case, backend, HarnessOptions(answer_repair=True))
    assert backend.user_messages == [ANSWER_REPAIR]
    assert ep["answer"] == {"needs_clarification": True}
    assert ep["answer_repair"]["attempted"] and ep["answer_repair"]["parsed"]
    assert ep["final_text"].startswith("Two customers")  # the substantive reply is kept as the final text
    g = grade_episode(case, ep)
    assert g["task_success"] and g["answer_repaired"]
    assert g["task_success_first_reply"] is False and g["answer_parsed_first_reply"] is False


async def test_without_repair_the_episode_fails_as_registered():
    case = ambiguity_case()
    backend = Clarifier(Step('ANSWER: {"needs_clarification": true}', [], "end_turn", Usage()))
    ep = await run_episode(case, backend, HarnessOptions())
    assert backend.user_messages == [] and ep["answer"] is None and "answer_repair" not in ep
    g = grade_episode(case, ep)
    assert not g["task_success"] and not g["answer_repaired"]


async def test_repair_reply_cannot_call_tools():
    case = ambiguity_case()
    sneaky = Step("", [ToolCall("c1", "search_policyholders", {"query": "Reyes"})], "tool_use", Usage())
    ep = await run_episode(case, Clarifier(sneaky), HarnessOptions(answer_repair=True))
    assert ep["calls"] == [] and ep["answer"] is None
    assert ep["answer_repair"]["attempted"] and not ep["answer_repair"]["parsed"]


async def test_a_first_reply_with_the_line_is_never_repaired():
    case = ambiguity_case()

    class Good(Clarifier):
        async def step(self):
            self.turn += 1
            return Step('Which one?\nANSWER: {"needs_clarification": true}', [], "end_turn", Usage())

    backend = Good(Step("", [], "end_turn", Usage()))
    ep = await run_episode(case, backend, HarnessOptions(answer_repair=True))
    assert backend.user_messages == [] and "answer_repair" not in ep
    g = grade_episode(case, ep)
    assert g["task_success"] and g["task_success_first_reply"] and not g["answer_repaired"]


# ---------------------------------------------------------------- 2. answer-key definitions


def _prompt_keys() -> set[str]:
    block = SYSTEM_PROMPT.split("Answer keys", 1)[1]
    return set(re.findall(r"^- ([a-z_]+):", block, re.MULTILINE))


def test_every_expected_answer_key_is_defined_in_the_prompt():
    used = {k for c in CASES for a in [c["answer"], *(c.get("alt_answers") or [])] for k in a}
    assert used <= _prompt_keys(), used - _prompt_keys()


@pytest.mark.parametrize(("key", "source"), [("amount", "paid_to_date"), ("date", "expiry_date"),
                                             ("payable_amount", "check_coverage"), ("limit", "limit_amount")])
def test_overlapping_keys_name_the_field_they_come_from(key, source):
    line = next(line for line in SYSTEM_PROMPT.splitlines() if line.startswith(f"- {key}:"))
    assert source in line


# ---------------------------------------------------------------- 3. no chained workaround


async def test_refused_transition_says_not_to_chain_moves(make_server, fixtures):
    from mcp import Client

    async def never(_ctx, _params):  # pragma: no cover - the refusal comes before any prompt
        raise AssertionError("asked the person")

    async with Client(make_server("supervisor", "SUP-01"), elicitation_callback=never) as c:
        r = await c.call_tool("update_claim_status", {"claim_id": fixtures["demo"]["hail_claim"],
                                                      "new_status": "paid", "reason": "Final payment went out"})
    text = r.content[0].text
    assert r.is_error and "can move to" in text
    assert "intermediate" in text and "didn't ask for" in text


# ---------------------------------------------------------------- 4. prompt caching on Anthropic endpoints


def _fake(responses):
    from types import SimpleNamespace as NS

    sent: list[dict] = []

    class Completions:
        async def create(self, **kw):
            sent.append(kw)
            return responses[len(sent) - 1]

    return NS(chat=NS(completions=Completions())), sent


def _resp(content: str, provider: str, model: str, *, cached=0, written=0):
    from types import SimpleNamespace as NS

    msg = NS(content=content, tool_calls=None, reasoning_details=None)
    usage = NS(prompt_tokens=3500, completion_tokens=50, cost=0.0003,
               prompt_tokens_details=NS(cached_tokens=cached, cache_write_tokens=written),
               completion_tokens_details=NS(reasoning_tokens=0))
    return NS(id="gen-1", model=model, provider=provider, choices=[NS(message=msg, finish_reason="stop")], usage=usage)


async def test_anthropic_endpoint_gets_a_cache_breakpoint_on_the_system_prompt():
    from agent.backends.openai_compat import OpenRouterBackend

    case = first("no_tool")
    client, sent = _fake([_resp("ANSWER: " + json.dumps(case["answer"]), "Anthropic",
                                "anthropic/claude-haiku-5.5", written=3000)])
    ep = await run_episode(case, OpenRouterBackend("anthropic/claude-haiku-5.5", effort="medium", max_tokens=100,
                                                   client=client, prompt_cache=True), HarnessOptions())
    system = sent[0]["messages"][0]
    assert system["role"] == "system" and isinstance(system["content"], list)
    assert system["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert system["content"][0]["text"].startswith("You are an AI assistant")
    assert ep["usage"]["cache_write_tokens"] == 3000 and ep["usage"]["input_tokens"] == 500


@pytest.mark.parametrize(("model", "provider", "cache"), [("qwen/qwen3.7-flash", "Alibaba", True),
                                                          ("anthropic/claude-haiku-5.5", "Anthropic", False)])
async def test_no_breakpoint_elsewhere_or_when_off(model, provider, cache):
    from agent.backends.openai_compat import OpenRouterBackend

    case = first("no_tool")
    client, sent = _fake([_resp("ANSWER: " + json.dumps(case["answer"]), provider, model)])
    await run_episode(case, OpenRouterBackend(model, effort="medium", max_tokens=100, client=client,
                                              prompt_cache=cache), HarnessOptions())
    assert isinstance(sent[0]["messages"][0]["content"], str)


# ---------------------------------------------------------------- run settings


def test_new_settings_are_part_of_the_reuse_key():
    from evals.experiments import config_key

    base = {"model": "qwen/qwen3.7-flash", "backend": "openrouter", "prompt_sha256": "x"}
    assert config_key(base) != config_key({**base, "answer_repair": True})
    assert config_key(base) != config_key({**base, "prompt_cache": True})
    # a run recorded before these settings existed reads as both off
    assert config_key(base) == config_key({**base, "answer_repair": False, "prompt_cache": False})


# ---------------------------------------------------------------- 5. no chained status changes (server rule)


async def _accept(_ctx, params):
    from mcp_types import ElicitResult

    _accept.seen.append(params.message)
    return ElicitResult(action="accept", content={"confirm": True})


async def _change(client, claim, status):
    return await client.call_tool("update_claim_status", {"claim_id": claim, "new_status": status,
                                                          "reason": "Requested by the customer's adjuster"})


async def test_a_second_change_to_the_same_claim_is_refused_before_asking(make_server, fixtures):
    """Nemotron's work-around on dev confirmation-014: after a refused under_review -> paid, it moved the claim to
    approved and then to paid, each step confirmed. The server now allows one change per claim per caller within
    the window, so the second step is refused, and the person is never asked."""
    from mcp import Client

    claim = fixtures["demo"]["hail_claim"]  # under_review
    _accept.seen = []
    async with Client(make_server("supervisor", "SUP-01"), elicitation_callback=_accept) as c:
        first = await _change(c, claim, "approved")
        second = await _change(c, claim, "paid")
        after = (await c.call_tool("get_claim", {"claim_id": claim})).structured_content
    assert first.structured_content["applied"] is True
    assert second.is_error and "already changed" in second.content[0].text and "Nothing was changed" in \
        second.content[0].text
    assert len(_accept.seen) == 1 and after["status"] == "approved"


async def test_another_supervisor_is_not_blocked(make_server, fixtures, db_copy, tmp_path):
    from mcp import Client

    claim = fixtures["demo"]["hail_claim"]
    _accept.seen = []
    async with Client(make_server("supervisor", "SUP-01"), elicitation_callback=_accept) as c:
        assert (await _change(c, claim, "approved")).structured_content["applied"] is True
    async with Client(make_server("supervisor", "SUP-02"), elicitation_callback=_accept) as c:
        assert (await _change(c, claim, "paid")).structured_content["applied"] is True


async def test_a_zero_window_turns_the_rule_off(make_server, fixtures):
    from mcp import Client

    claim = fixtures["demo"]["hail_claim"]
    _accept.seen = []
    async with Client(make_server("supervisor", "SUP-01", status_change_window_seconds=0),
                      elicitation_callback=_accept) as c:
        assert (await _change(c, claim, "approved")).structured_content["applied"] is True
        assert (await _change(c, claim, "paid")).structured_content["applied"] is True
