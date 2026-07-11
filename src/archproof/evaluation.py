from __future__ import annotations

from pathlib import Path
from time import perf_counter
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from archproof.demo import DemoRuntime
from archproof.domain.models import AnalysisOutcome


class GoldenCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    diff_file: str
    decision_state: str
    expected_outcome: AnalysisOutcome
    expected_findings: int = Field(ge=0)
    expected_path: str | None = None
    expected_line: int | None = None
    minimum_evidence_refs: int = 0


class GoldenDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_version: str
    analysis_version: str
    cases: tuple[GoldenCase, ...]


def evaluate_dataset(project_root: Path, dataset_path: Path) -> dict[str, Any]:
    dataset = GoldenDataset.model_validate_json(dataset_path.read_text(encoding="utf-8"))
    case_results: list[dict[str, Any]] = []
    total_latency_ms = 0.0
    unsupported_findings = 0
    abstained = 0
    true_positives = 0
    false_positives = 0
    false_negatives = 0
    true_negatives = 0

    for index, case in enumerate(dataset.cases, start=1):
        runtime = DemoRuntime(project_root)
        decision = runtime.import_and_approve()
        if case.decision_state == "deprecated":
            runtime.curation.deprecate(
                decision,
                reviewed_by="golden-evaluator",
                note="fixture lifecycle state",
            )
        elif case.decision_state != "active":
            raise ValueError(f"unsupported decision_state: {case.decision_state}")

        started = perf_counter()
        report = runtime.review_diff(
            project_root / case.diff_file,
            pull_request_number=100 + index,
            head_sha=f"{index:040x}",
        )
        latency_ms = (perf_counter() - started) * 1000
        total_latency_ms += latency_ms
        if report.outcome is AnalysisOutcome.ABSTAINED:
            abstained += 1
        expected_positive = case.expected_findings > 0
        actual_positive = bool(report.findings)
        if expected_positive and actual_positive:
            true_positives += 1
        elif expected_positive:
            false_negatives += 1
        elif actual_positive:
            false_positives += 1
        else:
            true_negatives += 1

        errors: list[str] = []
        if report.outcome is not case.expected_outcome:
            errors.append(
                f"outcome expected {case.expected_outcome.value}, got {report.outcome.value}"
            )
        if len(report.findings) != case.expected_findings:
            errors.append(f"findings expected {case.expected_findings}, got {len(report.findings)}")
        if case.expected_path and report.findings:
            locations = report.findings[0].code_locations
            if not any(
                item.path == case.expected_path
                and (case.expected_line is None or item.line_start == case.expected_line)
                for item in locations
            ):
                errors.append("expected code location was not present")
        for finding in report.findings:
            if len(finding.evidence_refs) < case.minimum_evidence_refs:
                errors.append("finding did not meet minimum evidence coverage")
            if not finding.evidence_refs or not finding.code_locations:
                unsupported_findings += 1

        case_results.append(
            {
                "id": case.id,
                "passed": not errors,
                "errors": errors,
                "outcome": report.outcome.value,
                "findings": len(report.findings),
                "latency_ms": round(latency_ms, 3),
                "input_tokens": report.usage.input_tokens,
                "output_tokens": report.usage.output_tokens,
                "cost_microusd": report.usage.cost_microusd,
            }
        )

    passed = sum(1 for item in case_results if item["passed"])
    count = len(case_results)
    return {
        "dataset_version": dataset.dataset_version,
        "analysis_version": dataset.analysis_version,
        "provider": "demo-deterministic",
        "cases": count,
        "passed": passed,
        "failed": count - passed,
        "pass_rate": round(passed / count, 4) if count else 0.0,
        "abstain_rate": round(abstained / count, 4) if count else 0.0,
        "finding_precision": (
            round(true_positives / (true_positives + false_positives), 4)
            if true_positives + false_positives
            else None
        ),
        "finding_recall": (
            round(true_positives / (true_positives + false_negatives), 4)
            if true_positives + false_negatives
            else None
        ),
        "case_classification_accuracy": (
            round((true_positives + true_negatives) / count, 4) if count else 0.0
        ),
        "confusion_counts": {
            "true_positive": true_positives,
            "false_positive": false_positives,
            "false_negative": false_negatives,
            "true_negative": true_negatives,
        },
        "unsupported_findings": unsupported_findings,
        "mean_latency_ms": round(total_latency_ms / count, 3) if count else 0.0,
        "total_cost_microusd": sum(item["cost_microusd"] for item in case_results),
        "case_results": case_results,
        "limitations": [
            "The dataset is intentionally small and synthetic.",
            "The deterministic demo provider does not measure real model quality.",
            "Latency excludes network, GitHub, OpenAI, and PostgreSQL.",
        ],
    }
