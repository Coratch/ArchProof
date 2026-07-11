from __future__ import annotations

import hashlib
import hmac

from fastapi.testclient import TestClient

from archproof.api import create_app
from archproof.config import Settings


class FakeWebhookService:
    def __init__(self) -> None:
        self.calls = 0

    def handle_pull_request(self, *, delivery_id, payload):
        self.calls += 1
        return {
            "status": "completed",
            "delivery_id": delivery_id,
            "analysis_id": "analysis_test",
            "check_run_id": 123,
        }


def _headers(body: bytes, *, event: str = "pull_request", delivery: str = "delivery-1"):
    signature = "sha256=" + hmac.new(b"webhook-secret", body, hashlib.sha256).hexdigest()
    return {
        "X-Hub-Signature-256": signature,
        "X-GitHub-Delivery": delivery,
        "X-GitHub-Event": event,
        "Content-Type": "application/json",
    }


def _payload() -> bytes:
    return b"""{
      "action": "opened",
      "number": 42,
      "repository": {"id": 99, "full_name": "acme/payments-demo"},
      "installation": {"id": 123},
      "pull_request": {
        "number": 42,
        "title": "Architecture change",
        "draft": false,
        "head": {"sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}
      }
    }"""


def test_health_and_signed_pull_request_webhook() -> None:
    service = FakeWebhookService()
    app = create_app(Settings(webhook_secret="webhook-secret"), service)
    client = TestClient(app)

    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}
    body = _payload()
    response = client.post("/webhooks/github", content=body, headers=_headers(body))

    assert response.status_code == 200
    assert response.json()["analysis_id"] == "analysis_test"
    assert service.calls == 1


def test_webhook_rejects_invalid_signature_and_payload() -> None:
    app = create_app(Settings(webhook_secret="webhook-secret"), FakeWebhookService())
    client = TestClient(app)
    body = _payload()

    invalid = client.post(
        "/webhooks/github",
        content=body,
        headers={
            **_headers(body),
            "X-Hub-Signature-256": "sha256=bad",
        },
    )
    assert invalid.status_code == 401

    malformed = b'{"action":"opened"}'
    response = client.post(
        "/webhooks/github",
        content=malformed,
        headers=_headers(malformed),
    )
    assert response.status_code == 422


def test_ping_and_unconfigured_integration() -> None:
    body = b"{}"
    client = TestClient(create_app(Settings(webhook_secret="webhook-secret")))

    ping = client.post(
        "/webhooks/github",
        content=body,
        headers=_headers(body, event="ping"),
    )
    assert ping.json()["status"] == "pong"

    unavailable = client.post(
        "/webhooks/github",
        content=_payload(),
        headers=_headers(_payload()),
    )
    assert unavailable.status_code == 503


def test_readiness_failure_is_service_unavailable() -> None:
    client = TestClient(
        create_app(
            Settings(webhook_secret="webhook-secret"),
            readiness_check=lambda: False,
        )
    )

    assert client.get("/readyz").status_code == 503
