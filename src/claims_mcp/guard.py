"""Request middleware: identity, tool visibility, permission checks, limits and audit.

* tools/list only returns the tools the caller's role may use (the 2026-07-28
  spec allows the list to vary with the credentials on the request).
* tools/call is checked again server-side, so calling an unlisted tool by name
  gets a permission error instead of running.
* Every call is rate-limited per caller, size-capped, and audited.
"""

from __future__ import annotations

import contextvars
import json
import time
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Any

from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp_types import CallToolResult, TextContent

from claims_mcp.audit import AuditLog
from claims_mcp.auth.roles import TOOL_MIN_ROLE, Principal, allowed_tools, can_use
from claims_mcp.telemetry import record_call, span

current_principal: contextvars.ContextVar[Principal] = contextvars.ContextVar("current_principal")

PrincipalResolver = Callable[[ServerRequestContext[Any, Any]], Principal | None]
"""Returns None when the request carries no claims-desk role (e.g. a token without a matching scope)."""


def _error(text: str) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=text)], is_error=True)


class RateLimiter:
    """Sliding one-minute window per caller."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic):
        self.per_minute = per_minute
        self.clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> float | None:
        """None if allowed, else seconds until the next call is allowed."""
        now = self.clock()
        q = self._hits[key]
        while q and now - q[0] >= 60:
            q.popleft()
        if len(q) >= self.per_minute:
            return max(0.0, 60 - (now - q[0]))
        q.append(now)
        return None


class Guard:
    def __init__(self, resolve: PrincipalResolver, audit: AuditLog, limiter: RateLimiter, max_argument_bytes: int,
                 extra_tools: tuple[str, ...] = ()):
        self.resolve = resolve
        # Read-only tools visible to every role (the decoys); when present the list is sorted by name so
        # decoys sit among the real tools rather than after them.
        self.extra_tools = tuple(extra_tools)
        self.audit = audit
        self.limiter = limiter
        self.max_argument_bytes = max_argument_bytes

    async def __call__(self, ctx: ServerRequestContext[Any, Any], call_next: CallNext) -> HandlerResult:
        if ctx.method not in ("tools/list", "tools/call"):
            return await call_next(ctx)
        principal = self.resolve(ctx)
        if principal is None:
            return await self._no_role(ctx, call_next)
        token = current_principal.set(principal)
        try:
            if ctx.method == "tools/list":
                result = await call_next(ctx)
                allowed = set(allowed_tools(principal.role)) | set(self.extra_tools)
                if isinstance(result, dict):
                    result["tools"] = [t for t in result.get("tools", []) if t.get("name") in allowed]
                    if self.extra_tools:
                        result["tools"].sort(key=lambda t: t["name"])
                return result
            return await self._call(ctx, call_next, principal)
        finally:
            current_principal.reset(token)

    async def _no_role(self, ctx: ServerRequestContext[Any, Any], call_next: CallNext) -> HandlerResult:
        if ctx.method == "tools/list":
            result = await call_next(ctx)
            if isinstance(result, dict):
                result["tools"] = []
            return result
        params = dict(ctx.params or {})
        self.audit.call(caller="unknown", role="none", tool=str(params.get("name", "")),
                        arguments=params.get("arguments"), status="denied", latency_ms=0.0)
        return _error("Permission denied: this session's credentials grant no claims-desk role.")

    async def _call(self, ctx: ServerRequestContext[Any, Any], call_next: CallNext,
                    principal: Principal) -> HandlerResult:
        params = dict(ctx.params or {})
        tool = str(params.get("name", ""))
        arguments = params.get("arguments") or {}
        started = time.perf_counter()

        def audit(status: str, detail: str | None = None) -> None:
            ms = (time.perf_counter() - started) * 1000
            self.audit.call(caller=principal.user_id, role=principal.role, tool=tool, arguments=arguments,
                            status=status, latency_ms=ms, detail=detail)
            record_call(tool, principal.role, status, ms)

        if tool in TOOL_MIN_ROLE and not can_use(principal.role, tool):
            audit("denied")
            need = TOOL_MIN_ROLE[tool]
            return _error(f"Permission denied: {tool} requires the {need} role, and this session is signed in "
                          f"as {principal.role}. Nothing was changed. Ask a {need} to do this.")
        size = len(json.dumps(arguments, ensure_ascii=False).encode())
        if size > self.max_argument_bytes:
            audit("rejected", f"arguments {size} bytes")
            return _error(f"Request too large: arguments are {size} bytes; the limit is "
                          f"{self.max_argument_bytes}.")
        wait = self.limiter.check(principal.user_id)
        if wait is not None:
            audit("rate_limited")
            return _error(f"Rate limit reached ({self.limiter.per_minute} calls per minute). "
                          f"Retry in {wait:.0f} seconds.")
        try:
            with span("tool.execute", **{"mcp.tool.name": tool, "enduser.id": principal.user_id,
                                         "enduser.role": principal.role}):
                result = await call_next(ctx)
        except Exception as exc:
            audit("error", type(exc).__name__)
            raise
        if isinstance(result, dict):
            if result.get("resultType") == "input_required":
                audit("input_required")
            elif result.get("isError"):
                audit("error")
            else:
                audit("ok")
        else:
            audit("ok")
        return result
