from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, Protocol

from fastapi import FastAPI, HTTPException, Request, Response, status
from pydantic import ValidationError

from archproof.config import Settings
from archproof.github.events import PullRequestWebhook
from archproof.github.signatures import validate_delivery_id, verify_webhook_signature

MAX_WEBHOOK_BYTES = 2 * 1024 * 1024


class PullRequestWebhookHandler(Protocol):
    def handle_pull_request(
        self,
        *,
        delivery_id: str,
        payload: PullRequestWebhook,
    ) -> dict[str, str | int]: ...


def create_app(
    settings: Settings | None = None,
    webhook_service: PullRequestWebhookHandler | None = None,
    readiness_check: Callable[[], bool] | None = None,
) -> FastAPI:
    selected_settings = settings or Settings()
    app = FastAPI(
        title="ArchProof",
        version="0.1.0",
        docs_url="/docs" if selected_settings.env != "production" else None,
        redoc_url=None,
    )

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    def ready() -> dict[str, str]:
        try:
            ready_now = readiness_check is None or readiness_check()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="dependency readiness check failed",
            ) from exc
        if not ready_now:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="dependencies are not ready",
            )
        return {"status": "ready"}

    @app.post("/webhooks/github")
    async def github_webhook(request: Request) -> Response:
        body = await request.body()
        if len(body) > MAX_WEBHOOK_BYTES:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        signature = request.headers.get("X-Hub-Signature-256", "")
        if not verify_webhook_signature(selected_settings.webhook_secret, body, signature):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="invalid webhook signature",
            )
        try:
            delivery_id = validate_delivery_id(request.headers.get("X-GitHub-Delivery", ""))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        event = request.headers.get("X-GitHub-Event", "")
        if event == "ping":
            return Response(
                content=json.dumps({"status": "pong", "delivery_id": delivery_id}),
                media_type="application/json",
            )
        if event != "pull_request":
            return Response(
                content=json.dumps({"status": "ignored", "delivery_id": delivery_id}),
                media_type="application/json",
            )
        if webhook_service is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="GitHub integration is not configured",
            )
        try:
            raw_payload: Any = json.loads(body)
            payload = PullRequestWebhook.model_validate(raw_payload)
            result = webhook_service.handle_pull_request(
                delivery_id=delivery_id,
                payload=payload,
            )
        except (json.JSONDecodeError, ValidationError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="invalid pull_request webhook payload",
            ) from exc
        return Response(content=json.dumps(result), media_type="application/json")

    return app
