from __future__ import annotations

import json
import logging
import math
import queue
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import DATABASE_PATH


UTC = timezone.utc
DEFAULT_EVENT_QUEUE_SIZE = 128
CAMERA_STOP_FLUSH_TIMEOUT_SECONDS = 5.0
LOGGER = logging.getLogger(__name__)
_STOP_WRITER = object()
SQLITE_INTEGER_MAX = 9_223_372_036_854_775_807


class AIDetectionStorageError(RuntimeError):
    """Raised when an AI detection event cannot be stored or retrieved."""


def _utc_timestamp(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be a valid timezone-aware ISO 8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be a valid timezone-aware ISO 8601 timestamp.") from exc
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone.")
    return parsed.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _optional_integer(event: dict[str, Any], field: str, minimum: int = 0) -> int | None:
    value = event.get(field)
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not minimum <= value <= SQLITE_INTEGER_MAX
    ):
        raise ValueError(f"{field} must be an integer greater than or equal to {minimum}.")
    return value


def _optional_number(event: dict[str, Any], field: str, minimum: float = 0.0) -> float | None:
    value = event.get(field)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite number.")
    try:
        numeric_value = float(value)
    except OverflowError as exc:
        raise ValueError(f"{field} must be a finite number.") from exc
    if not math.isfinite(numeric_value):
        raise ValueError(f"{field} must be a finite number.")
    if numeric_value < minimum:
        raise ValueError(f"{field} must be greater than or equal to {minimum:g}.")
    return numeric_value


