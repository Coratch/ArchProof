from __future__ import annotations

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    ConsoleSpanExporter,
    SimpleSpanProcessor,
    SpanExporter,
)

from archproof.domain.models import AnalysisReport, StateEvent


class OpenTelemetryTraceSink:
    def __init__(self, service_name: str, exporter: SpanExporter | None = None) -> None:
        provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
        if exporter is not None:
            provider.add_span_processor(SimpleSpanProcessor(exporter))
        trace.set_tracer_provider(provider)
        self._tracer = trace.get_tracer("archproof")

    def record_state(self, event: StateEvent) -> None:
        with self._tracer.start_as_current_span(f"archproof.state.{event.state.value}") as span:
            span.set_attribute("archproof.state", event.state.value)
            span.set_attribute("archproof.status", event.status.value)
            span.set_attribute("archproof.reason", event.reason)
            span.set_attribute("archproof.elapsed_ms", event.elapsed_ms)
            span.set_attribute("archproof.input_digest", event.input_digest)
            span.set_attribute("archproof.output_digest", event.output_digest)

    def record_report(self, report: AnalysisReport) -> None:
        with self._tracer.start_as_current_span("archproof.analysis") as span:
            span.set_attribute("archproof.analysis_id", report.analysis_id)
            span.set_attribute("archproof.tenant_hash", _opaque(report.tenant_id))
            span.set_attribute("archproof.repository_hash", _opaque(report.repository_id))
            span.set_attribute("archproof.outcome", report.outcome.value)
            span.set_attribute("archproof.finding_count", len(report.findings))
            span.set_attribute("archproof.model_calls", report.usage.model_calls)
            span.set_attribute("archproof.tool_calls", report.usage.tool_calls)
            span.set_attribute("archproof.input_tokens", report.usage.input_tokens)
            span.set_attribute("archproof.output_tokens", report.usage.output_tokens)
            span.set_attribute("archproof.cost_microusd", report.usage.cost_microusd)


def console_trace_sink(service_name: str = "archproof") -> OpenTelemetryTraceSink:
    return OpenTelemetryTraceSink(service_name, ConsoleSpanExporter())


def _opaque(value: str) -> str:
    import hashlib

    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
