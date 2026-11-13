from __future__ import annotations

import copy
import threading
from collections import OrderedDict, deque
from datetime import datetime, timezone
from typing import Any

from ..config import IOT_SENSOR_STALE_TIMEOUT_SECONDS
from .alert_service import AlertService, alert_service
from .engine import DecisionEngine


UTC = timezone.utc
HISTORY_RETENTION_SECONDS = max(10, IOT_SENSOR_STALE_TIMEOUT_SECONDS)
MAX_HISTORY_SIZE = 256
MAX_DEDUPE_KEYS = 512


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("event timestamp must be a timezone-aware ISO 8601 timestamp.")
    try:
        timestamp = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("event timestamp must be a timezone-aware ISO 8601 timestamp.") from exc
    if timestamp.tzinfo is None:
        raise ValueError("event timestamp must include a timezone.")
    return timestamp.astimezone(UTC)


class DecisionPipeline:
    """Coordinate bounded camera and IoT histories with decision evaluation."""

    def __init__(
        self,
        *,
        engine: DecisionEngine | None = None,
        alerts: AlertService | None = None,
        max_history_size: int = MAX_HISTORY_SIZE,
    ) -> None:
        if max_history_size <= 0:
            raise ValueError("max_history_size must be positive.")
        self._lock = threading.RLock()
        self._engine = engine or DecisionEngine()
        self._alerts = alerts or alert_service
        self._max_history_size = max_history_size
        self._camera_events: deque[dict[str, Any]] = deque(maxlen=max_history_size)
        self._sensor_readings: deque[dict[str, Any]] = deque(maxlen=max_history_size)
        self._seen_camera_events: OrderedDict[str, None] = OrderedDict()
        self._seen_sensor_readings: OrderedDict[tuple[Any, Any], None] = OrderedDict()
        self._latest_evaluation: dict[str, Any] | None = None

    def ingest_camera_event(self, event: dict[str, Any]) -> dict[str, Any] | None:
        """Process one current live-camera event, including empty detections."""
        if not isinstance(event, dict) or event.get("source") != "live_camera":
            return None
        timestamp = _parse_timestamp(event.get("timestamp"))
        event_key = event.get("event_id")
        if not isinstance(event_key, str) or not event_key:
            event_key = self._camera_event_key(event)

        with self._lock:
            if self._remember(self._seen_camera_events, event_key):
                return copy.deepcopy(self._latest_evaluation)
            self._camera_events.append(copy.deepcopy(event))
            self._prune(timestamp)
            evaluation = self._evaluate(
                evaluation_timestamp=timestamp,
                camera_coverage=[{
                    "source_id": event.get("source_id"),
                    "status": "available",
                }],
            )
            self._latest_evaluation = evaluation
            return copy.deepcopy(evaluation)

    def ingest_sensor_reading(self, reading: dict[str, Any]) -> dict[str, Any]:
        """Process one validated reading after IoT service storage."""
        if not isinstance(reading, dict):
            raise ValueError("sensor reading must be an object.")
        timestamp = _parse_timestamp(reading.get("timestamp"))
        reading_key = (reading.get("device_id"), reading.get("timestamp"))

        with self._lock:
            if self._remember(self._seen_sensor_readings, reading_key):
                return copy.deepcopy(self._latest_evaluation or {})
            self._sensor_readings.append(copy.deepcopy(reading))
            self._prune(timestamp)
            evaluation = self._evaluate(evaluation_timestamp=timestamp)
            self._latest_evaluation = evaluation
            return copy.deepcopy(evaluation)

    def latest_evaluation(self) -> dict[str, Any] | None:
        with self._lock:
            return copy.deepcopy(self._latest_evaluation)

    def clear(self) -> None:
        """Clear bounded histories and deduplication state."""
        with self._lock:
            self._camera_events.clear()
            self._sensor_readings.clear()
            self._seen_camera_events.clear()
            self._seen_sensor_readings.clear()
            self._latest_evaluation = None

    def _evaluate(
        self,
        *,
        evaluation_timestamp: datetime,
        camera_coverage: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        latest_camera_events = self._latest_camera_events()
        evaluation = self._engine.evaluate(
            ai_events=latest_camera_events,
            sensor_readings=self._latest_sensor_readings(),
            evaluation_timestamp=evaluation_timestamp,
        )
        source_health = {"ai": camera_coverage} if camera_coverage else None
        self._alerts.process_evaluation(evaluation, source_health=source_health)
        return evaluation

    def _latest_camera_events(self) -> list[dict[str, Any]]:
        latest: dict[Any, dict[str, Any]] = {}
        for event in self._camera_events:
            source_id = event.get("source_id")
            current = latest.get(source_id)
            if current is None or _parse_timestamp(event["timestamp"]) >= _parse_timestamp(
                current["timestamp"]
            ):
                latest[source_id] = event
        return list(latest.values())

    def _latest_sensor_readings(self) -> list[dict[str, Any]]:
        latest: dict[Any, dict[str, Any]] = {}
        for reading in self._sensor_readings:
            device_id = reading.get("device_id")
            current = latest.get(device_id)
            if current is None or _parse_timestamp(reading["timestamp"]) >= _parse_timestamp(
                current["timestamp"]
            ):
                latest[device_id] = reading
        return list(latest.values())

    def _prune(self, evaluation_timestamp: datetime) -> None:
        cutoff = evaluation_timestamp.timestamp() - HISTORY_RETENTION_SECONDS
        self._camera_events = deque(
            (
                event for event in self._camera_events
                if _parse_timestamp(event["timestamp"]).timestamp() >= cutoff
            ),
            maxlen=self._max_history_size,
        )
        self._sensor_readings = deque(
            (
                reading for reading in self._sensor_readings
                if _parse_timestamp(reading["timestamp"]).timestamp() >= cutoff
            ),
            maxlen=self._max_history_size,
        )

    @staticmethod
    def _camera_event_key(event: dict[str, Any]) -> str:
        return "|".join(
            str(event.get(field))
            for field in ("source_id", "timestamp", "session_generation", "frame_sequence")
        )

    @staticmethod
    def _remember(store: OrderedDict[Any, None], key: Any) -> bool:
        if key in store:
            return True
        store[key] = None
        while len(store) > MAX_DEDUPE_KEYS:
            store.popitem(last=False)
        return False


decision_pipeline = DecisionPipeline()


__all__ = ["DecisionPipeline", "decision_pipeline"]
