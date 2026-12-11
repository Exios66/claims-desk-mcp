"""Models behind an OpenAI-compatible chat endpoint: OpenRouter (the experiment's roster) or vLLM on Modal.

OpenRouterBackend pins each model to one endpoint from evals/models.yaml (provider.only/order,
allow_fallbacks false, require_parameters true), asks for billed cost (usage.include), sets the
unified reasoning effort, and checks on every turn that the served model and provider are the
pinned ones; a mismatch is reported as an integrity error, so the episode is re-attempted rather
than scored. Reasoning details are passed back on the next turn, as OpenRouter requires for
tool calling with reasoning models.

Model calls retry by mailroom-dojo's policy (retry.py): 5 attempts, 1 s base wait (8 s after a
rate limit), 60 s maximum, 0.3 jitter, Retry-After honoured; other client errors raise at once.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
from typing import Any

from agent.backends import Step, ToolCall, ToolSpec, Usage

RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 529}


def _extra(obj: Any, name: str) -> Any:
    """A field the OpenAI SDK doesn't model (OpenRouter adds several); None if absent."""
    if obj is None:
        return None
    val = getattr(obj, name, None)
    if val is None:
        val = (getattr(obj, "model_extra", None) or {}).get(name)
    return val


def retry_wait(attempt: int, *, rate_limited: bool, retry_after: float | None, rng: random.Random) -> float:
    """Seconds to wait before attempt `attempt + 1` (attempt counts from 0)."""
    from evals.registry import prereg

    base = prereg("model_retry.rate_limit_base_s") if rate_limited else prereg("model_retry.base_s")
    wait = min(prereg("model_retry.max_s"), base * 2**attempt)
    wait *= 1 + prereg("model_retry.jitter") * (2 * rng.random() - 1)
    if retry_after is not None:
        wait = max(wait, retry_after)
    return min(wait, prereg("model_retry.max_s")) if retry_after is None else wait


async def call_with_retry(fn, *, sleep=asyncio.sleep, rng: random.Random | None = None):
    import openai

    from evals.registry import prereg

    rng = rng or random.Random()
    attempts = prereg("model_retry.attempts")
    for attempt in range(attempts):
        try:
            return await fn()
        except (openai.APIConnectionError, openai.APITimeoutError):
            if attempt == attempts - 1:
                raise
            await sleep(retry_wait(attempt, rate_limited=False, retry_after=None, rng=rng))
        except openai.APIStatusError as e:
            if e.status_code not in RETRYABLE_STATUS or attempt == attempts - 1:
                raise
            ra = e.response.headers.get("retry-after") if e.response is not None else None
            try:
                retry_after = float(ra) if ra is not None else None
            except ValueError:
                retry_after = None
            await sleep(retry_wait(attempt, rate_limited=e.status_code == 429, retry_after=retry_after, rng=rng))
    raise AssertionError("unreachable")


