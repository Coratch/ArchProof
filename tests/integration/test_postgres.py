from __future__ import annotations

import os
from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import text

from alembic import command
from archproof.application.diff import changed_paths
from archproof.demo import OBSERVED_AT, REPOSITORY_ID, TENANT_ID
from archproof.domain.models import PullRequestContext
from archproof.persistence.database import create_database_engine, create_session_factory
from archproof.persistence.repositories import (
    DataLifecycleService,
    SqlAlchemyDecisionRepository,
)
from archproof.persistence.retrieval import SqlAlchemyHybridDecisionRetriever


class FixedEmbeddingProvider:
    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        return tuple(tuple([0.01] * 1024) for _ in texts)


@pytest.mark.postgres
def test_postgres_fts_vector_path_and_tenant_filters(
    project_root,
    demo_runtime,
    monkeypatch,
) -> None:
    database_url = os.getenv("ARCHPROOF_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("ARCHPROOF_TEST_DATABASE_URL is not configured")
    monkeypatch.setenv("ARCHPROOF_DATABASE_URL", database_url)
    config = Config(str(project_root / "alembic.ini"))
    config.set_main_option("script_location", str(project_root / "alembic"))
    command.upgrade(config, "head")

    engine = create_database_engine(database_url)
    sessions = create_session_factory(engine)
    tenant_id = f"{TENANT_ID}-{uuid4().hex}"
    active = demo_runtime.decisions.list_for_repository(TENANT_ID, REPOSITORY_ID)[0]
    active = active.model_copy(update={"tenant_id": tenant_id})
    embeddings = FixedEmbeddingProvider()
    repository = SqlAlchemyDecisionRepository(sessions, embeddings=embeddings)
    repository.save(active)

    diff = (project_root / "examples/demo/diffs/violation.diff").read_text()
    context = PullRequestContext(
        tenant_id=tenant_id,
        repository_id=REPOSITORY_ID,
        pull_request_number=901,
        head_sha="9" * 40,
        diff=diff,
        observed_at=OBSERVED_AT,
    )
    retriever = SqlAlchemyHybridDecisionRetriever(sessions, embeddings=embeddings)
    assert retriever.retrieve(context, changed_paths(diff), diff) == (active,)
    assert (
        retriever.retrieve(
            context.model_copy(update={"tenant_id": "wrong-tenant"}),
            changed_paths(diff),
            diff,
        )
        == ()
    )

    with engine.connect() as connection:
        indexes = set(
            connection.scalars(
                text("SELECT indexname FROM pg_indexes WHERE tablename = 'decision_records'")
            )
        )
    assert "ix_decision_search_fts" in indexes
    assert "ix_decision_embedding_hnsw" in indexes

    DataLifecycleService(sessions).delete_repository(tenant_id, REPOSITORY_ID)
