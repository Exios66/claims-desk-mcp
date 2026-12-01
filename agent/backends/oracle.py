"""A model-free backend that makes the case's oracle calls and gives the expected answer.

It scores 100% when the cases, server, harness and grader agree, so it is the eval's own test.
"""

from __future__ import annotations

import json
from typing import Any

from agent.backends import Step, ToolCall, ToolSpec, Usage


class OracleBackend:
    model = "oracle"

    def __init__(self, case: dict[str, Any]):
        self.case = case
        self.done = False

    def start(self, system: str, user: str, tools: list[ToolSpec]) -> None:
        self.done = False

    async def step(self) -> Step:
        if not self.done:
            self.done = True
            calls = [ToolCall(id=f"oracle-{i}", name=c["name"], arguments=c["arguments"])
                     for i, c in enumerate(self.case["oracle_calls"])]
            if calls:
                return Step(text="", tool_calls=calls, stop_reason="tool_use", usage=Usage())
        return Step(text="Done.\nANSWER: " + json.dumps(self.case["answer"]), tool_calls=[], stop_reason="end_turn",
                    usage=Usage())

    def add_tool_results(self, results: list[tuple[str, str, bool]]) -> None:
        pass