class OpenAICompatBackend:
    def __init__(self, model: str, *, base_url: str, api_key: str | None = None, max_tokens: int | None = None,
                 temperature: float | None = None, client: Any = None):
        from evals.registry import prereg

        self.model = model
        self.max_tokens = prereg("runs.max_tokens") if max_tokens is None else max_tokens
        self.temperature = temperature
        if client is None:
            from openai import AsyncOpenAI

            # A dummy key is fine when the network proxy injects the real one. Retries are ours (mailroom-dojo
            # policy), so the SDK's own are off.
            client = AsyncOpenAI(base_url=base_url, api_key=api_key or os.environ.get("OPEN_WEIGHT_API_KEY", "dummy"),
                                 max_retries=0, timeout=300)
        self.client = client
        self.messages: list[dict[str, Any]] = []
        self.tools: list[dict[str, Any]] = []

    def start(self, system: str, user: str, tools: list[ToolSpec]) -> None:
        self.messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        self.tools = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                         "parameters": t.input_schema}} for t in tools]

    def request_extras(self) -> dict[str, Any]:
        return {}

    def check_served(self, resp: Any) -> str | None:
        return None

    async def step(self) -> Step:
        kwargs: dict[str, Any] = {}
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        extra = self.request_extras()
        if extra:
            kwargs["extra_body"] = extra
        resp = await call_with_retry(lambda: self.client.chat.completions.create(
            model=self.model, messages=self.messages, tools=self.tools, tool_choice="auto",
            max_tokens=self.max_tokens, **kwargs))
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
            for tc, call in zip(entry["tool_calls"], calls, strict=True):
                if call.parse_error:
                    # The model's malformed arguments are graded (a validation failure) but replayed as an empty
                    # object: some providers reject a request whose history holds invalid JSON, which would turn
                    # a model mistake into an API error.
                    tc.setdefault("function", {})["arguments"] = "{}"
        reasoning_details = _extra(msg, "reasoning_details")
        if reasoning_details:
            entry["reasoning_details"] = reasoning_details  # replayed unchanged on the next turn
        self.messages.append(entry)

        u = resp.usage
        prompt = (u.prompt_tokens or 0) if u else 0
        cached = (_extra(_extra(u, "prompt_tokens_details"), "cached_tokens") or 0) if u else 0
        written = (_extra(_extra(u, "prompt_tokens_details"), "cache_write_tokens") or 0) if u else 0
        reasoning = (_extra(_extra(u, "completion_tokens_details"), "reasoning_tokens") or 0) if u else 0
        # OpenAI-style prompt_tokens include cached and cache-written tokens; Usage keeps them apart, as the
        # Anthropic backend does.
        usage = Usage(input_tokens=prompt - cached - written, output_tokens=(u.completion_tokens or 0) if u else 0,
                      cache_read_tokens=cached, cache_write_tokens=written)
        detail: dict[str, Any] = {"served_model": getattr(resp, "model", None), "provider": _extra(resp, "provider"),
                                  "reasoning_tokens": reasoning, "response_id": getattr(resp, "id", None)}
        billed = _extra(u, "cost")
        if billed is not None:
            detail["cost_usd"] = float(billed)
        integrity = self.check_served(resp)
        if choice.finish_reason == "error":
            integrity = integrity or "the provider ended the response with finish_reason error"
        if integrity:
            detail["integrity_error"] = integrity
        stop = {"tool_calls": "tool_use", "stop": "end_turn", "length": "max_tokens"}.get(choice.finish_reason or "",
                                                                                         choice.finish_reason or "")
        return Step(text=msg.content or "", tool_calls=calls, stop_reason=stop, usage=usage, detail=detail)

    def add_user_message(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})

    def add_tool_results(self, results: list[tuple[str, str, bool]]) -> None:
        for tid, content, is_error in results:
            self.messages.append({"role": "tool", "tool_call_id": tid,
                                  "content": ("ERROR: " + content) if is_error else content})


class OpenRouterBackend(OpenAICompatBackend):
    """A roster model on OpenRouter, pinned to its registered endpoint."""

    def __init__(self, model: str, *, effort: str | None, max_tokens: int, client: Any = None,
                 prompt_cache: bool = False):
        from evals.registry import roster

        r = roster()
        entry = r.get(model)
        if entry is None:
            raise ValueError(f"{model} is not in evals/models.yaml")
        self.entry = entry
        self.effort = effort
        self.prompt_cache = prompt_cache
        if client is None:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(base_url=r.base_url, api_key=os.environ.get("OPENROUTER_API_KEY", "dummy"),
                                 max_retries=0, timeout=300)
        super().__init__(model, base_url=r.base_url, max_tokens=max_tokens, temperature=entry.temperature,
                         client=client)

    def start(self, system: str, user: str, tools: list[ToolSpec]) -> None:
        super().start(system, user, tools)
        if self.prompt_cache and self.model.startswith("anthropic/"):
            # OpenRouter caches an Anthropic prompt only up to an explicit breakpoint. One on the system prompt
            # caches the tool list and the system prompt, the part every turn repeats. Other providers on the
            # roster cache automatically and get the plain string.
            self.messages[0]["content"] = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]

    def request_extras(self) -> dict[str, Any]:
        body: dict[str, Any] = {
            "provider": {"only": [self.entry.endpoint], "order": [self.entry.endpoint], "allow_fallbacks": False,
                         "require_parameters": True},
            "usage": {"include": True},
        }
        if self.effort:
            body["reasoning"] = {"effort": self.effort}
        return body

    def check_served(self, resp: Any) -> str | None:
        provider = _extra(resp, "provider")
        if provider is not None and str(provider).lower() != self.entry.provider_name.lower():
            return f"served by {provider}, pinned to {self.entry.provider_name}"
        served = getattr(resp, "model", None) or ""
        accepted = [self.model.split(":")[0]] + ([self.entry.canonical_slug] if self.entry.canonical_slug else [])
        if served and not any(served.startswith(a) for a in accepted):
            return f"served model {served}, requested {self.model}"
        return None
