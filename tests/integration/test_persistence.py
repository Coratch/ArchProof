from __future__ import annotations

from datetime import UTC, datetime, timedelta

from alembic.config import Config

from alembic import command
from archproof.application.diff import changed_paths
from archproof.demo import OBSERVED_AT, REPOSITORY_ID, TENANT_ID
from archproof.domain.models import PullRequestContext
from archproof.persistence.database import create_database_engine, create_session_factory
from archproof.persistence.models import Base
from archproof.persistence.repositories import (
    DataLifecycleService,
    SqlAlchemyAnalysisRepository,
    SqlAlchemyCheckRunStore,
    SqlAlchemyDecisionRepository,
    SqlAlchemyDeliveryStore,
    SqlAlchemyPullRequestJobQueue,
    SqlAlchemySourceRepository,
)
from archproof.persistence.retrieval import SqlAlchemyHybridDecisionRetriever


def _sessions(tmp_path):
    engine = create_database_engine(f"sqlite+pysqlite:///{tmp_path / 'archproof.db'}")
    Base.metadata.create_all(engine)
    return create_session_factory(engine)


def test_tenant_scoped_repositories_and_hybrid_retrieval(
    tmp_path,
    demo_runtime,
    project_root,
) -> None:
    sessions = _sessions(tmp_path)
    sources = SqlAlchemySourceRepository(sessions)
    decisions = SqlAlchemyDecisionRepository(sessions)
    active = demo_runtime.decisions.list_for_repository(TENANT_ID, REPOSITORY_ID)[0]
    for evidence in active.evidence:
        snapshot = demo_runtime.sources.get(TENANT_ID, evidence.snapshot_id)
        assert snapshot is not None
        sources.save(snapshot)
    decisions.save(active)

    assert decisions.get(TENANT_ID, REPOSITORY_ID, active.id) == active
    assert decisions.get("other-tenant", REPOSITORY_ID, active.id) is None
    assert sources.get("other-tenant", active.evidence[0].snapshot_id) is None
    assert decisions.list_for_repository("other-tenant", REPOSITORY_ID) == ()

    diff = (project_root / "examples/demo/diffs/violation.diff").read_text()
    context = PullRequestContext(
        tenant_id=TENANT_ID,
        repository_id=REPOSITORY_ID,
        pull_request_number=77,
        head_sha="7" * 40,
        diff=diff,
        observed_at=OBSERVED_AT,
    )
    retrieved = SqlAlchemyHybridDecisionRetriever(sessions).retrieve(
        context,
        changed_paths(diff),
        diff,
    )
    assert retrieved == (active,)

    isolated_context = context.model_copy(update={"tenant_id": "other-tenant"})
    assert (
        SqlAlchemyHybridDecisionRetriever(sessions).retrieve(
            isolated_context,
            changed_paths(diff),
            diff,
        )
        == ()
    )


def test_analysis_delivery_check_and_data_lifecycle(
    tmp_path,
    demo_runtime,
    project_root,
) -> None:
    sessions = _sessions(tmp_path)
    reports = SqlAlchemyAnalysisRepository(sessions)
    report = demo_runtime.review_diff(
        project_root / "examples/demo/diffs/violation.diff",
        pull_request_number=88,
        head_sha="8" * 40,
    )
    reports.save(report)
    reports.save(report)
    assert reports.get_by_idempotency_key(report.idempotency_key) == report

    deliveries = SqlAlchemyDeliveryStore(sessions)
    assert deliveries.begin("delivery-1")
    assert not deliveries.begin("delivery-1")
    deliveries.fail("delivery-1")
    assert deliveries.begin("delivery-1")
    deliveries.complete("delivery-1")
    assert not deliveries.begin("delivery-1")

    checks = SqlAlchemyCheckRunStore(sessions)
    checks.save(report.analysis_id, 1234)
    checks.save(report.analysis_id, 1234)
    assert checks.get(report.analysis_id) == 1234

    removed = DataLifecycleService(sessions).purge_analyses_before(
        TENANT_ID,
        datetime.now(UTC) + timedelta(days=1),
    )
    assert removed == 1
    assert reports.get_by_idempotency_key(report.idempotency_key) is None
    assert checks.get(report.analysis_id) is None


def test_repository_deletion_is_tenant_and_repository_scoped(
    tmp_path,
    demo_runtime,
) -> None:
    sessions = _sessions(tmp_path)
    decisions = SqlAlchemyDecisionRepository(sessions)
    active = demo_runtime.decisions.list_for_repository(TENANT_ID, REPOSITORY_ID)[0]
    decisions.save(active)
    other = active.model_copy(update={"tenant_id": "other-tenant"})
    decisions.save(other)

    counts = DataLifecycleService(sessions).delete_repository(TENANT_ID, REPOSITORY_ID)

    assert counts["decision_records"] == 1
    assert decisions.get(TENANT_ID, REPOSITORY_ID, active.id) is None
    assert decisions.get("other-tenant", REPOSITORY_ID, active.id) is not None


def test_alembic_upgrade_and_downgrade_on_sqlite(
    tmp_path,
    project_root,
    monkeypatch,
) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'migration.db'}"
    monkeypatch.setenv("ARCHPROOF_DATABASE_URL", database_url)
    config = Config(str(project_root / "alembic.ini"))
    config.set_main_option("script_location", str(project_root / "alembic"))

    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")


def test_persistent_job_queue_claims_and_completes_once(tmp_path) -> None:
    from archproof.github.events import PullRequestWebhook
    from archproof.github.jobs import JobStatus

    sessions = _sessions(tmp_path)
    queue = SqlAlchemyPullRequestJobQueue(sessions)
    payload = PullRequestWebhook.model_validate(
        {
            "action": "opened",
            "number": 42,
            "repository": {"id": 99, "full_name": "acme/payments-demo"},
            "installation": {"id": 123},
            "pull_request": {"number": 42, "head": {"sha": "a" * 40}},
        }
    )

    assert queue.enqueue("delivery-job", payload)
    assert not queue.enqueue("delivery-job", payload)
    claimed = queue.claim_next()
    assert claimed is not None
    assert claimed.status is JobStatus.RUNNING
    assert claimed.attempts == 1
    queue.complete(claimed.job_id)
    assert queue.get(claimed.job_id).status is JobStatus.COMPLETED
    assert queue.claim_next() is None
