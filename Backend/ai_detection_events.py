from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def new_event_id() -> str:
    return str(uuid.uuid4())


class LatestDetectionEventStore:
    """Keep only the newest event; newer events replace older ones."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._event: dict[str, Any] | None = None

    def publish(self, event: dict[str, Any]) -> None:
        with self._lock:
            self._event = event

    def get(self) -> dict[str, Any] | None:
        with self._lock:
            return self._event.copy() if self._event is not None else None

    def clear(self) -> None:
        with self._lock:
            self._event = None
