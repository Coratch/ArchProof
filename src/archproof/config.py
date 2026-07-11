from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ARCHPROOF_",
        env_file=".env",
        extra="ignore",
    )

    env: str = "development"
    database_url: str = "sqlite+pysqlite:///./archproof.db"
    webhook_secret: str = ""
    github_app_client_id: str = ""
    github_private_key_path: Path | None = None
    github_api_url: str = "https://api.github.com"
    github_api_version: str = "2026-03-10"
    openai_api_key: str = ""
    openai_api_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-5.6"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_embedding_dimensions: int = Field(default=1024, ge=1, le=2048)
    openai_input_price_microusd_per_million: int | None = Field(default=None, ge=0)
    openai_output_price_microusd_per_million: int | None = Field(default=None, ge=0)
    otel_enabled: bool = False
    otel_service_name: str = "archproof"
    log_level: str = "INFO"

    def read_github_private_key(self) -> str:
        if self.github_private_key_path is None:
            raise ValueError("ARCHPROOF_GITHUB_PRIVATE_KEY_PATH is required")
        return self.github_private_key_path.read_text(encoding="utf-8")
