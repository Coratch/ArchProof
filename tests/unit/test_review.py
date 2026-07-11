from __future__ import annotations

from archproof.application.budget import BudgetTracker
from archproof.application.gate import FindingEvidenceGate
from archproof.application.orchestrator import PullRequestReviewOrchestrator
from archproof.application.renderers import render_json, render_markdown
from archproof.application.repositories import InMemoryAnalysisRepository
from archproof.demo import OBSERVED_AT, REPOSITORY_ID, TENANT_ID
from archproof.domain.errors import AnalysisTimeoutError, BudgetExceededError
from archproof.domain.models import (
    AnalysisBudget,
    AnalysisOutcome,
    CandidateFinding,
    CodeLocation,
    PullRequestContext,
    Severity,
)


def _context(project_root, name: str, number: int = 1) -> PullRequestContext:
    return PullRequestContext(
        tenant_id=TENANT_ID,
        repository_id=REPOSITORY_ID,
        pull_request_number=number,
        head_sha=f"{number:040x}",
        diff=(project_root / f"examples/demo/diffs/{name}.diff").read_text(),
        observed_at=OBSERVED_AT,
    )


def test_violation_publishes_evidence_backed_finding(demo_runtime, project_root) -> None:
    report = demo_runtime.orchestrator.review(_context(project_root, "violation"))

    assert report.outcome is AnalysisOutcome.COMPLETED_WITH_FINDINGS
    assert len(report.findings) == 1
    finding = report.findings[0]
    assert finding.code_locations[0].line_start == 2
    assert len(finding.evidence_refs) == 2
    assert all(str(item.url).startswith("https://github.com/") for item in finding.evidence_refs)
    assert [event.state.value for event in report.events] == [
        "collect_context",
        "retrieve_decisions",
        "inspect_changed_code",
        "assess_conflicts",
        "verify_evidence",
        "emit_findings",
    ]
    assert report.usage.model_calls == 1
    assert report.usage.tool_calls == 3


def test_compliant_and_out_of_scope_changes_do_not_warn(demo_runtime, project_root) -> None:
    compliant = demo_runtime.orchestrator.review(_context(project_root, "compliant", 2))
    insufficient = demo_runtime.orchestrator.review(_context(project_root, "insufficient", 3))

    assert compliant.outcome is AnalysisOutcome.COMPLETED_WITHOUT_FINDINGS
    assert compliant.findings == ()
    assert insufficient.outcome is AnalysisOutcome.ABSTAINED
    assert insufficient.abstain_reason == "no_applicable_active_decision"


def test_same_analysis_is_idempotent(demo_runtime, project_root) -> None:
    context = _context(project_root, "violation", 4)

    first = demo_runtime.orchestrator.review(context)
    second = demo_runtime.orchestrator.review(context)

    assert first == second
    assert first.completed_at == second.completed_at


def test_model_call_budget_prevents_publication(demo_runtime, project_root) -> None:
    report = demo_runtime.orchestrator.review(
        _context(project_root, "violation", 5),
        budget=AnalysisBudget(max_model_calls=0),
    )

    assert report.outcome is AnalysisOutcome.BUDGET_EXHAUSTED
    assert report.findings == ()
    assert "model call budget" in (report.failure_reason or "")


def test_budget_tracker_enforces_timeout_and_tool_limit() -> None:
    moments = iter((0.0, 0.0, 2.0))
    tracker = BudgetTracker(AnalysisBudget(timeout_seconds=1.0), clock=lambda: next(moments))
    tracker.consume_state_transition()
    try:
        tracker.consume_tool_call()
    except AnalysisTimeoutError:
        pass
    else:
        raise AssertionError("timeout should be enforced")

    limited = BudgetTracker(AnalysisBudget(max_tool_calls=0))
    try:
        limited.consume_tool_call()
    except BudgetExceededError:
        pass
    else:
        raise AssertionError("tool limit should be enforced")


