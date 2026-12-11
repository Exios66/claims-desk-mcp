"""Claude via the Anthropic Messages API, with a manual tool-use loop.

* tool_choice stays auto (current models reject forced tool use, and auto is the realistic test)
* thinking blocks are passed back unchanged by appending the full response content each turn
* top-level cache_control caches the growing prefix (tools, system, earlier turns)
* no server-side refusal fallback: the eval measures one model, so a refusal is scored as a failure
"""

from __future__ import annotations

import copy
from typing import Any

import anthropic

from agent.backends import Step, ToolCall, ToolSpec, Usage


def strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Close every object schema (additionalProperties: false), as strict tool use requires."""
    schema = copy.deepcopy(schema)

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object" or "properties" in node:
                node.setdefault("additionalProperties", False)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(schema)
    return schema


class AnthropicBackend:
    def __init__(self, model: str, *, effort: str | None = "medium", strict: bool = False,
                 max_tokens: int = 16000, client: anthropic.AsyncAnthropic | None = None):
        self.model = model
        self.effort = effort
        self.strict = strict
        self.max_tokens = max_tokens
        self.client = client or anthropic.AsyncAnthropic(max_retries=6)
        self.messages: list[Any] = []
        self.system = ""
        self.tools: list[dict[str, Any]] = []

    def start(self, system: str, user: str, tools: list[ToolSpec]) -> None:
        self.system = system
        self.messages = [{"role": "user", "content": user}]
        self.tools = []
        for t in tools:
            spec: dict[str, Any] = {"name": t.name, "description": t.description,
                                    "input_schema": strict_schema(t.input_schema) if self.strict else t.input_schema}
            if self.strict:
                spec["strict"] = True
            self.tools.append(spec)

    async def step(self) -> Step:
        kwargs: dict[str, Any] = {}
        if self.effort:
            kwargs["output_config"] = {"effort": self.effort}
        resp = await self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=self.system,
            tools=self.tools,
            tool_choice={"type": "auto"},
            messages=self.messages,
            cache_control={"type": "ephemeral"},
            **kwargs,
        )
        # Append the full content, thinking blocks included, so the next request replays them unchanged.
        self.messages.append({"role": "assistant", "content": resp.content})
        text = "".join(b.text for b in resp.content if b.type == "text")
        calls = [ToolCall(id=b.id, name=b.name, arguments=dict(b.input)) for b in resp.content if b.type == "tool_use"]
        u = resp.usage
        usage = Usage(input_tokens=u.input_tokens, output_tokens=u.output_tokens,
                      cache_read_tokens=u.cache_read_input_tokens or 0,
                      cache_write_tokens=u.cache_creation_input_tokens or 0)
        detail: dict[str, Any] = {"request_id": resp._request_id}
        if resp.stop_reason == "refusal" and resp.stop_details is not None:
            detail["refusal_category"] = resp.stop_details.category
        return Step(text=text, tool_calls=calls, stop_reason=resp.stop_reason or "", usage=usage, detail=detail)

    def add_user_message(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})

    def add_tool_results(self, results: list[tuple[str, str, bool]]) -> None:
        # All results go back in one user message, which keeps parallel tool use working.
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tid, "content": content, "is_error": is_error}
            for tid, content, is_error in results]})
