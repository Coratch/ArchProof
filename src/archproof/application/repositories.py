from __future__ import annotations

from threading import RLock

from archproof.domain.models import AnalysisReport, DecisionRecord, SourceSnapshot


class InMemorySourceRepository:
    def __init__(self) -> None:
        self._items: dict[tuple[str, str], SourceSnapshot] = {}
        self._lock = RLock()

    def save(self, snapshot: SourceSnapshot) -> None:
        with self._lock:
            self._items[(snapshot.tenant_id, snapshot.snapshot_id)] = snapshot

    def get(self, tenant_id: str, snapshot_id: str) -> SourceSnapshot | None:
        with self._lock:
            return self._items.get((tenant_id, snapshot_id))


class InMemoryDecisionRepository:
    def __init__(self) -> None:
        self._items: dict[tuple[str, str, str], DecisionRecord] = {}
        self._lock = RLock()

    def save(self, decision: DecisionRecord) -> None:
        key = (decision.tenant_id, decision.repository_id, decision.id)
        with self._lock:
            existing = self._items.get(key)
            if existing and existing.version > decision.version:
                raise ValueError("cannot overwrite a newer decision version")
            self._items[key] = decision

    def get(self, tenant_id: str, repository_id: str, decision_id: str) -> DecisionRecord | None:
        with self._lock:
            return self._items.get((tenant_id, repository_id, decision_id))

    def list_for_repository(
        self,
        tenant_id: str,
        repository_id: str,
    ) -> tuple[DecisionRecord, ...]:
        with self._lock:
            return tuple(
                item
                for (item_tenant, item_repository, _), item in self._items.items()
                if item_tenant == tenant_id and item_repository == repository_id
            )


class InMemoryAnalysisRepository:
    def __init__(self) -> None:
        self._items: dict[str, AnalysisReport] = {}
        self._lock = RLock()

    def get_by_idempotency_key(self, idempotency_key: str) -> AnalysisReport | None:
        with self._lock:
            return self._items.get(idempotency_key)

    def save(self, report: AnalysisReport) -> None:
        with self._lock:
            existing = self._items.get(report.idempotency_key)
            if existing and existing != report:
                raise ValueError("idempotency key already has a different authoritative report")
            self._items[report.idempotency_key] = report
