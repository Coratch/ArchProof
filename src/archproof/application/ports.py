from __future__ import annotations

from typing import Protocol

from archproof.domain.models import (
    AnalysisReport,
    ChangedCode,
    ConflictAssessment,
    DecisionExtractionResult,
    DecisionRecord,
    PullRequestContext,
    SourceSnapshot,
    StateEvent,
)


class ModelProvider(Protocol):
    @property
    def name(self) -> str: ...

    def extract_decisions(self, snapshot: SourceSnapshot) -> DecisionExtractionResult: ...

    def assess_conflicts(
        self,
        context: PullRequestContext,
        changed_code: ChangedCode,
        decisions: tuple[DecisionRecord, ...],
    ) -> ConflictAssessment: ...


class EmbeddingProvider(Protocol):
    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]: ...


class SourceRepository(Protocol):
    def save(self, snapshot: SourceSnapshot) -> None: ...

    def get(self, tenant_id: str, snapshot_id: str) -> SourceSnapshot | None: ...


class DecisionRepository(Protocol):
    def save(self, decision: DecisionRecord) -> None: ...

    def get(
        self, tenant_id: str, repository_id: str, decision_id: str
    ) -> DecisionRecord | None: ...

    def list_for_repository(
        self,
        tenant_id: str,
        repository_id: str,
    ) -> tuple[DecisionRecord, ...]: ...


class DecisionRetriever(Protocol):
    def retrieve(
        self,
        context: PullRequestContext,
        changed_paths: tuple[str, ...],
        query_text: str,
        *,
        limit: int = 10,
    ) -> tuple[DecisionRecord, ...]: ...


class AnalysisRepository(Protocol):
    def get_by_idempotency_key(self, idempotency_key: str) -> AnalysisReport | None: ...

    def save(self, report: AnalysisReport) -> None: ...


class TraceSink(Protocol):
    def record_state(self, event: StateEvent) -> None: ...

    def record_report(self, report: AnalysisReport) -> None: ...