def test_evidence_gate_rejects_location_not_in_diff(demo_runtime, project_root) -> None:
    context = _context(project_root, "violation", 6)
    decision = demo_runtime.decisions.list_for_repository(TENANT_ID, REPOSITORY_ID)[0]
    changed_code = __import__(
        "archproof.application.diff",
        fromlist=["parse_unified_diff"],
    ).parse_unified_diff(context.diff)
    candidate = CandidateFinding(
        decision_id=decision.id,
        severity=Severity.HIGH,
        confidence=0.99,
        summary="bad location",
        explanation="candidate points outside the actual diff",
        affected_files=("src/payments/http.py",),
        code_locations=(CodeLocation(path="src/payments/http.py", line_start=999, line_end=999),),
        evidence_refs=tuple(item.evidence_id for item in decision.evidence),
        suggested_action="fix it",
    )

    result = FindingEvidenceGate().verify(
        analysis_id="analysis_test",
        analysis_version="test",
        context=context,
        changed_code=changed_code,
        decisions=(decision,),
        candidates=(candidate,),
    )

    assert result.findings == ()
    assert result.rejection_reasons == (f"{decision.id}: code_location_not_in_diff",)


def test_evidence_gate_rejects_fabricated_evidence_and_tenant(
    demo_runtime,
    project_root,
) -> None:
    context = _context(project_root, "violation", 61)
    decision = demo_runtime.decisions.list_for_repository(TENANT_ID, REPOSITORY_ID)[0]
    changed_code = __import__(
        "archproof.application.diff",
        fromlist=["parse_unified_diff"],
    ).parse_unified_diff(context.diff)
    base = {
        "decision_id": decision.id,
        "severity": Severity.HIGH,
        "confidence": 0.99,
        "summary": "candidate",
        "explanation": "candidate",
        "affected_files": ("src/payments/http.py",),
        "code_locations": (CodeLocation(path="src/payments/http.py", line_start=2, line_end=2),),
        "suggested_action": "use the service",
    }
    fabricated = CandidateFinding(evidence_refs=("evidence_fabricated",), **base)
    evidence_result = FindingEvidenceGate().verify(
        analysis_id="analysis_test",
        analysis_version="test",
        context=context,
        changed_code=changed_code,
        decisions=(decision,),
        candidates=(fabricated,),
    )
    assert evidence_result.rejection_reasons == (f"{decision.id}: evidence_not_on_decision",)

    valid_candidate = CandidateFinding(
        evidence_refs=tuple(item.evidence_id for item in decision.evidence),
        **base,
    )
    tenant_result = FindingEvidenceGate().verify(
        analysis_id="analysis_test",
        analysis_version="test",
        context=context,
        changed_code=changed_code,
        decisions=(decision.model_copy(update={"tenant_id": "other-tenant"}),),
        candidates=(valid_candidate,),
    )
    assert tenant_result.rejection_reasons == (f"{decision.id}: tenant_mismatch",)


def test_renderers_include_links_and_abstain_reason(demo_runtime, project_root) -> None:
    finding_report = demo_runtime.orchestrator.review(_context(project_root, "violation", 7))
    abstain_report = demo_runtime.orchestrator.review(_context(project_root, "insufficient", 8))

    markdown = render_markdown(finding_report)
    assert "https://github.com/acme/payments-demo/pull/17" in markdown
    assert "src/payments/http.py:2-2" in markdown
    assert "hidden chain-of-thought" in markdown
    assert '"outcome":"completed_with_findings"' not in render_json(finding_report)
    assert '"outcome": "completed_with_findings"' in render_json(finding_report)
    assert "no_applicable_active_decision" in render_markdown(abstain_report)


def test_unexpected_retrieval_failure_becomes_failed_report(
    demo_runtime,
    project_root,
) -> None:
    class FailingRetriever:
        def retrieve(self, *args, **kwargs):
            raise RuntimeError("database unavailable")

    orchestrator = PullRequestReviewOrchestrator(
        provider=demo_runtime.provider,
        retriever=FailingRetriever(),
        analyses=InMemoryAnalysisRepository(),
    )
    report = orchestrator.review(_context(project_root, "violation", 9))

    assert report.outcome is AnalysisOutcome.FAILED
    assert report.findings == ()
    assert "database unavailable" in (report.failure_reason or "")
