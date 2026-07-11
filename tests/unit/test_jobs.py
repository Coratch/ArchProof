from __future__ import annotations

from archproof.domain.ids import stable_id
from archproof.github.events import PullRequestWebhook
from archproof.github.jobs import (
    GitHubJobWorker,
    GitHubWebhookDispatcher,
    InMemoryPullRequestJobQueue,
    JobStatus,
)


def _payload(*, action: str = "opened", draft: bool = False) -> PullRequestWebhook:
    return PullRequestWebhook.model_validate(
        {
            "action": action,
            "number": 42,
            "repository": {"id": 99, "full_name": "acme/payments-demo"},
            "installation": {"id": 123},
            "pull_request": {
                "number": 42,
                "draft": draft,
                "head": {"sha": "a" * 40},
            },
        }
    )


def test_dispatcher_persists_one_job_per_delivery() -> None:
    queue = InMemoryPullRequestJobQueue()
    dispatcher = GitHubWebhookDispatcher(queue)

    assert (
        dispatcher.handle_pull_request(
            delivery_id="delivery-1",
            payload=_payload(),
        )["status"]
        == "queued"
    )
    assert (
        dispatcher.handle_pull_request(
            delivery_id="delivery-1",
            payload=_payload(),
        )["status"]
        == "duplicate"
    )
    assert (
        dispatcher.handle_pull_request(
            delivery_id="delivery-2",
            payload=_payload(draft=True),
        )["status"]
        == "ignored_draft"
    )
    assert (
        dispatcher.handle_pull_request(
            delivery_id="delivery-3",
            payload=_payload(action="closed"),
        )["status"]
        == "ignored"
    )


def test_worker_completes_claimed_job() -> None:
    queue = InMemoryPullRequestJobQueue()
    queue.enqueue("delivery-1", _payload())

    class Processor:
        calls = 0

        def handle_pull_request(self, *, delivery_id, payload):
            self.calls += 1
            return {"status": "completed"}

    processor = Processor()
    worker = GitHubJobWorker(queue=queue, processor=processor)

    assert worker.run_once()
    assert processor.calls == 1
    assert not worker.run_once()
    job = queue.get(stable_id("job", "delivery-1"))
    assert job is not None
    assert job.status is JobStatus.COMPLETED


def test_worker_sanitizes_failure_and_respects_attempt_limit() -> None:
    queue = InMemoryPullRequestJobQueue()
    queue.enqueue("delivery-fail", _payload())

    class FailingProcessor:
        def handle_pull_request(self, *, delivery_id, payload):
            raise RuntimeError("private repository detail")

    worker = GitHubJobWorker(
        queue=queue,
        processor=FailingProcessor(),
        max_attempts=1,
    )
    assert worker.run_once()
    job = queue.get(stable_id("job", "delivery-fail"))
    assert job is not None
    assert job.status is JobStatus.FAILED
    assert job.last_error == "RuntimeError"
    assert "private repository detail" not in (job.last_error or "")
