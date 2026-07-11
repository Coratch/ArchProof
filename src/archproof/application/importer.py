from __future__ import annotations

from collections import OrderedDict

from archproof.application.ports import DecisionRepository, ModelProvider, SourceRepository
from archproof.domain.ids import sha256_text, stable_id
from archproof.domain.models import (
    DecisionRecord,
    DecisionScope,
    DecisionStatus,
    EvidenceRef,
    SourceDocument,
    SourceSnapshot,
)


class DecisionImportService:
    def __init__(
        self,
        *,
        provider: ModelProvider,
        sources: SourceRepository,
        decisions: DecisionRepository,
    ) -> None:
        self._provider = provider
        self._sources = sources
        self._decisions = decisions

    def import_documents(
        self,
        documents: tuple[SourceDocument, ...],
    ) -> tuple[DecisionRecord, ...]:
        grouped: OrderedDict[str, DecisionRecord] = OrderedDict()
        for document in documents:
            snapshot = self._snapshot(document)
            self._sources.save(snapshot)
            extraction = self._provider.extract_decisions(snapshot)
            evidence = self._evidence(snapshot)
            for extracted in extraction.decisions:
                decision_id = stable_id(
                    "decision",
                    document.tenant_id,
                    document.repository_id,
                    extracted.statement.casefold().strip(),
                )
                candidate = DecisionRecord(
                    id=decision_id,
                    tenant_id=document.tenant_id,
                    repository_id=document.repository_id,
                    title=extracted.title,
                    statement=extracted.statement,
                    rationale=extracted.rationale,
                    status=DecisionStatus.CANDIDATE,
                    scope=DecisionScope(
                        repository_id=document.repository_id,
                        path_globs=extracted.path_globs,
                        modules=extracted.modules,
                        symbols=extracted.symbols,
                        keywords=extracted.keywords,
                    ),
                    evidence=(evidence,),
                    confidence=extracted.confidence,
                )
                existing = grouped.get(decision_id)
                if existing:
                    candidate = existing.model_copy(
                        update={
                            "evidence": (*existing.evidence, evidence),
                            "confidence": max(existing.confidence, extracted.confidence),
                        }
                    )
                grouped[decision_id] = candidate

        for decision in grouped.values():
            self._decisions.save(decision)
        return tuple(grouped.values())

    @staticmethod
    def _snapshot(document: SourceDocument) -> SourceSnapshot:
        content_hash = sha256_text(document.content)
        snapshot_id = stable_id(
            "snapshot",
            document.tenant_id,
            document.repository_id,
            document.source_type,
            document.source_id,
            document.version,
            content_hash,
        )
        return SourceSnapshot(
            snapshot_id=snapshot_id,
            tenant_id=document.tenant_id,
            repository_id=document.repository_id,
            source_type=document.source_type,
            source_id=document.source_id,
            version=document.version,
            url=document.url,
            locator=document.locator,
            content=document.content,
            content_hash=content_hash,
        )

    @staticmethod
    def _evidence(snapshot: SourceSnapshot) -> EvidenceRef:
        excerpt = snapshot.content.strip()[:4000]
        return EvidenceRef(
            evidence_id=stable_id("evidence", snapshot.snapshot_id, snapshot.locator),
            snapshot_id=snapshot.snapshot_id,
            source_type=snapshot.source_type,
            repository_id=snapshot.repository_id,
            source_id=snapshot.source_id,
            version=snapshot.version,
            url=snapshot.url,
            locator=snapshot.locator,
            excerpt=excerpt,
            content_hash=snapshot.content_hash,
            captured_at=snapshot.captured_at,
        )
