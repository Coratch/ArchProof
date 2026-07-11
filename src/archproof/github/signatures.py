from __future__ import annotations

import hashlib
import hmac
import re

_DELIVERY_ID = re.compile(r"^[A-Za-z0-9-]{1,100}$")


def verify_webhook_signature(secret: str, body: bytes, signature_header: str) -> bool:
    if not secret or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


def validate_delivery_id(delivery_id: str) -> str:
    if not _DELIVERY_ID.fullmatch(delivery_id):
        raise ValueError("invalid X-GitHub-Delivery header")
    return delivery_id
