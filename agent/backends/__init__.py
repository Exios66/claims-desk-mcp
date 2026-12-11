"""Model backends. Each keeps its own conversation in its provider's message format."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    parse_error: str | None = None  # set when the model's arguments weren't valid JSON


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    def add(self, other: Usage) -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.cache_read_tokens += other.cache_read_tokens
        self.cache_write_tokens += other.cache_write_tokens


@dataclass
class Step:
    text: str
    tool_calls: list[ToolCall]
    stop_reason: str
    usage: Usage
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


class Backend(Protocol):
    model: str

    def start(self, system: str, user: str, tools: list[ToolSpec]) -> None: ...
    async def step(self) -> Step: ...
    def add_tool_results(self, results: list[tuple[str, str, bool]]) -> None: ...
    # Optional: def add_user_message(self, text: str) -> None, for the harness's one-time answer repair.
