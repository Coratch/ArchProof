from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from archproof.application.ports import EmbeddingProvider
from archproof.domain.ids import stable_id
from archproof.domain.models import AnalysisReport, DecisionRecord, SourceSnapshot
from archproof.github.deliveries import DeliveryStatus
from archproof.github.events import PullRequestWebhook
from archproof.github.jobs import JobStatus, PullRequestJob
from archproof.persistence.models import (
    AnalysisJobRow,
    AnalysisRunRow,
    DecisionRecordRow,
    GitHubCheckRunRow,
    SourceSnapshotRow,
    WebhookDeliveryRow,
)


def _decision_search_text(decision: DecisionRecord) -> str:
    return " ".join(
        (
            decision.title,
            decision.statement,
            decision.rationale,
            *decision.scope.keywords,
            *decision.scope.modules,
            *decision.scope.symbols,
        )
    )


def _rowcount(result: object) -> int:
    return int(getattr(result, "rowcount", 0) or 0)


class SqlAlchemySourceRepository:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def save(self, snapshot: SourceSnapshot) -> None:
        with self._sessions.begin() as session:
            row = SourceSnapshotRow(
                tenant_id=snapshot.tenant_id,
                snapshot_id=snapshot.snapshot_id,
                repository_id=snapshot.repository_id,
                source_type=snapshot.source_type.value,
                source_id=snapshot.source_id,
                source_version=snapshot.version,
                content_hash=snapshot.content_hash,
                captured_at=snapshot.captured_at,
                payload=snapshot.model_dump(mode="json"),
            )
            session.merge(row)

    def get(self, tenant_id: str, snapshot_id: str) -> SourceSnapshot | None:
        with self._sessions() as session:
            row = session.get(SourceSnapshotRow, (tenant_id, snapshot_id))
            return SourceSnapshot.model_validate(row.payload) if row else None


class SqlAlchemyDecisionRepository:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        *,
        embeddings: EmbeddingProvider | None = None,
    ) -> None:
        self._sessions = sessions
        self._embeddings = embeddings

    def save(self, decision: DecisionRecord) -> None:
        search_text = _decision_search_text(decision)
        embedding: list[float] | None = None
        if self._embeddings is not None:
            embedded = self._embeddings.embed((search_text,))
            embedding = list(embedded[0])
        with self._sessions.begin() as session:
            key = (decision.tenant_id, decision.repository_id, decision.id)
            existing = session.get(DecisionRecordRow, key)
            if existing and existing.version > decision.version:
                raise ValueError("cannot overwrite a newer decision version")
            row = DecisionRecordRow(
                tenant_id=decision.tenant_id,
                repository_id=decision.repository_id,
                decision_id=decision.id,
                version=decision.version,
                status=decision.status.value,
                valid_from=decision.valid_from,
                valid_to=decision.valid_to,
                search_text=search_text,
                path_globs=list(decision.scope.path_globs),
                embedding=embedding
                if embedding is not None
                else (existing.embedding if existing else None),
                updated_at=decision.updated_at,
                payload=decision.model_dump(mode="json"),
            )
            session.merge(row)

    def get(
        self,
        tenant_id: str,
        repository_id: str,
        decision_id: str,
    ) -> DecisionRecord | None:
        with self._sessions() as session:
            row = session.get(DecisionRecordRow, (tenant_id, repository_id, decision_id))
            return DecisionRecord.model_validate(row.payload) if row else None

    def list_for_repository(
        self,
        tenant_id: str,
        repository_id: str,
    ) -> tuple[DecisionRecord, ...]:
        with self._sessions() as session:
            rows = session.scalars(
                select(DecisionRecordRow).where(
                    DecisionRecordRow.tenant_id == tenant_id,
                    DecisionRecordRow.repository_id == repository_id,
                )
            ).all()
            return tuple(DecisionRecord.model_validate(row.payload) for row in rows)