def _finite_numeric(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def _validate_detections(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise ValueError("detections must be a non-empty list for persisted events.")
    for index, detection in enumerate(value):
        prefix = f"detections[{index}]"
        if not isinstance(detection, dict):
            raise ValueError(f"{prefix} must be an object.")
        class_id = detection.get("class_id")
        if (
            isinstance(class_id, bool)
            or not isinstance(class_id, int)
            or not 0 <= class_id <= SQLITE_INTEGER_MAX
        ):
            raise ValueError(f"{prefix}.class_id must be a non-negative integer.")
        class_name = detection.get("class_name")
        if not isinstance(class_name, str) or not class_name.strip():
            raise ValueError(f"{prefix}.class_name must be a non-empty string.")
        confidence = detection.get("confidence")
        if (
            not _finite_numeric(confidence)
            or not 0.0 <= confidence <= 1.0
        ):
            raise ValueError(f"{prefix}.confidence must be a finite number between 0 and 1.")

        box = detection.get("bounding_box", detection.get("bbox"))
        if not isinstance(box, dict):
            raise ValueError(f"{prefix}.bounding_box must be an object.")
        for coordinate in ("x1", "y1", "x2", "y2"):
            coordinate_value = box.get(coordinate)
            if (
                not _finite_numeric(coordinate_value)
            ):
                raise ValueError(f"{prefix}.bounding_box.{coordinate} must be a finite number.")
    return value


class AIDetectionEventService:
    """Validate and persist complete AI camera detection events in SQLite."""

    def __init__(self, database_path: str | Path | None = None) -> None:
        self.database_path = Path(database_path) if database_path is not None else DATABASE_PATH
        self._lock = threading.RLock()
        self._database_initialized = False

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.database_path), timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def _ensure_database(self) -> None:
        if self._database_initialized:
            return
        try:
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
            connection = self._connect()
            try:
                connection.execute("PRAGMA journal_mode = WAL")
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS ai_detection_events (
                        event_id TEXT PRIMARY KEY,
                        timestamp TEXT NOT NULL,
                        received_at TEXT NOT NULL,
                        source TEXT NOT NULL,
                        camera_index INTEGER,
                        session_generation INTEGER,
                        frame_sequence INTEGER,
                        image_width INTEGER,
                        image_height INTEGER,
                        inference_duration_ms REAL,
                        device TEXT,
                        detections_json TEXT NOT NULL,
                        event_json TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_ai_detection_events_timestamp
                        ON ai_detection_events(timestamp DESC, event_id DESC);
                    CREATE INDEX IF NOT EXISTS idx_ai_detection_events_camera_timestamp
                        ON ai_detection_events(
                            camera_index, timestamp DESC, event_id DESC
                        );
                    """
                )
            finally:
                connection.close()
            self._database_initialized = True
        except (OSError, sqlite3.Error) as exc:
            LOGGER.exception("Could not initialize AI detection event storage at %s", self.database_path)
            raise AIDetectionStorageError("Could not initialize AI detection event storage.") from exc

    @staticmethod
    def _validated_values(event: Any) -> tuple[dict[str, Any], tuple[Any, ...]]:
        if not isinstance(event, dict):
            raise ValueError("event must be an object.")
        event_id = event.get("event_id")
        if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 128:
            raise ValueError("event_id must be a non-empty string of at most 128 characters.")
        timestamp = _utc_timestamp(event.get("timestamp"))
        source = event.get("source")
        if not isinstance(source, str) or not source.strip() or len(source) > 64:
            raise ValueError("source must be a non-empty string of at most 64 characters.")
        camera_index = _optional_integer(event, "camera_index")
        session_generation = _optional_integer(event, "session_generation")
        frame_sequence = _optional_integer(event, "frame_sequence", minimum=1)
        image_width = _optional_integer(event, "image_width", minimum=1)
        image_height = _optional_integer(event, "image_height", minimum=1)
        inference_duration_ms = _optional_number(event, "inference_duration_ms")
        device = event.get("device")
        if device is not None and (not isinstance(device, str) or len(device) > 64):
            raise ValueError("device must be a string of at most 64 characters when provided.")
        detections = _validate_detections(event.get("detections"))

        try:
            event_json = json.dumps(
                event,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )
            detections_json = json.dumps(
                detections,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("event must contain only valid JSON values.") from exc
        received_at = datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
        values = (
            event_id,
            timestamp,
            received_at,
            source,
            camera_index,
            session_generation,
            frame_sequence,
            image_width,
            image_height,
            inference_duration_ms,
            device,
            detections_json,
            event_json,
        )
        return event, values

    def store_event(self, event: Any) -> dict[str, Any]:
        original_event, values = self._validated_values(event)
        with self._lock:
            self._ensure_database()
            try:
                connection = self._connect()
                try:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute(
                        """INSERT INTO ai_detection_events (
                               event_id, timestamp, received_at, source, camera_index,
                               session_generation, frame_sequence, image_width, image_height,
                               inference_duration_ms, device, detections_json, event_json
                           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        values,
                    )
                    connection.commit()
                except Exception:
                    connection.rollback()
                    raise
                finally:
                    connection.close()
            except (OSError, sqlite3.Error) as exc:
                LOGGER.exception("Could not persist AI detection event %s", values[0])
                raise AIDetectionStorageError("Could not store AI detection event.") from exc
        return original_event

    @staticmethod
    def _validated_camera_index(camera_index: int | None) -> int | None:
        if camera_index is None:
            return None
        if (
            isinstance(camera_index, bool)
            or not isinstance(camera_index, int)
            or not 0 <= camera_index <= SQLITE_INTEGER_MAX
        ):
            raise ValueError("camera_index must be a non-negative integer.")
        return camera_index

    def latest_event(self, camera_index: int | None = None) -> dict[str, Any] | None:
        camera_index = self._validated_camera_index(camera_index)
        with self._lock:
            try:
                self._ensure_database()
                connection = self._connect()
                try:
                    if camera_index is None:
                        row = connection.execute(
                            """SELECT event_json FROM ai_detection_events
                               ORDER BY timestamp DESC, event_id DESC LIMIT 1"""
                        ).fetchone()
                    else:
                        row = connection.execute(
                            """SELECT event_json FROM ai_detection_events
                               WHERE camera_index = ?
                               ORDER BY timestamp DESC, event_id DESC LIMIT 1""",
                            (camera_index,),
                        ).fetchone()
                    return json.loads(row["event_json"]) if row else None
                finally:
                    connection.close()
            except (OSError, sqlite3.Error, json.JSONDecodeError) as exc:
                LOGGER.exception("Could not retrieve latest AI detection event")
                raise AIDetectionStorageError("Could not retrieve AI detection event.") from exc

    def event_history(
        self,
        camera_index: int | None = None,
        limit: int = 100,
        after_timestamp: str | None = None,
        after_event_id: str | None = None,
    ) -> list[dict[str, Any]]:
        camera_index = self._validated_camera_index(camera_index)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000.")
        if after_event_id is not None and after_timestamp is None:
            raise ValueError("after_timestamp is required when after_event_id is provided.")
        if after_timestamp is not None:
            after_timestamp = _utc_timestamp(after_timestamp)
            if after_event_id is not None and (
                not isinstance(after_event_id, str)
                or not after_event_id.strip()
                or len(after_event_id) > 128
            ):
                raise ValueError("after_event_id must be a non-empty string of at most 128 characters.")
        with self._lock:
            try:
                self._ensure_database()
                connection = self._connect()
                try:
                    where = []
                    parameters: list[Any] = []
                    if camera_index is not None:
                        where.append("camera_index = ?")
                        parameters.append(camera_index)
                    if after_timestamp is not None:
                        if after_event_id is None:
                            where.append("timestamp >= ?")
                            parameters.append(after_timestamp)
                        else:
                            where.append("(timestamp > ? OR (timestamp = ? AND event_id > ?))")
                            parameters.extend((after_timestamp, after_timestamp, after_event_id))
                    where_sql = "WHERE " + " AND ".join(where) if where else ""
                    if camera_index is None and after_timestamp is None:
                        rows = connection.execute(
                            """SELECT event_json FROM ai_detection_events
                               ORDER BY timestamp DESC, event_id DESC LIMIT ?""",
                            (limit,),
                        ).fetchall()
                    else:
                        rows = connection.execute(
                            f"""SELECT event_json FROM ai_detection_events
                               {where_sql}
                               ORDER BY timestamp DESC, event_id DESC LIMIT ?""",
                            (*parameters, limit),
                        ).fetchall()
                    return [json.loads(row["event_json"]) for row in rows]
                finally:
                    connection.close()
            except (OSError, sqlite3.Error, json.JSONDecodeError) as exc:
                LOGGER.exception("Could not retrieve AI detection event history")
                raise AIDetectionStorageError("Could not retrieve AI detection event history.") from exc

    def detection_summary(self) -> dict[str, Any]:
        """Summarize persisted events and detections without a history-page cap."""
        with self._lock:
            try:
                self._ensure_database()
                connection = self._connect()
                try:
                    totals = connection.execute(
                        """SELECT COUNT(*) AS event_count,
                                  COALESCE(SUM(json_array_length(detections_json)), 0)
                                      AS detection_count
                           FROM ai_detection_events"""
                    ).fetchone()
                    class_rows = connection.execute(
                        """SELECT json_extract(detection.value, '$.class_id') AS class_id,
                                  json_extract(detection.value, '$.class_name') AS class_name,
                                  COUNT(*) AS detection_count
                           FROM ai_detection_events AS event,
                                json_each(event.detections_json) AS detection
                           GROUP BY class_id, class_name
                           ORDER BY detection_count DESC,
                                    class_name COLLATE NOCASE,
                                    class_id"""
                    ).fetchall()
                    by_class = [
                        {
                            "class_id": row["class_id"],
                            "class_name": row["class_name"],
                            "count": row["detection_count"],
                        }
                        for row in class_rows
                    ]
                    return {
                        "persisted_event_count": totals["event_count"],
                        "persisted_detection_count": totals["detection_count"],
                        "by_class": by_class,
                        "scope": "persisted_events",
                    }
                finally:
                    connection.close()
            except (OSError, sqlite3.Error, json.JSONDecodeError) as exc:
                LOGGER.exception("Could not summarize persisted AI detection events")
                raise AIDetectionStorageError("Could not summarize AI detection events.") from exc

    def clear_history(self) -> int:
        """Delete persisted AI detection events only, returning the deleted row count."""
        with self._lock:
            try:
                self._ensure_database()
                connection = self._connect()
                try:
                    connection.execute("BEGIN IMMEDIATE")
                    cursor = connection.execute("DELETE FROM ai_detection_events")
                    deleted_count = cursor.rowcount
                    connection.commit()
                    return deleted_count
                except Exception:
                    connection.rollback()
                    raise
                finally:
                    connection.close()
            except (OSError, sqlite3.Error) as exc:
                LOGGER.exception("Could not clear persisted AI detection events")
                raise AIDetectionStorageError("Could not clear AI detection events.") from exc


class AIDetectionEventWriter:
    """Persist detection events on one worker thread with a bounded queue."""

    def __init__(
        self,
        event_service: AIDetectionEventService,
        max_queue_size: int = DEFAULT_EVENT_QUEUE_SIZE,
    ) -> None:
        if isinstance(max_queue_size, bool) or not isinstance(max_queue_size, int) or max_queue_size <= 0:
            raise ValueError("max_queue_size must be a positive integer.")
        self._event_service = event_service
        self._queue: queue.Queue[Any] = queue.Queue(maxsize=max_queue_size)
        self._condition = threading.Condition()
        self._pending = 0
        self._thread: threading.Thread | None = None
        self._closing = False
        self._closed = False

    def _ensure_worker_locked(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(
                target=self._run,
                name="ai-detection-event-writer",
                daemon=True,
            )
            self._thread.start()

    def enqueue(self, event: dict[str, Any]) -> bool:
        with self._condition:
            if self._closing or self._closed:
                LOGGER.warning("AI detection event writer is closed; dropping event %s", event.get("event_id"))
                return False
            try:
                self._ensure_worker_locked()
            except RuntimeError:
                LOGGER.exception("Could not start AI detection event writer; dropping event %s", event.get("event_id"))
                return False
            try:
                self._queue.put_nowait(dict(event))
            except queue.Full:
                LOGGER.error("AI detection event queue is full; dropping event %s", event.get("event_id"))
                return False
            self._pending += 1
            return True

    def _run(self) -> None:
        while True:
            event = self._queue.get()
            try:
                if event is _STOP_WRITER:
                    return
                self._event_service.store_event(event)
            except Exception:
                LOGGER.exception("Background AI detection event persistence failed")
            finally:
                self._queue.task_done()
                if event is not _STOP_WRITER:
                    with self._condition:
                        self._pending -= 1
                        self._condition.notify_all()

    def flush(self, timeout: float | None = CAMERA_STOP_FLUSH_TIMEOUT_SECONDS) -> bool:
        deadline = None if timeout is None else time.monotonic() + max(0.0, timeout)
        with self._condition:
            while self._pending:
                remaining = None if deadline is None else deadline - time.monotonic()
                if remaining is not None and remaining <= 0:
                    return False
                self._condition.wait(timeout=remaining)
            return True

    def close(self) -> None:
        with self._condition:
            if self._closed:
                return
            self._closing = True
        self.flush(timeout=None)
        with self._condition:
            worker = self._thread
            if worker is not None and worker.is_alive():
                self._queue.put(_STOP_WRITER)
            self._closed = True
        if worker is not None:
            worker.join()


ai_detection_event_service = AIDetectionEventService()


__all__ = [
    "AIDetectionEventService",
    "AIDetectionEventWriter",
    "AIDetectionStorageError",
    "ai_detection_event_service",
]
