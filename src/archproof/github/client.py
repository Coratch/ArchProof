from __future__ import annotations

from typing import Any

import httpx

from archproof.domain.errors import GitHubError
from archproof.domain.models import AnalysisOutcome, AnalysisReport


class GitHubClient:
    def __init__(
        self,
        *,
        api_url: str = "https://api.github.com",
        api_version: str = "2026-03-10",
        client: httpx.Client | None = None,
    ) -> None:
        self._api_url = api_url.rstrip("/")
        self._api_version = api_version
        self._client = client or httpx.Client(timeout=30.0)

    def get_pull_request_diff(
        self,
        *,
        repository: str,
        pull_request_number: int,
        token: str,
    ) -> str:
        response = self._request(
            "GET",
            f"/repos/{repository}/pulls/{pull_request_number}",
            token=token,
            accept="application/vnd.github.diff",
        )
        return response.text

    def create_check_run(
        self,
        *,
        repository: str,
        head_sha: str,
        report: AnalysisReport,
        markdown: str,
        token: str,
    ) -> dict[str, Any]:
        if report.outcome is AnalysisOutcome.COMPLETED_WITHOUT_FINDINGS:
            conclusion = "success"
            title = "No architecture conflicts found"
        elif report.outcome is AnalysisOutcome.COMPLETED_WITH_FINDINGS:
            conclusion = "neutral"
            title = f"{len(report.findings)} potential architecture conflict(s)"
        elif report.outcome is AnalysisOutcome.ABSTAINED:
            conclusion = "neutral"
            title = "ArchProof abstained"
        else:
            conclusion = "neutral"
            title = "ArchProof analysis did not complete"
        summary = (
            f"Outcome: {report.outcome.value}. "
            f"Analysis {report.analysis_id} is evidence-backed and non-blocking."
        )
        response = self._request(
            "POST",
            f"/repos/{repository}/check-runs",
            token=token,
            json={
                "name": "ArchProof",
                "head_sha": head_sha,
                "status": "completed",
                "conclusion": conclusion,
                "external_id": report.analysis_id,
                "output": {
                    "title": title[:255],
                    "summary": summary[:65_535],
                    "text": markdown[:65_535],
                },
            },
        )
        payload = response.json()
        if not isinstance(payload, dict):
            raise GitHubError("GitHub check run response was not a JSON object")
        return payload

    def _request(
        self,
        method: str,
        path: str,
        *,
        token: str,
        accept: str = "application/vnd.github+json",
        json: dict[str, Any] | None = None,
    ) -> httpx.Response:
        try:
            response = self._client.request(
                method,
                f"{self._api_url}{path}",
                headers={
                    "Accept": accept,
                    "Authorization": f"Bearer {token}",
                    "X-GitHub-Api-Version": self._api_version,
                },
                json=json,
            )
            response.raise_for_status()
            return response
        except httpx.HTTPError as exc:
            status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            suffix = f" (HTTP {status})" if status else ""
            raise GitHubError(f"GitHub API request failed{suffix}") from exc
