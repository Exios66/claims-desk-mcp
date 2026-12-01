"""Open-weight models behind an OpenAI-compatible chat endpoint (vLLM on Modal).

Used only for the open-weight cost-floor model; Claude goes through anthropic_backend.
"""

from __future__ import annotations

import json
import os
from typing import Any

from agent.backends import Step, ToolCall, ToolSpec, Usage


class OpenAICompatBackend:
    def __init__(self, model: str, *, base_url: str, api_key: str | None = None, max_tokens: int = 8192,
                 temperature: float | None = None, client: Any = None):
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        if client is None:
            from openai import AsyncOpenAI

            # A dummy key is fine when the network proxy injects the real one.
            client = AsyncOpenAI(base_url=base_url, api_key=api_key or os.environ.get("OPEN_WEIGHT_API_KEY", "dummy"),
                                 max_retries=6, timeout=300)
        self.client = client
        self.messages: list[dict[str, Any]] = []
        self.tools: list[dict[str, Any]] = []

    def start(self, system: str, user: str, tools: list[ToolSpec]) -> None:
        self.messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        self.tools = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                         "parameters": t.input_schema}} for t in tools]

    async def step(self) -> Step:
        kwargs: dict[str, Any] = {}
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        resp = await self.client.chat.completions.create(
            model=self.model, messages=self.messages, tools=self.tools, tool_choice="auto",
            max_tokens=self.max_tokens, **kwargs)
        choice = resp.choices[0]
        msg = choice.message
        calls = []
        for tc in msg.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
                err = None if isinstance(args, dict) else "arguments are not a JSON object"
            except json.JSONDecodeError as e:
                args, err = {}, f"invalid JSON: {e}"
            calls.append(ToolCall(id=tc.id, name=tc.function.name, arguments=args if isinstance(args, dict) else {},
                                  parse_error=err))
        entry: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
        if msg.tool_calls:
            entry["tool_calls"] = [tc.model_dump(exclude_none=True) for tc in msg.tool_calls]
        self.messages.append(entry)
        u = resp.usage
        usage = Usage(input_tokens=u.prompt_tokens if u else 0, output_tokens=u.completion_tokens if u else 0)
        stop = {"tool_calls": "tool_use", "stop": "end_turn", "length": "max_tokens"}.get(choice.finish_reason or "",
                                                                                         choice.finish_reason or "")
        return Step(text=msg.content or "", tool_calls=calls, stop_reason=stop, usage=usage)

    def add_tool_results(self, results: list[tuple[str, str, bool]]) -> None:
        for tid, content, is_error in results:
            self.messages.append({"role": "tool", "tool_call_id": tid,
                                  "content": ("ERROR: " + content) if is_error else content})
