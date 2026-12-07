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
    reasoning_tokens: int = 0       # part of output_tokens, where the provider reports it
    reported_cost_usd: float = 0.0  # cost the provider reported (OpenRouter), summed over calls
    cost_reported_calls: int = 0    # how many model calls reported a cost
    model_calls: int = 0            # how many model calls this usage covers (0 = not counted)
    # Calls that reported no cost: their tokens (priced from agent/prices.py), and calls with no usage at all.
    unreported_input_tokens: int = 0
    unreported_output_tokens: int = 0
    unaccounted_calls: int = 0

    def add(self, other: Usage) -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.cache_read_tokens += other.cache_read_tokens
        self.cache_write_tokens += other.cache_write_tokens
        self.reasoning_tokens += other.reasoning_tokens
        self.reported_cost_usd += other.reported_cost_usd
        self.cost_reported_calls += other.cost_reported_calls
        self.model_calls += other.model_calls
        self.unreported_input_tokens += other.unreported_input_tokens
        self.unreported_output_tokens += other.unreported_output_tokens
        self.unaccounted_calls += other.unaccounted_calls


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