class SqlAlchemyAnalysisRepository:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def get_by_idempotency_key(self, idempotency_key: str) -> AnalysisReport | None:
        with self._sessions() as session:
            row = session.get(AnalysisRunRow, idempotency_key)
            return AnalysisReport.model_validate(row.payload) if row else None

    def save(self, report: AnalysisReport) -> None:
        with self._sessions.begin() as session:
            existing = session.get(AnalysisRunRow, report.idempotency_key)
            payload = report.model_dump(mode="json")
            if existing:
                current = AnalysisReport.model_validate(existing.payload)
                if current != report:
                    raise ValueError("idempotency key already has a different authoritative report")
                return
            session.add(
                AnalysisRunRow(
                    idempotency_key=report.idempotency_key,
                    analysis_id=report.analysis_id,
                    tenant_id=report.tenant_id,
                    repository_id=report.repository_id,
                    pull_request_number=report.pull_request_number,
                    head_sha=report.head_sha,
                    outcome=report.outcome.value,
                    completed_at=report.completed_at,
                    payload=payload,
                )
            )


class SqlAlchemyDeliveryStore:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def begin(self, delivery_id: str) -> bool:
        now = datetime.now(UTC)
        try:
            with self._sessions.begin() as session:
                row = session.get(WebhookDeliveryRow, delivery_id)
                if row is None:
                    session.add(
                        WebhookDeliveryRow(
                            delivery_id=delivery_id,
                            status=DeliveryStatus.PROCESSING.value,
                            updated_at=now,
                        )
                    )
                    return True
                if row.status in {
                    DeliveryStatus.PROCESSING.value,
                    DeliveryStatus.COMPLETED.value,
                }:
                    return False
                row.status = DeliveryStatus.PROCESSING.value
                row.updated_at = now
                return True
        except IntegrityError:
            return False

    def complete(self, delivery_id: str) -> None:
        self._set_status(delivery_id, DeliveryStatus.COMPLETED)

    def fail(self, delivery_id: str) -> None:
        self._set_status(delivery_id, DeliveryStatus.FAILED)

    def _set_status(self, delivery_id: str, status: DeliveryStatus) -> None:
        with self._sessions.begin() as session:
            row = session.get(WebhookDeliveryRow, delivery_id)
            if row is None:
                raise ValueError("webhook delivery was not started")
            row.status = status.value
            row.updated_at = datetime.now(UTC)


class SqlAlchemyCheckRunStore:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def get(self, analysis_id: str) -> int | None:
        with self._sessions() as session:
            row = session.get(GitHubCheckRunRow, analysis_id)
            return row.check_run_id if row else None

    def save(self, analysis_id: str, check_run_id: int) -> None:
        with self._sessions.begin() as session:
            existing = session.get(GitHubCheckRunRow, analysis_id)
            if existing:
                if existing.check_run_id != check_run_id:
                    raise ValueError("analysis already maps to another check run")
                return
            session.add(
                GitHubCheckRunRow(
                    analysis_id=analysis_id,
                    check_run_id=check_run_id,
                    created_at=datetime.now(UTC),
                )
            )


