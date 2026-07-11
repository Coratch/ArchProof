from __future__ import annotations

from enum import StrEnum
from threading import RLock


class DeliveryStatus(StrEnum):
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class InMemoryDeliveryStore:
    def __init__(self) -> None:
        self._statuses: dict[str, DeliveryStatus] = {}
        self._lock = RLock()

    def begin(self, delivery_id: str) -> bool:
        with self._lock:
            status = self._statuses.get(delivery_id)
            if status in {DeliveryStatus.PROCESSING, DeliveryStatus.COMPLETED}:
                return False
            self._statuses[delivery_id] = DeliveryStatus.PROCESSING
            return True

    def complete(self, delivery_id: str) -> None:
        with self._lock:
            self._statuses[delivery_id] = DeliveryStatus.COMPLETED

    def fail(self, delivery_id: str) -> None:
        with self._lock:
            self._statuses[delivery_id] = DeliveryStatus.FAILED

    def status(self, delivery_id: str) -> DeliveryStatus | None:
        with self._lock:
            return self._statuses.get(delivery_id)


class InMemoryCheckRunStore:
    def __init__(self) -> None:
        self._check_ids: dict[str, int] = {}
        self._lock = RLock()

    def get(self, analysis_id: str) -> int | None:
        with self._lock:
            return self._check_ids.get(analysis_id)

    def save(self, analysis_id: str, check_run_id: int) -> None:
        with self._lock:
            existing = self._check_ids.get(analysis_id)
            if existing is not None and existing != check_run_id:
                raise ValueError("analysis already maps to a different GitHub check run")
            self._check_ids[analysis_id] = check_run_id
