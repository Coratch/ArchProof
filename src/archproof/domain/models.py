from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


def utc_now() -> datetime:
    return datetime.now(UTC)


Confidence = Annotated[float, Field(ge=0.0, le=1.0)]


class SourceType(StrEnum):
    ADR = "adr"
    ISSUE = "issue"
    PULL_REQUEST = "pull_request"
    REVIEW = "review"
    DOCUMENT = "document"


class DecisionStatus(StrEnum):
    CANDIDATE = "candidate"
    ACTIVE = "active"
    REJECTED = "rejected"
    DEPRECATED = "deprecated"
    SUPERSEDED = "superseded"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AssessmentConclusion(StrEnum):
    FINDING = "finding"
    NO_CONFLICT = "no_conflict"
    ABSTAIN = "abstain"


class AnalysisOutcome(StrEnum):
    COMPLETED_WITH_FINDINGS = "completed_with_findings"
    COMPLETED_WITHOUT_FINDINGS = "completed_without_findings"
    ABSTAINED = "abstained"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    BUDGET_EXHAUSTED = "budget_exhausted"


class AnalysisState(StrEnum):
    COLLECT_CONTEXT = "collect_context"
    RETRIEVE_DECISIONS = "retrieve_decisions"
    INSPECT_CHANGED_CODE = "inspect_changed_code"
    ASSESS_CONFLICTS = "assess_conflicts"
    VERIFY_EVIDENCE = "verify_evidence"
    EMIT_FINDINGS = "emit_findings"


class StateEventStatus(StrEnum):
    COMPLETED = "completed"
    ABSTAINED = "abstained"
    FAILED = "failed"


class DomainModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceDocument(DomainModel):
    tenant_id: str = Field(min_length=1)
    repository_id: str = Field(min_length=1)
    source_type: SourceType
    source_id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    url: HttpUrl
    locator: str = Field(min_length=1)
    content: str = Field(min_length=1)


class SourceSnapshot(DomainModel):
    snapshot_id: str
    tenant_id: str
    repository_id: str
    source_type: SourceType
    source_id: str
    version: str
    url: HttpUrl
    locator: str
    content: str
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    captured_at: datetime = Field(default_factory=utc_now)


class EvidenceRef(DomainModel):
    evidence_id: str
    snapshot_id: str
    source_type: SourceType
    repository_id: str
    source_id: str
    version: str
    url: HttpUrl
    locator: str
    excerpt: str = Field(min_length=1, max_length=4000)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    captured_at: datetime = Field(default_factory=utc_now)


class DecisionScope(DomainModel):
    repository_id: str
    path_globs: tuple[str, ...] = ()
    modules: tuple[str, ...] = ()
    symbols: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()


class DecisionRecord(DomainModel):
    id: str
    tenant_id: str
    repository_id: str
    version: int = Field(default=1, ge=1)
    title: str = Field(min_length=1, max_length=300)
    statement: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    status: DecisionStatus = DecisionStatus.CANDIDATE
    scope: DecisionScope
    evidence: tuple[EvidenceRef, ...] = Field(min_length=1)
    supersedes: tuple[str, ...] = ()
    superseded_by: str | None = None
    confidence: Confidence
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    approved_by: str | None = None
    approved_at: datetime | None = None
    review_note: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_lifecycle(self) -> DecisionRecord:
        if self.scope.repository_id != self.repository_id:
            raise ValueError("decision scope must belong to the same repository")
        if any(item.repository_id != self.repository_id for item in self.evidence):
            raise ValueError("decision evidence must belong to the same repository")
        if self.status is DecisionStatus.ACTIVE:
            if not self.approved_by or not self.approved_at:
                raise ValueError("active decisions require approver metadata")
            if self.valid_from is None:
                raise ValueError("active decisions require valid_from")
        if self.status is DecisionStatus.REJECTED and not self.review_note:
            raise ValueError("rejected decisions require a review note")
        if self.status is DecisionStatus.SUPERSEDED and not self.superseded_by:
            raise ValueError("superseded decisions require superseded_by")
        if self.valid_from and self.valid_to and self.valid_to <= self.valid_from:
            raise ValueError("valid_to must be later than valid_from")
        return self

    def is_effective_at(self, when: datetime) -> bool:
        if self.status is not DecisionStatus.ACTIVE:
            return False
        if self.valid_from and when < self.valid_from:
            return False
        return not self.valid_to or when < self.valid_to


class ChangedLine(DomainModel):
    path: str
    line: int = Field(ge=1)
    content: str


class ChangedFile(DomainModel):
    path: str
    added_lines: tuple[ChangedLine, ...] = ()
    deleted_line_count: int = Field(default=0, ge=0)


class ChangedCode(DomainModel):
    files: tuple[ChangedFile, ...]

    @property
    def affected_files(self) -> tuple[str, ...]:
        return tuple(item.path for item in self.files)

    @property
    def added_lines(self) -> tuple[ChangedLine, ...]:
        return tuple(line for item in self.files for line in item.added_lines)


