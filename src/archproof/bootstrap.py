from __future__ import annotations

from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from archproof.api import PullRequestWebhookHandler, create_app
from archproof.application.orchestrator import PullRequestReviewOrchestrator
from archproof.application.ports import EmbeddingProvider, ModelProvider
from archproof.config import Settings
from archproof.github.auth import GitHubAppAuth
from archproof.github.client import GitHubClient
from archproof.github.jobs import (
    GitHubJobWorker,
    GitHubWebhookDispatcher,
)
from archproof.github.service import GitHubWebhookService
from archproof.persistence.database import create_database_engine, create_session_factory
from archproof.persistence.repositories import (
    SqlAlchemyAnalysisRepository,
    SqlAlchemyCheckRunStore,
    SqlAlchemyDeliveryStore,
    SqlAlchemyPullRequestJobQueue,
)
from archproof.persistence.retrieval import SqlAlchemyHybridDecisionRetriever
from archproof.providers.demo import DemoModelProvider
from archproof.providers.openai import OpenAIProvider
from archproof.telemetry import console_trace_sink


def create_configured_app(settings: Settings | None = None) -> FastAPI:
    selected = settings or Settings()
    engine = create_database_engine(selected.database_url)
    sessions = create_session_factory(engine)

    webhook_handler: PullRequestWebhookHandler | None = None
    if selected.webhook_secret:
        webhook_handler = GitHubWebhookDispatcher(SqlAlchemyPullRequestJobQueue(sessions))
    return create_app(
        selected,
        webhook_handler,
        readiness_check=lambda: _database_ready(engine),
    )


def create_configured_worker(settings: Settings | None = None) -> GitHubJobWorker:
    selected = settings or Settings()
    if not _github_is_configured(selected):
        raise ValueError("GitHub App settings are required to run the worker")
    sessions = create_session_factory(create_database_engine(selected.database_url))
    orchestrator = _build_orchestrator(selected, sessions)
    processor, queue = _build_github_processor(selected, sessions, orchestrator)
    return GitHubJobWorker(queue=queue, processor=processor)


def _build_orchestrator(
    selected: Settings,
    sessions: sessionmaker[Session],
) -> PullRequestReviewOrchestrator:
    if selected.openai_api_key:
        if (
            selected.openai_input_price_microusd_per_million is None
            or selected.openai_output_price_microusd_per_million is None
        ):
            raise ValueError(
                "OpenAI token prices are required to enforce the configured cost budget"
            )
        openai_provider = OpenAIProvider(
            api_key=selected.openai_api_key,
            model=selected.openai_model,
            embedding_model=selected.openai_embedding_model,
            embedding_dimensions=selected.openai_embedding_dimensions,
            input_price_microusd_per_million=(selected.openai_input_price_microusd_per_million),
            output_price_microusd_per_million=(selected.openai_output_price_microusd_per_million),
            base_url=selected.openai_api_url,
        )
        provider: ModelProvider = openai_provider
        embeddings: EmbeddingProvider | None = openai_provider
    else:
        provider = DemoModelProvider()
        embeddings = None

    trace_sink = console_trace_sink(selected.otel_service_name) if selected.otel_enabled else None
    return PullRequestReviewOrchestrator(
        provider=provider,
        retriever=SqlAlchemyHybridDecisionRetriever(sessions, embeddings=embeddings),
        analyses=SqlAlchemyAnalysisRepository(sessions),
        trace_sink=trace_sink,
    )


def _github_is_configured(selected: Settings) -> bool:
    return bool(
        selected.webhook_secret
        and selected.github_app_client_id
        and selected.github_private_key_path
    )


def _build_github_processor(
    selected: Settings,
    sessions: sessionmaker[Session],
    orchestrator: PullRequestReviewOrchestrator,
) -> tuple[GitHubWebhookService, SqlAlchemyPullRequestJobQueue]:
    auth = GitHubAppAuth(
        client_id=selected.github_app_client_id,
        private_key=selected.read_github_private_key(),
        api_url=selected.github_api_url,
        api_version=selected.github_api_version,
    )
    queue = SqlAlchemyPullRequestJobQueue(sessions)
    processor = GitHubWebhookService(
        auth=auth,
        github=GitHubClient(
            api_url=selected.github_api_url,
            api_version=selected.github_api_version,
        ),
        orchestrator=orchestrator,
        deliveries=SqlAlchemyDeliveryStore(sessions),
        check_runs=SqlAlchemyCheckRunStore(sessions),
    )
    return processor, queue


def _database_ready(engine: Engine) -> bool:
    with engine.connect() as connection:
        value: object = connection.scalar(text("SELECT 1"))
        return value == 1
