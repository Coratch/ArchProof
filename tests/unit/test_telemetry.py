from __future__ import annotations

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from archproof.demo import run_demo
from archproof.telemetry import OpenTelemetryTraceSink


def test_telemetry_records_only_safe_state_and_run_metadata(project_root) -> None:
    exporter = InMemorySpanExporter()
    sink = OpenTelemetryTraceSink("archproof-test", exporter)
    report, _ = run_demo(project_root)

    for event in report.events:
        sink.record_state(event)
    sink.record_report(report)

    spans = exporter.get_finished_spans()
    assert len(spans) == len(report.events) + 1
    analysis = next(span for span in spans if span.name == "archproof.analysis")
    attributes = dict(analysis.attributes or {})
    assert attributes["archproof.analysis_id"] == report.analysis_id
    assert attributes["archproof.finding_count"] == 1
    assert attributes["archproof.tenant_hash"] != report.tenant_id
    assert all("diff" not in key and "code" not in key for key in attributes)
