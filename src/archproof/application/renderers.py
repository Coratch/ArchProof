from __future__ import annotations

from archproof.domain.models import AnalysisReport


def render_json(report: AnalysisReport) -> str:
    return report.model_dump_json(indent=2)


def render_markdown(report: AnalysisReport) -> str:
    lines = [
        "# ArchProof architecture review",
        "",
        f"- Outcome: **{report.outcome.value}**",
        f"- Analysis: {report.analysis_id}",
        f"- Repository: {report.repository_id}",
        f"- Pull request: #{report.pull_request_number}",
        f"- Head SHA: {report.head_sha}",
        f"- Analysis version: {report.analysis_version}",
        "",
    ]
    if report.abstain_reason:
        lines.extend(
            [
                "## Abstained",
                "",
                f"ArchProof did not publish a finding: {report.abstain_reason}.",
                "",
            ]
        )
    if report.failure_reason:
        lines.extend(["## Analysis failure", "", report.failure_reason, ""])
    for index, finding in enumerate(report.findings, start=1):
        lines.extend(
            [
                f"## {index}. {finding.summary}",
                "",
                f"- Severity: **{finding.severity.value}**",
                f"- Confidence: {finding.confidence:.2f}",
                f"- Decision: {finding.decision_id} (version {finding.decision_version})",
                "- Code:",
            ]
        )
        lines.extend(
            f"  - {location.path}:{location.line_start}-{location.line_end}"
            for location in finding.code_locations
        )
        lines.extend(["", finding.explanation, "", "Evidence:"])
        lines.extend(
            (
                f"- [{evidence.source_type.value}:{evidence.source_id} "
                f"({evidence.locator})]({evidence.url})"
            )
            for evidence in finding.evidence_refs
        )
        lines.extend(["", f"Suggested action: {finding.suggested_action}", ""])
    lines.extend(
        [
            "## Bounded execution",
            "",
            (
                f"- State transitions: {report.usage.state_transitions}/"
                f"{report.budget.max_state_transitions}"
            ),
            f"- Model calls: {report.usage.model_calls}/{report.budget.max_model_calls}",
            f"- Tool calls: {report.usage.tool_calls}/{report.budget.max_tool_calls}",
            f"- Tokens: {report.usage.input_tokens} in / {report.usage.output_tokens} out",
            "",
            "No hidden chain-of-thought is stored or displayed.",
        ]
    )
    return "\n".join(lines) + "\n"