class SqlAlchemyPullRequestJobQueue:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def enqueue(self, delivery_id: str, payload: PullRequestWebhook) -> bool:
        now = datetime.now(UTC)
        row = AnalysisJobRow(
            job_id=stable_id("job", delivery_id),
            delivery_id=delivery_id,
            tenant_id=f"github-installation:{payload.installation.id}",
            repository_id=payload.repository.full_name,
            status=JobStatus.QUEUED.value,
            attempts=0,
            available_at=now,
            created_at=now,
            updated_at=now,
            payload=payload.model_dump(mode="json"),
        )
        try:
            with self._sessions.begin() as session:
                session.add(row)
            return True
        except IntegrityError:
            return False

    def claim_next(self, *, lease_seconds: int = 120) -> PullRequestJob | None:
        now = datetime.now(UTC)
        with self._sessions.begin() as session:
            statement = (
                select(AnalysisJobRow)
                .where(
                    or_(
                        (
                            (AnalysisJobRow.status == JobStatus.QUEUED.value)
                            & (AnalysisJobRow.available_at <= now)
                        ),
                        (
                            (AnalysisJobRow.status == JobStatus.RUNNING.value)
                            & (AnalysisJobRow.leased_until.is_not(None))
                            & (AnalysisJobRow.leased_until <= now)
                        ),
                    )
                )
                .order_by(
                    AnalysisJobRow.available_at,
                    AnalysisJobRow.created_at,
                    AnalysisJobRow.job_id,
                )
                .limit(1)
            )
            if session.get_bind().dialect.name == "postgresql":
                statement = statement.with_for_update(skip_locked=True)
            row = session.scalar(statement)
            if row is None:
                return None
            row.status = JobStatus.RUNNING.value
            row.attempts += 1
            row.leased_until = now + timedelta(seconds=lease_seconds)
            row.updated_at = now
            session.flush()
            return self._to_job(row)

    def complete(self, job_id: str) -> None:
        with self._sessions.begin() as session:
            row = self._required(session, job_id)
            row.status = JobStatus.COMPLETED.value
            row.leased_until = None
            row.last_error = None
            row.updated_at = datetime.now(UTC)

    def retry_or_fail(
        self,
        job_id: str,
        *,
        reason: str,
        max_attempts: int = 3,
    ) -> JobStatus:
        now = datetime.now(UTC)
        with self._sessions.begin() as session:
            row = self._required(session, job_id)
            status = JobStatus.FAILED if row.attempts >= max_attempts else JobStatus.QUEUED
            row.status = status.value
            row.leased_until = None
            row.available_at = now + timedelta(seconds=min(60, 2 ** max(row.attempts - 1, 0)))
            row.last_error = reason[:500]
            row.updated_at = now
            return status

    def get(self, job_id: str) -> PullRequestJob | None:
        with self._sessions() as session:
            row = session.get(AnalysisJobRow, job_id)
            return self._to_job(row) if row else None

    @staticmethod
    def _required(session: Session, job_id: str) -> AnalysisJobRow:
        row = session.get(AnalysisJobRow, job_id)
        if row is None:
            raise ValueError("analysis job does not exist")
        return row

    @staticmethod
    def _to_job(row: AnalysisJobRow) -> PullRequestJob:
        return PullRequestJob(
            job_id=row.job_id,
            delivery_id=row.delivery_id,
            payload=PullRequestWebhook.model_validate(row.payload),
            status=JobStatus(row.status),
            attempts=row.attempts,
            available_at=row.available_at,
            leased_until=row.leased_until,
            last_error=row.last_error,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )


class DataLifecycleService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def delete_repository(self, tenant_id: str, repository_id: str) -> dict[str, int]:
        counts: dict[str, int] = {}
        with self._sessions.begin() as session:
            analyses = session.scalars(
                select(AnalysisRunRow.analysis_id).where(
                    AnalysisRunRow.tenant_id == tenant_id,
                    AnalysisRunRow.repository_id == repository_id,
                )
            ).all()
            if analyses:
                result = session.execute(
                    delete(GitHubCheckRunRow).where(GitHubCheckRunRow.analysis_id.in_(analyses))
                )
                counts["github_check_runs"] = _rowcount(result)
            for name, model in (
                ("analysis_jobs", AnalysisJobRow),
                ("analysis_runs", AnalysisRunRow),
                ("decision_records", DecisionRecordRow),
                ("source_snapshots", SourceSnapshotRow),
            ):
                result = session.execute(
                    delete(model).where(
                        model.tenant_id == tenant_id,
                        model.repository_id == repository_id,
                    )
                )
                counts[name] = _rowcount(result)
        return counts

    def purge_analyses_before(self, tenant_id: str, cutoff: datetime) -> int:
        with self._sessions.begin() as session:
            analysis_ids = session.scalars(
                select(AnalysisRunRow.analysis_id).where(
                    AnalysisRunRow.tenant_id == tenant_id,
                    AnalysisRunRow.completed_at < cutoff,
                )
            ).all()
            if analysis_ids:
                session.execute(
                    delete(GitHubCheckRunRow).where(GitHubCheckRunRow.analysis_id.in_(analysis_ids))
                )
            result = session.execute(
                delete(AnalysisRunRow).where(
                    AnalysisRunRow.tenant_id == tenant_id,
                    AnalysisRunRow.completed_at < cutoff,
                )
            )
            return _rowcount(result)
