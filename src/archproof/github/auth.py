from __future__ import annotations

from datetime import UTC, datetime, timedelta
from threading import RLock
from typing import Any

import httpx
import jwt
from pydantic import BaseModel, ConfigDict

from archproof.domain.errors import GitHubError


class InstallationToken(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    token: str
    expires_at: datetime


class GitHubAppAuth:
    def __init__(
        self,
        *,
        client_id: str,
        private_key: str,
        api_url: str = "https://api.github.com",
        api_version: str = "2026-03-10",
        client: httpx.Client | None = None,
    ) -> None:
        if not client_id:
            raise ValueError("GitHub App client ID is required")
        if not private_key:
            raise ValueError("GitHub App private key is required")
        self._client_id = client_id
        self._private_key = private_key
        self._api_url = api_url.rstrip("/")
        self._api_version = api_version
        self._client = client or httpx.Client(timeout=20.0)
        self._cache: dict[tuple[int, int | None], InstallationToken] = {}
        self._lock = RLock()

    def app_jwt(self, *, now: datetime | None = None) -> str:
        issued_at = now or datetime.now(UTC)
        payload = {
            "iat": int((issued_at - timedelta(seconds=60)).timestamp()),
            "exp": int((issued_at + timedelta(minutes=9)).timestamp()),
            "iss": self._client_id,
        }
        encoded = jwt.encode(payload, self._private_key, algorithm="RS256")
        return str(encoded)

    def installation_token(
        self,
        installation_id: int,
        *,
        repository_id: int | None = None,
        now: datetime | None = None,
    ) -> str:
        current = now or datetime.now(UTC)
        key = (installation_id, repository_id)
        with self._lock:
            cached = self._cache.get(key)
            if cached and cached.expires_at > current + timedelta(minutes=5):
                return cached.token

        body: dict[str, Any] = {
            "permissions": {
                "checks": "write",
                "pull_requests": "read",
            }
        }
        if repository_id is not None:
            body["repository_ids"] = [repository_id]
        try:
            response = self._client.post(
                f"{self._api_url}/app/installations/{installation_id}/access_tokens",
                headers={
                    "Accept": "application/vnd.github+json",
                    "Authorization": f"Bearer {self.app_jwt(now=current)}",
                    "X-GitHub-Api-Version": self._api_version,
                },
                json=body,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            suffix = f" (HTTP {status})" if status else ""
            raise GitHubError(f"failed to create GitHub installation token{suffix}") from exc
        token = InstallationToken.model_validate(response.json())
        with self._lock:
            self._cache[key] = token
        return token.token
