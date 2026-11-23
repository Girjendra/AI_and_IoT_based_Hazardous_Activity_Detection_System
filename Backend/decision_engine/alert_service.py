from __future__ import annotations

import copy
import json
import logging
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


UTC = timezone.utc
ACTIVE_STATUS = "active"
RESOLVED_STATUS = "resolved"
SENSOR_SOURCES = {"simulated", "esp32", "iot_sensor"}
DEFAULT_DATABASE_PATH = Path(__file__).resolve().parents[1] / "data" / "industrial_safety.db"
LOGGER = logging.getLogger(__name__)

_JSON_FIELDS = (
    "hazard",
    "hazard_category",
    "source",
    "source_id",
    "device_id",
    "measured_value",
    "threshold",
    "confidence",
    "event_timestamp",
    "reason",
    "evidence_history",
)
_ALERT_COLUMNS = (
    "alert_id",
    "identity_key",
    "hazard_json",
    "hazard_category_json",
    "severity",
    "source_json",
    "source_id_json",
    "device_id_json",
    "measured_value_json",
    "threshold_json",
    "confidence_json",
    "event_timestamp_json",
    "reason_json",
    "created_at",
    "updated_at",
    "last_seen_at",
    "occurrence_count",
    "status",
    "resolved_at",
    "evidence_history_json",
)
_UPDATE_COLUMNS = _ALERT_COLUMNS[1:]


def _utc_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return _utc_iso()
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return _utc_iso()
    if parsed.tzinfo is None:
        return _utc_iso()
    return parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _identity_value(value: Any) -> Any:
    try:
        hash(value)
    except TypeError:
        return repr(value)
    return value


def _json_dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=repr)


