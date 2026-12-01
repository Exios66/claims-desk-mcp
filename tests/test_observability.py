"""Traces link client and server; metrics and the audit summary count the right things."""

from __future__ import annotations

import json
import sys

import pytest
from opentelemetry import metrics, trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from claims_mcp.audit_report import summarize
from claims_mcp.config import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT))
from agent.backends.oracle import OracleBackend
from agent.harness import HarnessOptions, run_episode

pytestmark = pytest.mark.anyio
SPANS = InMemorySpanExporter()
READER = InMemoryMetricReader()


@pytest.fixture(scope="module", autouse=True)
def providers():
    tp = TracerProvider()
    tp.add_span_processor(SimpleSpanProcessor(SPANS))
    trace.set_tracer_provider(tp)
    metrics.set_meter_provider(MeterProvider(metric_readers=[READER]))
    yield


def case(pred) -> dict:
    return next(
        c for c in map(json.loads, (REPO_ROOT / "evals" / "cases" / "all.jsonl").read_text().splitlines()) if pred(c)
    )


async def test_client_and_server_spans_share_one_trace():
    SPANS.clear()
    c = case(lambda c: c["slice"] == "multi_step" and len(c["oracle_calls"]) == 3)
    await run_episode(c, OracleBackend(c), HarnessOptions())
    spans = SPANS.get_finished_spans()
    names = [s.name for s in spans]
    assert "agent.episode" in names and names.count("agent.tool_call") == 3
    assert "tool.execute" in names and "sql.query" in names  # server-side spans
    episode = next(s for s in spans if s.name == "agent.episode")
    server = [s for s in spans if s.name == "tool.execute"]
    assert server and all(s.context.trace_id == episode.context.trace_id for s in server)


async def test_tool_metrics_are_recorded():
    c = case(lambda c: c["slice"] == "single_lookup")
    await run_episode(c, OracleBackend(c), HarnessOptions())
    data = READER.get_metrics_data()
    names = {m.name for rm in data.resource_metrics for sm in rm.scope_metrics for m in sm.metrics}
    assert {"claims_mcp.tool.calls", "claims_mcp.tool.duration"} <= names


def test_audit_summary():
    lines = [
        {
            "type": "call",
            "caller": "ADJ-05",
            "role": "adjuster",
            "tool": "get_claim",
            "status": "ok",
            "latency_ms": 2.0,
        },
        {
            "type": "call",
            "caller": "ADJ-05",
            "role": "adjuster",
            "tool": "get_claim",
            "status": "error",
            "latency_ms": 4.0,
        },
        {
            "type": "call",
            "caller": "v1",
            "role": "viewer",
            "tool": "add_claim_note",
            "status": "denied",
            "latency_ms": 0.1,
        },
        {
            "type": "change",
            "caller": "ADJ-05",
            "role": "adjuster",
            "tool": "add_claim_note",
            "entity": "CLM-2026-000001",
            "before": None,
            "after": {},
        },
    ]
    s = summarize(lines)
    assert s["calls"] == 3 and s["callers"] == 2
    assert s["tools"]["get_claim"]["error_rate"] == 0.5
    assert s["denials_by_role"] == {"viewer": 1} and s["writes"]["total"] == 1
