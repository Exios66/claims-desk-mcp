"""OpenTelemetry traces and metrics.

The MCP SDK opens a span per MCP request and carries W3C trace context in each request's ``_meta``,
so a client span (the eval harness's tool call) and the server's spans join one trace. We add spans
for tool execution and SQL, and two metrics: ``claims_mcp.tool.calls`` (counter, by tool, role and
status) and ``claims_mcp.tool.duration`` (histogram, milliseconds). With no SDK configured they are no-ops.

To export, install the ``telemetry`` extra and set OTEL_EXPORTER_OTLP_ENDPOINT (for example
http://localhost:4318 for the Jaeger container in deploy/compose.yaml).
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager

from opentelemetry import metrics, trace

log = logging.getLogger(__name__)
tracer = trace.get_tracer("claims_mcp")
meter = metrics.get_meter("claims_mcp")
tool_calls = meter.create_counter("claims_mcp.tool.calls", unit="1", description="Tool calls by tool, role and status")
tool_duration = meter.create_histogram("claims_mcp.tool.duration", unit="ms", description="Tool call latency")
_configured = False


def setup_tracing(service_name: str = "claims-desk-mcp") -> bool:
    """Export traces and metrics over OTLP/HTTP when OTEL_EXPORTER_OTLP_ENDPOINT is set."""
    global _configured
    if _configured or not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return _configured
    try:
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        log.warning("OTEL_EXPORTER_OTLP_ENDPOINT is set but the telemetry extra is not installed")
        return False
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=[
        PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=15_000)]))
    _configured = True
    return True


@contextmanager
def span(name: str, **attributes: object) -> Iterator[trace.Span]:
    with tracer.start_as_current_span(name) as s:
        for k, v in attributes.items():
            if v is not None:
                s.set_attribute(k, v if isinstance(v, (str, int, float, bool)) else str(v))
        yield s


def record_call(tool: str, role: str, status: str, latency_ms: float) -> None:
    attrs = {"mcp.tool.name": tool, "enduser.role": role, "status": status}
    tool_calls.add(1, attrs)
    tool_duration.record(latency_ms, attrs)
