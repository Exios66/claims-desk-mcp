"""OpenTelemetry setup.

The MCP SDK already opens a span per MCP request (with the spec's trace-context
metadata, so client and server spans link). We add child spans for tool
execution and SQL. With no exporter configured these are no-ops.

To export, install the ``telemetry`` extra and set OTEL_EXPORTER_OTLP_ENDPOINT
(for example http://localhost:4318 for the Jaeger container in deploy/).
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager

from opentelemetry import trace

log = logging.getLogger(__name__)
tracer = trace.get_tracer("claims_mcp")
_configured = False


def setup_tracing(service_name: str = "claims-desk-mcp") -> bool:
    global _configured
    if _configured or not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return _configured
    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        log.warning("OTEL_EXPORTER_OTLP_ENDPOINT is set but the telemetry extra is not installed")
        return False
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    _configured = True
    return True


@contextmanager
def span(name: str, **attributes: object) -> Iterator[trace.Span]:
    with tracer.start_as_current_span(name) as s:
        for k, v in attributes.items():
            if v is not None:
                s.set_attribute(k, v if isinstance(v, (str, int, float, bool)) else str(v))
        yield s
