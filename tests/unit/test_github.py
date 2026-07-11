from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from archproof.demo import run_demo
from archproof.github.auth import GitHubAppAuth
from archproof.github.client import GitHubClient
from archproof.github.events import PullRequestWebhook
from archproof.github.service import GitHubWebhookService
from archproof.github.signatures import validate_delivery_id, verify_webhook_signature


def _private_key() -> tuple[str, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    public_pem = (
        key.public_key()
        .public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode()
    )
    return private_pem, public_pem


def _payload(*, action: str = "opened", draft: bool = False) -> PullRequestWebhook:
    return PullRequestWebhook.model_validate(
        {
            "action": action,
            "number": 42,
            "repository": {"id": 99, "full_name": "acme/payments-demo"},
            "installation": {"id": 123},
            "pull_request": {
                "number": 42,
                "title": "Architecture change",
                "draft": draft,
                "head": {"sha": "a" * 40},
            },
        }
    )


def test_webhook_signature_and_delivery_validation() -> None:
    body = b'{"action":"opened"}'
    import hashlib
    import hmac

    signature = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature("secret", body, signature)
    assert not verify_webhook_signature("secret", body + b"x", signature)
    assert not verify_webhook_signature("", body, signature)
    assert validate_delivery_id("delivery-123") == "delivery-123"
    with pytest.raises(ValueError, match="invalid"):
        validate_delivery_id("../delivery")


def test_webhook_rejects_mismatched_pull_request_numbers() -> None:
    with pytest.raises(ValueError, match="numbers must match"):
        PullRequestWebhook.model_validate(
            {
                "action": "opened",
                "number": 42,
                "repository": {"id": 99, "full_name": "acme/payments-demo"},
                "installation": {"id": 123},
                "pull_request": {"number": 43, "head": {"sha": "a" * 40}},
            }
        )


def test_app_jwt_and_installation_token_are_scoped_and_cached() -> None:
    private_pem, public_pem = _private_key()
    now = datetime(2026, 7, 11, 1, 0, tzinfo=UTC)
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        body = json.loads(request.content)
        assert request.url.path == "/app/installations/123/access_tokens"
        assert request.headers["x-github-api-version"] == "2026-03-10"
        assert body["repository_ids"] == [99]
        assert body["permissions"]["checks"] == "write"
        assert body["permissions"]["pull_requests"] == "read"
        assert "contents" not in body["permissions"]
        return httpx.Response(
            201,
            json={
                "token": "ghs_new_stateless_format_without_length_assumption",
                "expires_at": (now + timedelta(hours=1)).isoformat(),
            },
        )

    auth = GitHubAppAuth(
        client_id="Iv1.client-id",
        private_key=private_pem,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    app_token = auth.app_jwt(now=now)
    claims = jwt.decode(
        app_token,
        public_pem,
        algorithms=["RS256"],
        options={"verify_exp": False, "verify_iat": False},
        audience=None,
    )
    assert claims["iss"] == "Iv1.client-id"
    assert claims["iat"] == int((now - timedelta(seconds=60)).timestamp())
    assert claims["exp"] == int((now + timedelta(minutes=9)).timestamp())

    first = auth.installation_token(123, repository_id=99, now=now)
    second = auth.installation_token(123, repository_id=99, now=now)
    assert first == second
    assert len(requests) == 1


def test_github_client_fetches_diff_and_publishes_nonblocking_check(project_root) -> None:
    report, _ = run_demo(project_root)
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer installation-token"
        if request.method == "GET":
            assert request.headers["accept"] == "application/vnd.github.diff"
            return httpx.Response(200, text="diff --git a/a b/a\n")
        captured.append(json.loads(request.content))
        return httpx.Response(201, json={"id": 9876, "html_url": "https://github.com/check/9876"})

    github = GitHubClient(client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert (
        github.get_pull_request_diff(
            repository="acme/payments-demo",
            pull_request_number=42,
            token="installation-token",
        )
        == "diff --git a/a b/a\n"
    )
    result = github.create_check_run(
        repository="acme/payments-demo",
        head_sha="a" * 40,
        report=report,
        markdown="# result",
        token="installation-token",
    )
    assert result["id"] == 9876
    assert captured[0]["conclusion"] == "neutral"
    assert captured[0]["external_id"] == report.analysis_id


def test_webhook_service_is_delivery_and_analysis_idempotent(project_root) -> None:
    report, _ = run_demo(project_root)

    class FakeAuth:
        calls = 0

        def installation_token(self, installation_id, *, repository_id=None):
            self.calls += 1
            assert installation_id == 123
            assert repository_id == 99
            return "token"

    class FakeGitHub:
        check_calls = 0

        def get_pull_request_diff(self, **kwargs):
            return (project_root / "examples/demo/diffs/violation.diff").read_text()

        def create_check_run(self, **kwargs):
            self.check_calls += 1
            assert kwargs["report"] == report
            return {"id": 555}

    class FakeOrchestrator:
        def review(self, context):
            assert context.tenant_id == "github-installation:123"
            return report

    auth = FakeAuth()
    github = FakeGitHub()
    service = GitHubWebhookService(
        auth=auth,
        github=github,
        orchestrator=FakeOrchestrator(),
    )

    first = service.handle_pull_request(delivery_id="delivery-1", payload=_payload())
    duplicate = service.handle_pull_request(delivery_id="delivery-1", payload=_payload())
    same_analysis = service.handle_pull_request(delivery_id="delivery-2", payload=_payload())
    draft = service.handle_pull_request(
        delivery_id="delivery-3",
        payload=_payload(draft=True),
    )

    assert first["status"] == "completed"
    assert duplicate["status"] == "duplicate"
    assert same_analysis["check_run_id"] == 555
    assert github.check_calls == 1
    assert draft["status"] == "ignored_draft"
