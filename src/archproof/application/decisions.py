from __future__ import annotations

from datetime import UTC, datetime

from archproof.application.ports import DecisionRepository
from archproof.domain.errors import InvalidTransitionError
from archproof.domain.models import DecisionRecord, DecisionStatus


class DecisionCurationService:
    def __init__(self, repository: DecisionRepository) -> None:
        self._repository = repository

    def approve(
        self,
        decision: DecisionRecord,
        *,
        approved_by: str,
        at: datetime | None = None,
    ) -> DecisionRecord:
        if decision.status is not DecisionStatus.CANDIDATE:
            raise InvalidTransitionError("only candidate decisions can be approved")
        now = at or datetime.now(UTC)
        active = self._replace(
            decision,
            {
                "status": DecisionStatus.ACTIVE,
                "approved_by": approved_by,
                "approved_at": now,
                "valid_from": now,
                "updated_at": now,
                "version": decision.version + 1,
            },
        )
        self._repository.save(active)
        return active

    def reject(
        self,
        decision: DecisionRecord,
        *,
        reviewed_by: str,
        note: str,
        at: datetime | None = None,
    ) -> DecisionRecord:
        if decision.status is not DecisionStatus.CANDIDATE:
            raise InvalidTransitionError("only candidate decisions can be rejected")
        now = at or datetime.now(UTC)
        rejected = self._replace(
            decision,
            {
                "status": DecisionStatus.REJECTED,
                "review_note": f"{reviewed_by}: {note}",
                "updated_at": now,
                "version": decision.version + 1,
            },
        )
        self._repository.save(rejected)
        return rejected

    def deprecate(
        self,
        decision: DecisionRecord,
        *,
        reviewed_by: str,
        note: str,
        at: datetime | None = None,
    ) -> DecisionRecord:
        if decision.status is not DecisionStatus.ACTIVE:
            raise InvalidTransitionError("only active decisions can be deprecated")
        now = at or datetime.now(UTC)
        deprecated = self._replace(
            decision,
            {
                "status": DecisionStatus.DEPRECATED,
                "valid_to": now,
                "review_note": f"{reviewed_by}: {note}",
                "updated_at": now,
                "version": decision.version + 1,
            },
        )
        self._repository.save(deprecated)
        return deprecated

    def supersede(
        self,
        decision: DecisionRecord,
        *,
        successor_id: str,
        reviewed_by: str,
        at: datetime | None = None,
    ) -> DecisionRecord:
        if decision.status is not DecisionStatus.ACTIVE:
            raise InvalidTransitionError("only active decisions can be superseded")
        now = at or datetime.now(UTC)
        superseded = self._replace(
            decision,
            {
                "status": DecisionStatus.SUPERSEDED,
                "superseded_by": successor_id,
                "valid_to": now,
                "review_note": f"superseded by {successor_id}; reviewer={reviewed_by}",
                "updated_at": now,
                "version": decision.version + 1,
            },
        )
        self._repository.save(superseded)
        return superseded

    @staticmethod
    def _replace(decision: DecisionRecord, updates: dict[str, object]) -> DecisionRecord:
        values = decision.model_dump()
        values.update(updates)
        return DecisionRecord.model_validate(values)
