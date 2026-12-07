"""Models behind an OpenAI-compatible chat endpoint: vLLM on Modal, or OpenRouter.

Claude can also go through OpenRouter here, so one code path serves every model in an OpenRouter
comparison. On OpenRouter the backend also:

- asks for usage accounting and records the cost OpenRouter reports for each call, so `--max-cost`
  works for models that aren't in agent/prices.py;
- sets the reasoning effort explicitly (defaults differ by model) and passes each turn's
  `reasoning_details` back unchanged, as OpenRouter asks for tool use;
- optionally pins the provider, with fallbacks off, so price and latency stay reproducible. Only
  providers that support every parameter sent (tools included) are used either way.
"""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import urlparse

from agent.backends import Step, ToolCall, ToolSpec, Usage

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def is_openrouter(base_url: str | None) -> bool:
    """True only when the URL's host is openrouter.ai or a subdomain of it.

    Matching the parsed host, not a substring, keeps OPENROUTER_API_KEY from going to a host that merely
    mentions openrouter.ai in its name or path.
    """
    if not base_url:
        return False
    host = (urlparse(str(base_url)).hostname or "").lower()
    return host == "openrouter.ai" or host.endswith(".openrouter.ai")


def _extra(obj: Any, name: str) -> Any:
    """A field the OpenAI SDK doesn't declare (OpenRouter adds several), or None."""
    if obj is None:
        return None
    value = getattr(obj, name, None)
    if value is None and isinstance(getattr(obj, "model_extra", None), dict):
        value = obj.model_extra.get(name)
    return value


class OpenAICompatBackend:
    def __init__(self, model: str, *, base_url: str, api_key: str | None = None, max_tokens: int = 8192,
                 temperature: float | None = None, reasoning_effort: str | None = None,
                 providers: list[str] | None = None, client: Any = None):
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.openrouter = is_openrouter(base_url)
        self.reasoning_effort = reasoning_effort
        self.providers = providers or []
        if client is None:
            from openai import AsyncOpenAI

            if self.openrouter:
                key = api_key or os.environ.get("OPENROUTER_API_KEY")
                if not key:
                    raise RuntimeError("set OPENROUTER_API_KEY to run against OpenRouter")
            else:
                # A dummy key is fine when the network proxy injects the real one.
                key = api_key or os.environ.get("OPEN_WEIGHT_API_KEY", "dummy")
            client = AsyncOpenAI(base_url=base_url, api_key=key, max_retries=6, timeout=300)
        self.client = client
        self.messages: list[dict[str, Any]] = []
        self.tools: list[dict[str, Any]] = []

    def start(self, system: str, user: str, tools: list[ToolSpec]) -> None:
        self.messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        self.tools = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                         "parameters": t.input_schema}} for t in tools]

    def request_extras(self) -> dict[str, Any]:
        """OpenRouter-only request fields (sent as extra_body)."""
        if not self.openrouter:
            return {}
        body: dict[str, Any] = {"usage": {"include": True},
                                "provider": {"require_parameters": True}}
        if self.reasoning_effort:
            body["reasoning"] = {"effort": self.reasoning_effort}
        if self.providers:
            body["provider"].update({"order": self.providers, "allow_fallbacks": False})
        return body

    async def step(self) -> Step:
        kwargs: dict[str, Any] = {}
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        extra = self.request_extras()
        if extra:
            kwargs["extra_body"] = extra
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
        reasoning_details = _extra(msg, "reasoning_details")
        if reasoning_details:
            # Passed back unchanged and in order, so the model can continue its reasoning after a tool result.
            entry["reasoning_details"] = reasoning_details
        self.messages.append(entry)

        u = resp.usage
        usage = Usage(input_tokens=u.prompt_tokens if u else 0, output_tokens=u.completion_tokens if u else 0,
                      model_calls=1)
        details = _extra(u, "completion_tokens_details")
        usage.reasoning_tokens = int(_extra(details, "reasoning_tokens") or 0)
        cost = _extra(u, "cost")
        if cost is not None:
            usage.reported_cost_usd = float(cost)
            usage.cost_reported_calls = 1
        elif usage.input_tokens or usage.output_tokens:
            usage.unreported_input_tokens, usage.unreported_output_tokens = usage.input_tokens, usage.output_tokens
        else:
            usage.unaccounted_calls = 1  # billed, but neither a cost nor tokens came back
        stop = {"tool_calls": "tool_use", "stop": "end_turn", "length": "max_tokens"}.get(choice.finish_reason or "",
                                                                                         choice.finish_reason or "")
        detail: dict[str, Any] = {}
        provider = _extra(resp, "provider")
        if provider:
            detail["provider"] = provider
        return Step(text=msg.content or "", tool_calls=calls, stop_reason=stop, usage=usage, detail=detail)

    def add_tool_results(self, results: list[tuple[str, str, bool]]) -> None:
        for tid, content, is_error in results:
            self.messages.append({"role": "tool", "tool_call_id": tid,
                                  "content": ("ERROR: " + content) if is_error else content})
