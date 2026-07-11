"""Initial tenant-scoped ArchProof schema.

Revision ID: 0001
Revises:
Create Date: 2026-07-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    if is_postgres:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "source_snapshots",
        sa.Column("tenant_id", sa.String(length=200), nullable=False),
        sa.Column("snapshot_id", sa.String(length=80), nullable=False),
        sa.Column("repository_id", sa.String(length=300), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("source_id", sa.String(length=500), nullable=False),
        sa.Column("source_version", sa.String(length=200), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "snapshot_id"),
        sa.UniqueConstraint(
            "tenant_id",
            "repository_id",
            "source_type",
            "source_id",
            "source_version",
            name="uq_source_version_per_tenant_repo",
        ),
    )
    op.create_index(
        "ix_source_snapshots_repository_id",
        "source_snapshots",
        ["repository_id"],
    )

    op.create_table(
        "decision_records",
        sa.Column("tenant_id", sa.String(length=200), nullable=False),
        sa.Column("repository_id", sa.String(length=300), nullable=False),
        sa.Column("decision_id", sa.String(length=80), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column("path_globs", sa.JSON(), nullable=False),
        sa.Column("embedding", Vector(1024), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "repository_id", "decision_id"),
    )
    op.create_index(
        "ix_decision_tenant_repo_status",
        "decision_records",
        ["tenant_id", "repository_id", "status"],
    )
    op.create_index("ix_decision_records_status", "decision_records", ["status"])
    if is_postgres:
        op.execute(
            "CREATE INDEX ix_decision_search_fts ON decision_records "
            "USING gin (to_tsvector('simple', search_text))"
        )
        op.execute(
            "CREATE INDEX ix_decision_embedding_hnsw ON decision_records "
            "USING hnsw (embedding vector_cosine_ops)"
        )

    op.create_table(
        "analysis_runs",
        sa.Column("idempotency_key", sa.String(length=80), nullable=False),
        sa.Column("analysis_id", sa.String(length=80), nullable=False),
        sa.Column("tenant_id", sa.String(length=200), nullable=False),
        sa.Column("repository_id", sa.String(length=300), nullable=False),
        sa.Column("pull_request_number", sa.Integer(), nullable=False),
        sa.Column("head_sha", sa.String(length=100), nullable=False),
        sa.Column("outcome", sa.String(length=50), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("idempotency_key"),
        sa.UniqueConstraint("analysis_id"),
    )
    op.create_index("ix_analysis_runs_tenant_id", "analysis_runs", ["tenant_id"])
    op.create_index("ix_analysis_runs_repository_id", "analysis_runs", ["repository_id"])

    op.create_table(
        "webhook_deliveries",
        sa.Column("delivery_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=200), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("delivery_id"),
    )
    op.create_index(
        "ix_webhook_deliveries_tenant_id",
        "webhook_deliveries",
        ["tenant_id"],
    )

    op.create_table(
        "github_check_runs",
        sa.Column("analysis_id", sa.String(length=80), nullable=False),
        sa.Column("check_run_id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("analysis_id"),
    )

    op.create_table(
        "analysis_jobs",
        sa.Column("job_id", sa.String(length=80), nullable=False),
        sa.Column("delivery_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=200), nullable=False),
        sa.Column("repository_id", sa.String(length=300), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("leased_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("job_id"),
        sa.UniqueConstraint("delivery_id"),
    )
    op.create_index("ix_analysis_jobs_tenant_id", "analysis_jobs", ["tenant_id"])
    op.create_index("ix_analysis_jobs_repository_id", "analysis_jobs", ["repository_id"])
    op.create_index("ix_analysis_jobs_status", "analysis_jobs", ["status"])


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_decision_embedding_hnsw")
        op.execute("DROP INDEX IF EXISTS ix_decision_search_fts")
    op.drop_index("ix_analysis_jobs_status", table_name="analysis_jobs")
    op.drop_index("ix_analysis_jobs_repository_id", table_name="analysis_jobs")
    op.drop_index("ix_analysis_jobs_tenant_id", table_name="analysis_jobs")
    op.drop_table("analysis_jobs")
    op.drop_table("github_check_runs")
    op.drop_index("ix_webhook_deliveries_tenant_id", table_name="webhook_deliveries")
    op.drop_table("webhook_deliveries")
    op.drop_index("ix_analysis_runs_repository_id", table_name="analysis_runs")
    op.drop_index("ix_analysis_runs_tenant_id", table_name="analysis_runs")
    op.drop_table("analysis_runs")
    op.drop_index("ix_decision_records_status", table_name="decision_records")
    op.drop_index("ix_decision_tenant_repo_status", table_name="decision_records")
    op.drop_table("decision_records")
    op.drop_index("ix_source_snapshots_repository_id", table_name="source_snapshots")
    op.drop_table("source_snapshots")
