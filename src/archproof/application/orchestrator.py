from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from time import perf_counter
from typing import TypeVar

from pydantic import BaseModel

from archproof.application.budget import BudgetTracker
from archproof.application.diff import changed_paths, parse_unified_diff
from archproof.application.gate import FindingEvidenceGate
from archproof.application.ports import (
    AnalysisRepository,
    DecisionRetriever,
    ModelProvider,
    TraceSink,
)
from archproof.application.tracing import NoopTraceSink
from archproof.domain.errors import AnalysisTimeoutError, BudgetExceededError
from archproof.domain.ids import sha256_text, stable_id
from archproof.domain.models import (
    AnalysisBudget,
    AnalysisOutcome,
    AnalysisReport,
    AnalysisState,
    AssessmentConclusion,
    BudgetUsage,
    ChangedCode,
    ConflictAssessment,
    DecisionRecord,
    PullRequestContext,
    ReviewFinding,
    StateEvent,
    StateEventStatus,
)

T = TypeVar("T")


def _digest(value: object) -> str:
    payload: object
    if isinstance(value, BaseModel):
        payload = value.model_dump(mode="json")
    elif isinstance(value, tuple) and all(isinstance(item, BaseModel) for item in value):
        payload = [item.model_dump(mode="json") for item in value]
    else:
        payload = value
    return sha256_text(json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")))


class PullRequestReviewOrchestrator:
    def __init__(
        self,
        *,
        provider: ModelProvider,
        retriever: DecisionRetriever,
        analyses: AnalysisRepository,
        gate: FindingEvidenceGate | None = None,
        trace_sink: TraceSink | None = None,
        analysis_version: str = "archproof-v1",
    ) -> None:
        self._provider = provider
        self._retriever = retriever
        self._analyses = analyses
        self._gate = gate or FindingEvidenceGate()
        self._trace = trace_sink or NoopTraceSink()
        self._analysis_version = analysis_version

    def review(
        self,
        context: PullRequestContext,
        *,
        budget: AnalysisBudget | None = None,
    ) -> AnalysisReport:
        selected_budget = budget or AnalysisBudget()
        idempotency_key = stable_id(
            "analysis-key",
            context.tenant_id,
            context.repository_id,
            context.pull_request_number,
            context.head_sha,
            self._analysis_version,
        )
        cached = self._analyses.get_by_idempotency_key(idempotency_key)
        if cached is not None:
            return cached

        analysis_id = stable_id("analysis", idempotency_key)
        started_at = datetime.now(UTC)
        tracker = BudgetTracker(selected_budget)
        events: list[StateEvent] = []

        try:
            paths = self._run_state(
                AnalysisState.COLLECT_CONTEXT,
                context,
                lambda: self._collect_context(context, tracker),
                tracker,
                events,
                "PR context fixed to head SHA",
            )
            if not paths:
                return self._finish(
                    analysis_id=analysis_id,
                    idempotency_key=idempotency_key,
                    context=context,
                    outcome=AnalysisOutcome.ABSTAINED,
                    events=events,
                    budget=selected_budget,
                    usage=tracker.snapshot(),
                    started_at=started_at,
                    abstain_reason="diff_has_no_changed_files",
                )

            decisions = self._run_state(
                AnalysisState.RETRIEVE_DECISIONS,
                paths,
                lambda: self._retrieve(context, paths, tracker),
                tracker,
                events,
                "active decisions retrieved within tenant and repository scope",
            )
            if not decisions:
                events[-1] = events[-1].model_copy(update={"status": StateEventStatus.ABSTAINED})
                return self._finish(
                    analysis_id=analysis_id,
                    idempotency_key=idempotency_key,
                    context=context,
                    outcome=AnalysisOutcome.ABSTAINED,
                    events=events,
                    budget=selected_budget,
                    usage=tracker.snapshot(),
                    started_at=started_at,
                    abstain_reason="no_applicable_active_decision",
                )

            changed_code = self._run_state(
                AnalysisState.INSPECT_CHANGED_CODE,
                context.diff,
                lambda: self._inspect(context.diff, tracker),
                tracker,
                events,
                "changed lines parsed from unified diff",
            )
            if not changed_code.added_lines:
                events[-1] = events[-1].model_copy(update={"status": StateEventStatus.ABSTAINED})
                return self._finish(
                    analysis_id=analysis_id,
                    idempotency_key=idempotency_key,
                    context=context,
                    outcome=AnalysisOutcome.ABSTAINED,
                    events=events,
                    budget=selected_budget,
                    usage=tracker.snapshot(),
                    started_at=started_at,
                    abstain_reason="no_added_lines_to_assess",
                )

            assessment = self._run_state(
                AnalysisState.ASSESS_CONFLICTS,
                (changed_code, decisions),
                lambda: self._assess(context, changed_code, decisions, tracker),
                tracker,
                events,
                "provider returned a structured conflict assessment",
            )
            if assessment.conclusion is AssessmentConclusion.ABSTAIN:
                events[-1] = events[-1].model_copy(update={"status": StateEventStatus.ABSTAINED})
                return self._finish(
                    analysis_id=analysis_id,
                    idempotency_key=idempotency_key,
                    context=context,
                    outcome=AnalysisOutcome.ABSTAINED,
                    events=events,
                    budget=selected_budget,
                    usage=tracker.snapshot(),
                    started_at=started_at,
                    abstain_reason=assessment.reason,
                )

            gate_result = self._run_state(
                AnalysisState.VERIFY_EVIDENCE,
                assessment,
                lambda: self._gate.verify(
                    analysis_id=analysis_id,
                    analysis_version=self._analysis_version,
                    context=context,
                    changed_code=changed_code,
                    decisions=decisions,
                    candidates=assessment.candidates,
                ),
                tracker,
                events,
                "candidate findings passed deterministic evidence gates",
            )
            if assessment.conclusion is AssessmentConclusion.FINDING and not gate_result.findings:
                events[-1] = events[-1].model_copy(update={"status": StateEventStatus.ABSTAINED})
                return self._finish(
                    analysis_id=analysis_id,
                    idempotency_key=idempotency_key,
                    context=context,
                    outcome=AnalysisOutcome.ABSTAINED,
                    events=events,
                    budget=selected_budget,
                    usage=tracker.snapshot(),
                    started_at=started_at,
                    abstain_reason="all_candidates_rejected:"
                    + ",".join(gate_result.rejection_reasons),
                )

            outcome = (
                AnalysisOutcome.COMPLETED_WITH_FINDINGS
                if gate_result.findings
                else AnalysisOutcome.COMPLETED_WITHOUT_FINDINGS
            )
            self._run_state(
                AnalysisState.EMIT_FINDINGS,
                gate_result,
                lambda: {
                    "outcome": outcome.value,
                    "finding_ids": [item.finding_id for item in gate_result.findings],
                },
                tracker,
                events,
                "authoritative output prepared for adapters",
            )
            return self._finish(
                analysis_id=analysis_id,
                idempotency_key=idempotency_key,
                context=context,
                outcome=outcome,
                events=events,
                budget=selected_budget,
                usage=tracker.snapshot(),
                started_at=started_at,
                findings=gate_result.findings,
            )
        except BudgetExceededError as exc:
            return self._finish(
                analysis_id=analysis_id,
                idempotency_key=idempotency_key,
                context=context,
                outcome=AnalysisOutcome.BUDGET_EXHAUSTED,
                events=events,
                budget=selected_budget,
                usage=tracker.snapshot(),
                started_at=started_at,
                failure_reason=str(exc),
            )
        except AnalysisTimeoutError as exc:
            return self._finish(
                analysis_id=analysis_id,
                idempotency_key=idempotency_key,
                context=context,
                outcome=AnalysisOutcome.TIMED_OUT,
                events=events,
                budget=selected_budget,
                usage=tracker.snapshot(),
                started_at=started_at,
                failure_reason=str(exc),
            )
        except Exception as exc:
            return self._finish(
                analysis_id=analysis_id,
                idempotency_key=idempotency_key,
                context=context,
                outcome=AnalysisOutcome.FAILED,
                events=events,
                budget=selected_budget,
                usage=tracker.snapshot(),
                started_at=started_at,
                failure_reason=f"{type(exc).__name__}: {exc}",
            )

    @staticmethod
    def _collect_context(
        context: PullRequestContext,
        tracker: BudgetTracker,
    ) -> tuple[str, ...]:
        tracker.consume_tool_call()
        return changed_paths(context.diff)

    def _retrieve(
        self,
        context: PullRequestContext,
        paths: tuple[str, ...],
        tracker: BudgetTracker,
    ) -> tuple[DecisionRecord, ...]:
        tracker.consume_tool_call()
        return self._retriever.retrieve(context, paths, context.diff)

    @staticmethod
    def _inspect(diff: str, tracker: BudgetTracker) -> ChangedCode:
        tracker.consume_tool_call()
        return parse_unified_diff(diff)

    def _assess(
        self,
        context: PullRequestContext,
        changed_code: ChangedCode,
        decisions: tuple[DecisionRecord, ...],
        tracker: BudgetTracker,
    ) -> ConflictAssessment:
        assessment = self._provider.assess_conflicts(context, changed_code, decisions)
        tracker.consume_model_call(assessment.usage)
        return assessment

    def _run_state(
        self,
        state: AnalysisState,
        input_value: object,
        action: Callable[[], T],
        tracker: BudgetTracker,
        events: list[StateEvent],
        reason: str,
    ) -> T:
        tracker.consume_state_transition()
        started = perf_counter()
        try:
            output = action()
            tracker.check_timeout()
        except Exception as exc:
            event = StateEvent(
                state=state,
                status=StateEventStatus.FAILED,
                reason=type(exc).__name__,
                elapsed_ms=(perf_counter() - started) * 1000,
                input_digest=_digest(input_value),
                output_digest=_digest({"error_type": type(exc).__name__}),
            )
            events.append(event)
            self._trace.record_state(event)
            raise
        event = StateEvent(
            state=state,
            status=StateEventStatus.COMPLETED,
            reason=reason,
            elapsed_ms=(perf_counter() - started) * 1000,
            input_digest=_digest(input_value),
            output_digest=_digest(output),
        )
        events.append(event)
        self._trace.record_state(event)
        return output

    def _finish(
        self,
        *,
        analysis_id: str,
        idempotency_key: str,
        context: PullRequestContext,
        outcome: AnalysisOutcome,
        events: list[StateEvent],
        budget: AnalysisBudget,
        usage: BudgetUsage,
        started_at: datetime,
        findings: tuple[ReviewFinding, ...] = (),
        abstain_reason: str | None = None,
        failure_reason: str | None = None,
    ) -> AnalysisReport:
        report = AnalysisReport(
            analysis_id=analysis_id,
            idempotency_key=idempotency_key,
            tenant_id=context.tenant_id,
            repository_id=context.repository_id,
            pull_request_number=context.pull_request_number,
            head_sha=context.head_sha,
            analysis_version=self._analysis_version,
            outcome=outcome,
            findings=findings,
            abstain_reason=abstain_reason,
            failure_reason=failure_reason,
            events=tuple(events),
            budget=budget,
            usage=usage,
            started_at=started_at,
            completed_at=datetime.now(UTC),
        )
        self._analyses.save(report)
        self._trace.record_report(report)
        return report
