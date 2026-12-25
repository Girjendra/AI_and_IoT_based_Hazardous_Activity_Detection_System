from __future__ import annotations

import math
import json
import logging
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import DATABASE_PATH, IOT_SENSOR_STALE_TIMEOUT_SECONDS


UTC = timezone.utc
VALID_SOURCES = {"simulated", "esp32"}
LOGGER = logging.getLogger(__name__)


class SensorStorageError(RuntimeError):
    """Raised when an IoT reading cannot be persisted or retrieved."""


def _utc_timestamp(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be a valid ISO 8601 timestamp.")

    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be a valid ISO 8601 timestamp.") from exc

    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone.")
    return parsed.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _finite_number(value: Any, field_name: str) -> float | int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be a number.")
    if not math.isfinite(value):
        raise ValueError(f"{field_name} must be finite.")
    return value


def _bounded_number(value: Any, field_name: str, minimum: float, maximum: float) -> float | int:
    numeric_value = _finite_number(value, field_name)
    if not minimum <= numeric_value <= maximum:
        raise ValueError(f"{field_name} must be between {minimum:g} and {maximum:g}.")
    return numeric_value


class IoTSensorService:
    """Validate, persist, and retrieve IoT sensor readings."""

    def __init__(
        self,
        stale_timeout_seconds: int = IOT_SENSOR_STALE_TIMEOUT_SECONDS,
        database_path: str | Path | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._stale_timeout_seconds = stale_timeout_seconds
        self.database_path = Path(database_path) if database_path is not None else DATABASE_PATH
        self._database_initialized = False

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.database_path), timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def _initialize_database(self) -> None:
        try:
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
            connection = self._connect()
            try:
                connection.execute("PRAGMA journal_mode = WAL")
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS sensor_readings (
                        reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        device_id TEXT NOT NULL,
                        timestamp TEXT NOT NULL,
                        received_at TEXT NOT NULL,
                        source TEXT NOT NULL CHECK (source IN ('simulated', 'esp32')),
                        mq2_raw_adc INTEGER NOT NULL CHECK (mq2_raw_adc BETWEEN 0 AND 4095),
                        dht22_temperature_c REAL,
                        dht22_humidity_percent REAL,
                        flame_detected INTEGER NOT NULL CHECK (flame_detected IN (0, 1)),
                        flame_raw_digital INTEGER CHECK (
                            flame_raw_digital IS NULL OR flame_raw_digital IN (0, 1)
                        ),
                        reading_json TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_sensor_readings_device_timestamp
                        ON sensor_readings(device_id, timestamp DESC, reading_id DESC);
                    CREATE INDEX IF NOT EXISTS idx_sensor_readings_device_utc_time
                        ON sensor_readings(
                            device_id,
                            substr(timestamp, 1, 19) DESC,
                            CASE WHEN substr(timestamp, 20, 1) = '.'
                                 THEN substr(timestamp, 21, 6)
                                 ELSE '000000' END DESC,
                            reading_id DESC
                        );
                    CREATE INDEX IF NOT EXISTS idx_sensor_readings_utc_time
                        ON sensor_readings(
                            substr(timestamp, 1, 19) DESC,
                            CASE WHEN substr(timestamp, 20, 1) = '.'
                                 THEN substr(timestamp, 21, 6)
                                 ELSE '000000' END DESC,
                            reading_id DESC
                        );
                    CREATE INDEX IF NOT EXISTS idx_sensor_readings_timestamp
                        ON sensor_readings(timestamp DESC, reading_id DESC);
                    CREATE INDEX IF NOT EXISTS idx_sensor_readings_received_at
                        ON sensor_readings(received_at DESC, reading_id DESC);
                    """
                )
            finally:
                connection.close()
            self._database_initialized = True
        except (OSError, sqlite3.Error) as exc:
            LOGGER.exception("Could not initialize IoT sensor readings database at %s", self.database_path)
            raise SensorStorageError("Could not initialize sensor readings storage.") from exc

    def _ensure_database(self) -> None:
        if not self._database_initialized:
            self._initialize_database()

    def _validate_reading(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("Request JSON must be an object.")

        device_id = payload.get("device_id")
        if not isinstance(device_id, str) or not device_id.strip():
            raise ValueError("device_id must be a non-empty string.")
        if len(device_id.strip()) > 64:
            raise ValueError("device_id must not exceed 64 characters.")

        source = payload.get("source")
        if not isinstance(source, str) or source not in VALID_SOURCES:
            raise ValueError("source must be either 'simulated' or 'esp32'.")

        timestamp = _utc_timestamp(payload.get("timestamp"))
        readings = payload.get("readings")
        if not isinstance(readings, dict):
            raise ValueError("readings must be an object.")

        mq2 = readings.get("mq2")
        if not isinstance(mq2, dict) or "raw_adc" not in mq2:
            raise ValueError("readings.mq2.raw_adc is required.")
        raw_adc = mq2["raw_adc"]
        if isinstance(raw_adc, bool) or not isinstance(raw_adc, int):
            raise ValueError("readings.mq2.raw_adc must be an integer.")
        if not 0 <= raw_adc <= 4095:
            raise ValueError("readings.mq2.raw_adc must be between 0 and 4095.")

        dht22 = readings.get("dht22", {})
        if not isinstance(dht22, dict):
            raise ValueError("readings.dht22 must be an object when provided.")
        normalized_dht22: dict[str, float | int] = {}
        if "temperature_c" in dht22:
            normalized_dht22["temperature_c"] = _bounded_number(
                dht22["temperature_c"],
                "readings.dht22.temperature_c",
                -40,
                80,
            )
        if "humidity_percent" in dht22:
            normalized_dht22["humidity_percent"] = _bounded_number(
                dht22["humidity_percent"],
                "readings.dht22.humidity_percent",
                0,
                100,
            )

        flame = readings.get("flame")
        if not isinstance(flame, dict) or "detected" not in flame:
            raise ValueError("readings.flame.detected is required.")
        detected = flame["detected"]
        if not isinstance(detected, bool):
            raise ValueError("readings.flame.detected must be a boolean.")

        raw_digital = flame.get("raw_digital")
        if "raw_digital" in flame:
            if isinstance(raw_digital, bool) or not isinstance(raw_digital, int):
                raise ValueError("readings.flame.raw_digital must be 0 or 1.")
            if raw_digital not in (0, 1):
                raise ValueError("readings.flame.raw_digital must be 0 or 1.")

        normalized_flame = {"detected": detected}
        if raw_digital is not None:
            normalized_flame["raw_digital"] = raw_digital

        return {
            "device_id": device_id.strip(),
            "timestamp": timestamp,
            "source": source,
            "readings": {
                "mq2": {"raw_adc": raw_adc},
                "dht22": normalized_dht22,
                "flame": normalized_flame,
            },
            "received_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        }

    def store_reading(self, payload: Any) -> dict[str, Any]:
        reading = self._validate_reading(payload)
        with self._lock:
            self._ensure_database()
            values = reading["readings"]
            dht22 = values["dht22"]
            flame = values["flame"]
            try:
                connection = self._connect()
                try:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute(
                        """INSERT INTO sensor_readings (
                               device_id, timestamp, received_at, source, mq2_raw_adc,
                               dht22_temperature_c, dht22_humidity_percent,
                               flame_detected, flame_raw_digital, reading_json
                           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            reading["device_id"],
                            reading["timestamp"],
                            reading["received_at"],
                            reading["source"],
                            values["mq2"]["raw_adc"],
                            dht22.get("temperature_c"),
                            dht22.get("humidity_percent"),
                            int(flame["detected"]),
                            flame.get("raw_digital"),
                            json.dumps(reading, ensure_ascii=False, separators=(",", ":")),
                        ),
                    )
                    connection.commit()
                except Exception:
                    connection.rollback()
                    raise
                finally:
                    connection.close()
            except (OSError, sqlite3.Error) as exc:
                LOGGER.exception("Could not persist IoT reading for device %s", reading["device_id"])
                raise SensorStorageError("Could not store sensor reading.") from exc
        return reading

    def latest_readings(self, device_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            try:
                self._ensure_database()
                connection = self._connect()
                try:
                    where_clause = "WHERE device_id = ?" if device_id is not None else ""
                    parameters = (device_id,) if device_id is not None else ()
                    rows = connection.execute(
                        f"""SELECT latest.reading_json
                            FROM (
                                SELECT device_id, MIN(reading_id) AS first_id
                                FROM sensor_readings
                                {where_clause}
                                GROUP BY device_id
                            ) AS per_device
                            JOIN sensor_readings AS latest
                              ON latest.reading_id = (
                                  SELECT candidate.reading_id
                                  FROM sensor_readings AS candidate
                                  WHERE candidate.device_id = per_device.device_id
                                  ORDER BY substr(candidate.timestamp, 1, 19) DESC,
                                           CASE WHEN substr(candidate.timestamp, 20, 1) = '.'
                                                THEN substr(candidate.timestamp, 21, 6)
                                                ELSE '000000' END DESC,
                                           candidate.reading_id DESC
                                  LIMIT 1
                              )
                            ORDER BY per_device.first_id""",
                        parameters,
                    ).fetchall()
                    return [json.loads(row["reading_json"]) for row in rows]
                finally:
                    connection.close()
            except (OSError, sqlite3.Error, json.JSONDecodeError) as exc:
                LOGGER.exception("Could not retrieve latest IoT sensor readings")
                raise SensorStorageError("Could not retrieve sensor readings.") from exc

    def reading_history(
        self,
        device_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        with self._lock:
            try:
                self._ensure_database()
                connection = self._connect()
                try:
                    if device_id is None:
                        rows = connection.execute(
                            """SELECT reading_json FROM sensor_readings
                               ORDER BY substr(timestamp, 1, 19) DESC,
                                        CASE WHEN substr(timestamp, 20, 1) = '.'
                                             THEN substr(timestamp, 21, 6)
                                             ELSE '000000' END DESC,
                                        reading_id DESC
                               LIMIT ?""",
                            (limit,),
                        ).fetchall()
                    else:
                        rows = connection.execute(
                            """SELECT reading_json FROM sensor_readings
                               WHERE device_id = ?
                               ORDER BY substr(timestamp, 1, 19) DESC,
                                        CASE WHEN substr(timestamp, 20, 1) = '.'
                                             THEN substr(timestamp, 21, 6)
                                             ELSE '000000' END DESC,
                                        reading_id DESC
                               LIMIT ?""",
                            (device_id, limit),
                        ).fetchall()
                    return [json.loads(row["reading_json"]) for row in rows]
                finally:
                    connection.close()
            except (OSError, sqlite3.Error, json.JSONDecodeError) as exc:
                LOGGER.exception("Could not retrieve IoT sensor reading history")
                raise SensorStorageError("Could not retrieve sensor reading history.") from exc

    def device_status(self, device_id: str | None = None) -> list[dict[str, Any]]:
        now = datetime.now(UTC)
        readings = self.latest_readings(device_id)
        status = []
        for reading in readings:
            received_at = datetime.fromisoformat(reading["received_at"].replace("Z", "+00:00"))
            age_seconds = max(0.0, (now - received_at).total_seconds())
            values = reading.get("readings", {})
            sensor_history = self._latest_valid_sensor_values(reading["device_id"])
            current = {
                "mq2": isinstance(values.get("mq2"), dict),
                "temperature": isinstance(values.get("dht22"), dict)
                    and "temperature_c" in values["dht22"],
                "humidity": isinstance(values.get("dht22"), dict)
                    and "humidity_percent" in values["dht22"],
                "flame": isinstance(values.get("flame"), dict)
                    and isinstance(values["flame"].get("detected"), bool),
            }
            sensors = {}
            for name, (value, last_valid_at) in sensor_history.items():
                valid_time = datetime.fromisoformat(last_valid_at.replace("Z", "+00:00"))
                valid_age = max(0.0, (now - valid_time).total_seconds())
                if valid_age > self._stale_timeout_seconds:
                    state = "stale"
                elif name == "mq2" and value == 0:
                    state = "error"
                elif not current[name]:
                    state = "unavailable"
                else:
                    state = "available"
                sensors[name] = {
                    "state": state,
                    "value": value,
                    "last_valid_at": last_valid_at,
                    "current_reading_available": current[name],
                    "message": (
                        "MQ-2 ADC is at zero; inspect its signal and power path. "
                        "This reading alone does not confirm physical disconnection."
                        if name == "mq2" and value == 0 else None
                    ),
                }
            for name in ("mq2", "temperature", "humidity", "flame"):
                if name not in sensors:
                    sensors[name] = {
                        "state": "unavailable",
                        "value": None,
                        "last_valid_at": None,
                        "current_reading_available": False,
                        "message": None,
                    }
            status.append(
                {
                    "device_id": reading["device_id"],
                    "source": reading["source"],
                    "last_seen": reading["received_at"],
                    "online": age_seconds <= self._stale_timeout_seconds,
                    "latest_reading": reading,
                    "sensors": sensors,
                }
            )
        return status

    def _latest_valid_sensor_values(self, device_id: str) -> dict[str, tuple[Any, str]]:
        """Return each sensor field's most recent persisted non-null value and receive time."""
        self._ensure_database()
        columns = {
            "mq2": "mq2_raw_adc",
            "temperature": "dht22_temperature_c",
            "humidity": "dht22_humidity_percent",
            "flame": "flame_detected",
        }
        found: dict[str, tuple[Any, str]] = {}
        try:
            connection = self._connect()
            try:
                for name, column in columns.items():
                    row = connection.execute(
                        f"""SELECT {column} AS sensor_value, received_at
                            FROM sensor_readings
                            WHERE device_id = ? AND {column} IS NOT NULL
                            ORDER BY substr(timestamp, 1, 19) DESC,
                                     CASE WHEN substr(timestamp, 20, 1) = '.'
                                          THEN substr(timestamp, 21, 6)
                                          ELSE '000000' END DESC,
                                     reading_id DESC
                            LIMIT 1""",
                        (device_id,),
                    ).fetchone()
                    if row is not None:
                        value = bool(row["sensor_value"]) if name == "flame" else row["sensor_value"]
                        found[name] = (value, row["received_at"])
                return found
            finally:
                connection.close()
        except (OSError, sqlite3.Error) as exc:
            LOGGER.exception("Could not retrieve sensor-specific status for device %s", device_id)
            raise SensorStorageError("Could not retrieve sensor status.") from exc


iot_sensor_service = IoTSensorService(IOT_SENSOR_STALE_TIMEOUT_SECONDS)