class PullRequestContext(DomainModel):
    tenant_id: str
    repository_id: str
    pull_request_number: int = Field(ge=1)
    head_sha: str = Field(min_length=7)
    base_sha: str | None = None
    title: str = ""
    diff: str = Field(min_length=1)
    observed_at: datetime = Field(default_factory=utc_now)


class CodeLocation(DomainModel):
    path: str
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    side: str = Field(default="RIGHT", pattern=r"^(LEFT|RIGHT)$")

    @model_validator(mode="after")
    def validate_range(self) -> CodeLocation:
        if self.line_end < self.line_start:
            raise ValueError("line_end must be greater than or equal to line_start")
        return self


class ExtractedDecision(DomainModel):
    title: str
    statement: str
    rationale: str
    path_globs: tuple[str, ...] = ()
    modules: tuple[str, ...] = ()
    symbols: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    confidence: Confidence


class CandidateFinding(DomainModel):
    decision_id: str
    severity: Severity
    confidence: Confidence
    summary: str
    explanation: str
    affected_files: tuple[str, ...] = Field(min_length=1)
    code_locations: tuple[CodeLocation, ...] = Field(min_length=1)
    evidence_refs: tuple[str, ...] = Field(min_length=1)
    suggested_action: str


class ProviderUsage(DomainModel):
    provider: str
    model: str
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cost_microusd: int = Field(default=0, ge=0)
    cost_known: bool = True
    response_id: str | None = None


class DecisionExtractionResult(DomainModel):
    decisions: tuple[ExtractedDecision, ...]
    usage: ProviderUsage
    refusal: str | None = None


class ConflictAssessment(DomainModel):
    conclusion: AssessmentConclusion
    candidates: tuple[CandidateFinding, ...] = ()
    reason: str
    usage: ProviderUsage
    refusal: str | None = None

    @model_validator(mode="after")
    def validate_conclusion(self) -> ConflictAssessment:
        if self.conclusion is AssessmentConclusion.FINDING and not self.candidates:
            raise ValueError("finding conclusion requires at least one candidate")
        if self.conclusion is not AssessmentConclusion.FINDING and self.candidates:
            raise ValueError("only finding conclusions may include candidates")
        return self


class ReviewFinding(DomainModel):
    finding_id: str
    analysis_id: str
    decision_id: str
    decision_version: int = Field(ge=1)
    severity: Severity
    confidence: Confidence
    summary: str
    explanation: str
    affected_files: tuple[str, ...] = Field(min_length=1)
    code_locations: tuple[CodeLocation, ...] = Field(min_length=1)
    evidence_refs: tuple[EvidenceRef, ...] = Field(min_length=1)
    suggested_action: str
    analysis_version: str


class AnalysisBudget(DomainModel):
    max_state_transitions: int = Field(default=8, ge=1)
    max_model_calls: int = Field(default=2, ge=0)
    max_tool_calls: int = Field(default=12, ge=0)
    max_input_tokens: int = Field(default=30_000, ge=0)
    max_output_tokens: int = Field(default=4_000, ge=0)
    max_cost_microusd: int = Field(default=500_000, ge=0)
    timeout_seconds: float = Field(default=60.0, gt=0)


class BudgetUsage(DomainModel):
    state_transitions: int = Field(default=0, ge=0)
    model_calls: int = Field(default=0, ge=0)
    tool_calls: int = Field(default=0, ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cost_microusd: int = Field(default=0, ge=0)


class StateEvent(DomainModel):
    state: AnalysisState
    status: StateEventStatus
    reason: str
    elapsed_ms: float = Field(ge=0)
    input_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    output_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class AnalysisReport(DomainModel):
    analysis_id: str
    idempotency_key: str
    tenant_id: str
    repository_id: str
    pull_request_number: int
    head_sha: str
    analysis_version: str
    outcome: AnalysisOutcome
    findings: tuple[ReviewFinding, ...] = ()
    abstain_reason: str | None = None
    failure_reason: str | None = None
    events: tuple[StateEvent, ...]
    budget: AnalysisBudget
    usage: BudgetUsage
    started_at: datetime
    completed_at: datetime

    @model_validator(mode="after")
    def validate_outcome(self) -> AnalysisReport:
        if self.outcome is AnalysisOutcome.COMPLETED_WITH_FINDINGS and not self.findings:
            raise ValueError("completed_with_findings requires findings")
        if self.outcome is not AnalysisOutcome.COMPLETED_WITH_FINDINGS and self.findings:
            raise ValueError("only completed_with_findings may publish findings")
        if self.outcome is AnalysisOutcome.ABSTAINED and not self.abstain_reason:
            raise ValueError("abstained reports require an abstain reason")
        if (
            self.outcome
            in {
                AnalysisOutcome.FAILED,
                AnalysisOutcome.TIMED_OUT,
                AnalysisOutcome.BUDGET_EXHAUSTED,
            }
            and not self.failure_reason
        ):
            raise ValueError("failed reports require a failure reason")
        return self


JsonObject = dict[str, Any]
