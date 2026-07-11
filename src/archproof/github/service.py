from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol

from archproof.application.orchestrator import PullRequestReviewOrchestrator
from archproof.application.renderers import render_markdown
from archproof.domain.models import PullRequestContext
from archproof.github.auth import GitHubAppAuth
from archproof.github.client import GitHubClient
from archproof.github.deliveries import InMemoryCheckRunStore, InMemoryDeliveryStore
from archproof.github.events import PullRequestWebhook


class DeliveryStore(Protocol):
    def begin(self, delivery_id: str) -> bool: ...

    def complete(self, delivery_id: str) -> None: ...

    def fail(self, delivery_id: str) -> None: ...


class CheckRunStore(Protocol):
    def get(self, analysis_id: str) -> int | None: ...

    def save(self, analysis_id: str, check_run_id: int) -> None: ...


class GitHubWebhookService:
    SUPPORTED_ACTIONS = frozenset({"opened", "reopened", "synchronize", "ready_for_review"})

    def __init__(
        self,
        *,
        auth: GitHubAppAuth,
        github: GitHubClient,
        orchestrator: PullRequestReviewOrchestrator,
        deliveries: DeliveryStore | None = None,
        check_runs: CheckRunStore | None = None,
    ) -> None:
        self._auth = auth
        self._github = github
        self._orchestrator = orchestrator
        self._deliveries = deliveries or InMemoryDeliveryStore()
        self._check_runs = check_runs or InMemoryCheckRunStore()

    def handle_pull_request(
        self,
        *,
        delivery_id: str,
        payload: PullRequestWebhook,
    ) -> dict[str, str | int]:
        if not self._deliveries.begin(delivery_id):
            return {"status": "duplicate", "delivery_id": delivery_id}
        try:
            if payload.action not in self.SUPPORTED_ACTIONS:
                self._deliveries.complete(delivery_id)
                return {"status": "ignored", "delivery_id": delivery_id}
            if payload.pull_request.draft:
                self._deliveries.complete(delivery_id)
                return {"status": "ignored_draft", "delivery_id": delivery_id}

            token = self._auth.installation_token(
                payload.installation.id,
                repository_id=payload.repository.id,
            )
            diff = self._github.get_pull_request_diff(
                repository=payload.repository.full_name,
                pull_request_number=payload.number,
                token=token,
            )
            report = self._orchestrator.review(
                PullRequestContext(
                    tenant_id=f"github-installation:{payload.installation.id}",
                    repository_id=payload.repository.full_name,
                    pull_request_number=payload.number,
                    head_sha=payload.pull_request.head.sha,
                    title=payload.pull_request.title,
                    diff=diff,
                    observed_at=datetime.now(UTC),
                )
            )
            existing_check_id = self._check_runs.get(report.analysis_id)
            if existing_check_id is None:
                check = self._github.create_check_run(
                    repository=payload.repository.full_name,
                    head_sha=payload.pull_request.head.sha,
                    report=report,
                    markdown=render_markdown(report),
                    token=token,
                )
                check_id = int(check["id"])
                self._check_runs.save(report.analysis_id, check_id)
            else:
                check_id = existing_check_id
            self._deliveries.complete(delivery_id)
            return {
                "status": "completed",
                "delivery_id": delivery_id,
                "analysis_id": report.analysis_id,
                "check_run_id": check_id,
            }
        except Exception:
            self._deliveries.fail(delivery_id)
            raise
