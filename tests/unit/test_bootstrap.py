from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from archproof.bootstrap import _build_orchestrator, create_configured_app
from archproof.config import Settings
from archproof.persistence.database import create_database_engine, create_session_factory


def test_bootstrap_builds_offline_application(tmp_path) -> None:
    app = create_configured_app(
        Settings(database_url=f"sqlite+pysqlite:///{tmp_path / 'offline.db'}")
    )

    assert TestClient(app).get("/healthz").json() == {"status": "ok"}


def test_bootstrap_requires_prices_when_openai_is_enabled(tmp_path) -> None:
    settings = Settings(
        database_url=f"sqlite+pysqlite:///{tmp_path / 'openai.db'}",
        openai_api_key="configured-key",
    )

    with pytest.raises(ValueError, match="token prices"):
        _build_orchestrator(
            settings,
            create_session_factory(create_database_engine(settings.database_url)),
        )


def test_bootstrap_constructs_openai_provider_without_network(tmp_path) -> None:
    settings = Settings(
        database_url=f"sqlite+pysqlite:///{tmp_path / 'openai.db'}",
        openai_api_key="configured-key",
        openai_input_price_microusd_per_million=1,
        openai_output_price_microusd_per_million=1,
    )

    orchestrator = _build_orchestrator(
        settings,
        create_session_factory(create_database_engine(settings.database_url)),
    )
    assert orchestrator is not None


def test_settings_requires_private_key_path() -> None:
    with pytest.raises(ValueError, match="PRIVATE_KEY_PATH"):
        Settings().read_github_private_key()