class AlertService:
    """Persist decision-engine alert lifecycle records in a local SQLite file.

    ``source_health`` must explicitly identify healthy AI coverage, for example
    ``{"ai": [{"source_id": "camera-0", "status": "available"}]}``. IoT
    resolution uses the evaluation's available ``sensor_status`` entries.
    Resolved alerts remain in history, and a reappearing hazard receives a new
    alert ID.
    """

    def __init__(self, database_path: str | Path | None = None) -> None:
        self.database_path = Path(database_path) if database_path is not None else DEFAULT_DATABASE_PATH
        self._lock = threading.RLock()
        self._initialize_database()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.database_path), timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize_database(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = self._connect()
        try:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS alerts (
                    alert_id TEXT PRIMARY KEY,
                    identity_key TEXT NOT NULL,
                    hazard_json TEXT NOT NULL,
                    hazard_category_json TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    source_json TEXT NOT NULL,
                    source_id_json TEXT NOT NULL,
                    device_id_json TEXT NOT NULL,
                    measured_value_json TEXT NOT NULL,
                    threshold_json TEXT NOT NULL,
                    confidence_json TEXT NOT NULL,
                    event_timestamp_json TEXT NOT NULL,
                    reason_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    occurrence_count INTEGER NOT NULL CHECK (occurrence_count > 0),
                    status TEXT NOT NULL CHECK (status IN ('active', 'resolved')),
                    resolved_at TEXT,
                    evidence_history_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_alerts_status
                    ON alerts(status);
                CREATE INDEX IF NOT EXISTS idx_alerts_identity_status
                    ON alerts(identity_key, status);
                CREATE INDEX IF NOT EXISTS idx_alerts_severity_status
                    ON alerts(severity, status);
                """
            )
        finally:
            connection.close()

    def process_evaluation(
        self,
        evaluation: dict[str, Any],
        source_health: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Create/update hazards and safely resolve explicitly covered alerts."""
        if not isinstance(evaluation, dict):
            raise ValueError("evaluation must be an object.")
        if source_health is not None and not isinstance(source_health, dict):
            raise ValueError("source_health must be an object.")

        with self._lock, self._transaction() as connection:
            changed: list[dict[str, Any]] = []
            seen_identities: set[str] = set()
            for hazard in evaluation.get("detected_hazards", []):
                if not isinstance(hazard, dict):
                    continue
                if hazard.get("severity") not in {"WARNING", "CRITICAL"}:
                    continue
                identity_key = self._identity_key(hazard)
                seen_identities.add(identity_key)
                row = connection.execute(
                    """SELECT * FROM alerts
                       WHERE identity_key = ? AND status = ?
                       ORDER BY rowid LIMIT 1""",
                    (identity_key, ACTIVE_STATUS),
                ).fetchone()
                if row is None:
                    alert = self._create_alert(hazard)
                else:
                    alert = self._update_alert(self._row_to_alert(row), hazard)
                self._save_alert(connection, alert, identity_key)
                changed.append(copy.deepcopy(alert))

            active_rows = connection.execute(
                "SELECT * FROM alerts WHERE status = ? ORDER BY rowid",
                (ACTIVE_STATUS,),
            ).fetchall()
            for row in active_rows:
                alert = self._row_to_alert(row)
                if (
                    self._can_resolve(alert, evaluation, source_health)
                    and row["identity_key"] not in seen_identities
                ):
                    self._resolve_alert(alert)
                    self._save_alert(connection, alert, row["identity_key"])
                    changed.append(copy.deepcopy(alert))
            return changed

    def get_alerts(
        self,
        status: str | None = None,
        severity: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        parameters: list[str] = []
        if status is not None:
            clauses.append("status = ?")
            parameters.append(status)
        if severity is not None:
            clauses.append("severity = ?")
            parameters.append(severity)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            connection = self._connect()
            try:
                rows = connection.execute(
                    f"SELECT * FROM alerts {where} ORDER BY rowid",
                    parameters,
                ).fetchall()
                return [self._row_to_alert(row) for row in rows]
            finally:
                connection.close()

    def get_alert(self, alert_id: str) -> dict[str, Any] | None:
        with self._lock:
            connection = self._connect()
            try:
                row = connection.execute(
                    "SELECT * FROM alerts WHERE alert_id = ?",
                    (alert_id,),
                ).fetchone()
                return self._row_to_alert(row) if row is not None else None
            finally:
                connection.close()

    def get_active_alerts(self) -> list[dict[str, Any]]:
        return self.get_alerts(status=ACTIVE_STATUS)

    def get_alert_summary(self) -> dict[str, Any]:
        with self._lock:
            connection = self._connect()
            try:
                rows = connection.execute(
                    "SELECT status, severity, COUNT(*) AS count FROM alerts GROUP BY status, severity"
                ).fetchall()
            finally:
                connection.close()
        by_status = {ACTIVE_STATUS: 0, RESOLVED_STATUS: 0}
        by_severity = {severity: 0 for severity in ("NORMAL", "WARNING", "CRITICAL")}
        for row in rows:
            by_status[row["status"]] = by_status.get(row["status"], 0) + row["count"]
            by_severity[row["severity"]] = by_severity.get(row["severity"], 0) + row["count"]
        return {
            "total": sum(by_status.values()),
            "active": by_status[ACTIVE_STATUS],
            "resolved": by_status[RESOLVED_STATUS],
            "by_severity": by_severity,
        }

    def delete_alert(self, alert_id: str) -> bool:
        with self._lock, self._transaction() as connection:
            cursor = connection.execute("DELETE FROM alerts WHERE alert_id = ?", (alert_id,))
            return cursor.rowcount > 0

    def delete_resolved_alerts(self) -> int:
        with self._lock:
            with self._transaction() as connection:
                cursor = connection.execute(
                    "DELETE FROM alerts WHERE status = ?",
                    (RESOLVED_STATUS,),
                )
                deleted = cursor.rowcount
            if deleted:
                self._reclaim_storage()
            return deleted

    def delete_all_alerts(self) -> int:
        with self._lock:
            with self._transaction() as connection:
                cursor = connection.execute("DELETE FROM alerts")
                deleted = cursor.rowcount
            if deleted:
                self._reclaim_storage()
            return deleted

    def _reclaim_storage(self) -> None:
        """Compact pages after bulk deletion without vacuuming per-record deletes.

        Checkpointing first keeps obsolete WAL frames from inflating apparent
        storage use. If another connection is reading the WAL, SQLite reports
        a busy checkpoint and compaction is skipped safely; the next bulk clear
        can reclaim the pages later.
        """
        connection = self._connect()
        try:
            # Compaction is best-effort maintenance; do not hold a deletion
            # request for the normal transaction timeout while readers finish.
            connection.execute("PRAGMA busy_timeout = 0")
            checkpoint = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            if checkpoint is not None and checkpoint[0]:
                LOGGER.info("Skipped SQLite compaction because the WAL is busy.")
                return

            free_pages = connection.execute("PRAGMA freelist_count").fetchone()[0]
            if not free_pages:
                return

            connection.execute("VACUUM")
            checkpoint = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            if checkpoint is not None and checkpoint[0]:
                LOGGER.info("SQLite database compacted; WAL truncation is waiting for readers.")
        except sqlite3.OperationalError:
            # Deletion has already committed. A concurrent reader/writer can
            # delay compaction, but must not turn a successful delete into an
            # API failure or compromise the committed database state.
            LOGGER.info("SQLite storage compaction was deferred.", exc_info=True)
        finally:
            connection.close()

    def _identity(self, hazard: dict[str, Any]) -> tuple[Any, ...]:
        return (
            _identity_value(hazard.get("hazard")),
            _identity_value(hazard.get("hazard_category")),
            _identity_value(hazard.get("source")),
            _identity_value(hazard.get("source_id")),
        )

    def _identity_key(self, hazard: dict[str, Any]) -> str:
        return _json_dump(self._identity(hazard))

    def _row_to_alert(self, row: sqlite3.Row) -> dict[str, Any]:
        alert = {
            "alert_id": row["alert_id"],
            "severity": row["severity"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "last_seen_at": row["last_seen_at"],
            "occurrence_count": row["occurrence_count"],
            "status": row["status"],
            "resolved_at": row["resolved_at"],
        }
        for field in _JSON_FIELDS:
            alert[field] = json.loads(row[f"{field}_json"])
        return alert

    def _save_alert(
        self,
        connection: sqlite3.Connection,
        alert: dict[str, Any],
        identity_key: str,
    ) -> None:
        values: dict[str, Any] = {
            "alert_id": alert["alert_id"],
            "identity_key": identity_key,
            "severity": alert["severity"],
            "created_at": alert["created_at"],
            "updated_at": alert["updated_at"],
            "last_seen_at": alert["last_seen_at"],
            "occurrence_count": alert["occurrence_count"],
            "status": alert["status"],
            "resolved_at": alert["resolved_at"],
        }
        for field in _JSON_FIELDS:
            values[f"{field}_json"] = _json_dump(alert[field])
        placeholders = ", ".join("?" for _ in _ALERT_COLUMNS)
        updates = ", ".join(f"{column} = excluded.{column}" for column in _UPDATE_COLUMNS)
        connection.execute(
            f"INSERT INTO alerts ({', '.join(_ALERT_COLUMNS)}) VALUES ({placeholders}) "
            f"ON CONFLICT(alert_id) DO UPDATE SET {updates}",
            tuple(values[column] for column in _ALERT_COLUMNS),
        )

    @staticmethod
    def _create_alert(hazard: dict[str, Any]) -> dict[str, Any]:
        now = _utc_iso()
        return {
            "alert_id": str(uuid.uuid4()),
            "hazard": hazard.get("hazard"),
            "hazard_category": hazard.get("hazard_category"),
            "severity": hazard["severity"],
            "source": hazard.get("source"),
            "source_id": hazard.get("source_id"),
            "device_id": hazard.get("source_id") if hazard.get("source") in SENSOR_SOURCES else None,
            "measured_value": hazard.get("measured_value"),
            "threshold": hazard.get("threshold"),
            "confidence": hazard.get("confidence"),
            "event_timestamp": hazard.get("event_timestamp"),
            "reason": hazard.get("reason"),
            "created_at": now,
            "updated_at": now,
            "last_seen_at": now,
            "occurrence_count": 1,
            "status": ACTIVE_STATUS,
            "resolved_at": None,
            "evidence_history": [AlertService._evidence(hazard)],
        }

    @staticmethod
    def _update_alert(alert: dict[str, Any], hazard: dict[str, Any]) -> dict[str, Any]:
        now = _utc_iso()
        alert.update({
            "severity": hazard["severity"],
            "measured_value": hazard.get("measured_value"),
            "threshold": hazard.get("threshold"),
            "confidence": hazard.get("confidence"),
            "event_timestamp": hazard.get("event_timestamp"),
            "reason": hazard.get("reason"),
            "updated_at": now,
            "last_seen_at": now,
            "occurrence_count": alert["occurrence_count"] + 1,
        })
        alert.setdefault("evidence_history", []).append(AlertService._evidence(hazard))
        return alert

    @staticmethod
    def _resolve_alert(alert: dict[str, Any]) -> None:
        alert["status"] = RESOLVED_STATUS
        alert["resolved_at"] = _utc_iso()
        alert["updated_at"] = alert["resolved_at"]

    @staticmethod
    def _evidence(hazard: dict[str, Any]) -> dict[str, Any]:
        return {
            "severity": hazard.get("severity"),
            "measured_value": hazard.get("measured_value"),
            "threshold": hazard.get("threshold"),
            "confidence": hazard.get("confidence"),
            "event_timestamp": hazard.get("event_timestamp"),
            "reason": hazard.get("reason"),
        }

    def _can_resolve(
        self,
        alert: dict[str, Any],
        evaluation: dict[str, Any],
        source_health: dict[str, Any] | None,
    ) -> bool:
        source = alert["source"]
        source_id = alert["source_id"]
        if source in SENSOR_SOURCES:
            matching_status = next((
                status
                for status in evaluation.get("sensor_status", [])
                if isinstance(status, dict)
                and status.get("device_id") == source_id
                and status.get("status") == "available"
            ), None)
            if matching_status is None:
                return False

            required_field = {
                "temperature": "dht22.temperature_c",
                "humidity": "dht22.humidity_percent",
            }.get(alert.get("hazard_category"))
            if required_field is not None:
                available_fields = matching_status.get("available_fields")
                return (
                    isinstance(available_fields, list)
                    and required_field in available_fields
                )
            return True
        if source == "live_camera":
            return self._explicitly_healthy(source_health, "ai", source_id)
        return self._explicitly_healthy(source_health, "other", source_id)

    @staticmethod
    def _explicitly_healthy(
        source_health: dict[str, Any] | None,
        source_type: str,
        source_id: Any,
    ) -> bool:
        if not isinstance(source_health, dict):
            return False
        entries = source_health.get(source_type)
        if not isinstance(entries, list):
            return False
        return any(
            isinstance(entry, dict)
            and entry.get("source_id") == source_id
            and entry.get("status") == "available"
            for entry in entries
        )


alert_service = AlertService()


__all__ = ["AlertService", "alert_service"]
