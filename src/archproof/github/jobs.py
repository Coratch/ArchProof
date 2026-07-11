from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from threading import RLock
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from archproof.domain.ids import stable_id
from archproof.github.events import PullRequestWebhook
from archproof.github.service import GitHubWebhookService


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class PullRequestJob(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    job_id: str
    delivery_id: str
    payload: PullRequestWebhook
    status: JobStatus
    attempts: int = Field(default=0, ge=0)
    available_at: datetime
    leased_until: datetime | None = None
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime


class PullRequestJobQueue(Protocol):
    def enqueue(self, delivery_id: str, payload: PullRequestWebhook) -> bool: ...

    def claim_next(self, *, lease_seconds: int = 120) -> PullRequestJob | None: ...

    def complete(self, job_id: str) -> None: ...

    def retry_or_fail(
        self,
        job_id: str,
        *,
        reason: str,
        max_attempts: int = 3,
    ) -> JobStatus: ...


class InMemoryPullRequestJobQueue:
    def __init__(self) -> None:
        self._jobs: dict[str, PullRequestJob] = {}
        self._delivery_ids: set[str] = set()
        self._lock = RLock()

    def enqueue(self, delivery_id: str, payload: PullRequestWebhook) -> bool:
        now = datetime.now(UTC)
        with self._lock:
            if delivery_id in self._delivery_ids:
                return False
            job = PullRequestJob(
                job_id=stable_id("job", delivery_id),
                delivery_id=delivery_id,
                payload=payload,
                status=JobStatus.QUEUED,
                available_at=now,
                created_at=now,
                updated_at=now,
            )
            self._jobs[job.job_id] = job
            self._delivery_ids.add(delivery_id)
            return True

    def claim_next(self, *, lease_seconds: int = 120) -> PullRequestJob | None:
        now = datetime.now(UTC)
        with self._lock:
            eligible = sorted(
                (
                    job
                    for job in self._jobs.values()
                    if (job.status is JobStatus.QUEUED and job.available_at <= now)
                    or (
                        job.status is JobStatus.RUNNING
                        and job.leased_until is not None
                        and job.leased_until <= now
                    )
                ),
                key=lambda job: (job.available_at, job.created_at, job.job_id),
            )
            if not eligible:
                return None
            job = eligible[0].model_copy(
                update={
                    "status": JobStatus.RUNNING,
                    "attempts": eligible[0].attempts + 1,
                    "leased_until": now + timedelta(seconds=lease_seconds),
                    "updated_at": now,
                }
            )
            self._jobs[job.job_id] = job
            return job

    def complete(self, job_id: str) -> None:
        self._update(
            job_id,
            status=JobStatus.COMPLETED,
            leased_until=None,
            last_error=None,
        )

    def retry_or_fail(
        self,
        job_id: str,
        *,
        reason: str,
        max_attempts: int = 3,
    ) -> JobStatus:
        with self._lock:
            job = self._jobs[job_id]
            status = JobStatus.FAILED if job.attempts >= max_attempts else JobStatus.QUEUED
            delay = min(60, 2 ** max(job.attempts - 1, 0))
            self._update(
                job_id,
                status=status,
                leased_until=None,
                available_at=datetime.now(UTC) + timedelta(seconds=delay),
                last_error=reason[:500],
            )
            return status

    def get(self, job_id: str) -> PullRequestJob | None:
        with self._lock:
            return self._jobs.get(job_id)

    def _update(self, job_id: str, **updates: object) -> None:
        with self._lock:
            updates["updated_at"] = datetime.now(UTC)
            self._jobs[job_id] = self._jobs[job_id].model_copy(update=updates)


class GitHubWebhookDispatcher:
    SUPPORTED_ACTIONS = GitHubWebhookService.SUPPORTED_ACTIONS

    def __init__(self, queue: PullRequestJobQueue) -> None:
        self._queue = queue

    def handle_pull_request(
        self,
        *,
        delivery_id: str,
        payload: PullRequestWebhook,
    ) -> dict[str, str | int]:
        if payload.action not in self.SUPPORTED_ACTIONS:
            return {"status": "ignored", "delivery_id": delivery_id}
        if payload.pull_request.draft:
            return {"status": "ignored_draft", "delivery_id": delivery_id}
        queued = self._queue.enqueue(delivery_id, payload)
        return {
            "status": "queued" if queued else "duplicate",
            "delivery_id": delivery_id,
        }


class GitHubJobWorker:
    def __init__(
        self,
        *,
        queue: PullRequestJobQueue,
        processor: GitHubWebhookService,
        max_attempts: int = 3,
    ) -> None:
        self._queue = queue
        self._processor = processor
        self._max_attempts = max_attempts

    def run_once(self) -> bool:
        job = self._queue.claim_next()
        if job is None:
            return False
        try:
            self._processor.handle_pull_request(
                delivery_id=job.delivery_id,
                payload=job.payload,
            )
        except Exception as exc:
            self._queue.retry_or_fail(
                job.job_id,
                reason=type(exc).__name__,
                max_attempts=self._max_attempts,
            )
            return True
        self._queue.complete(job.job_id)
        return True
