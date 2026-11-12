from __future__ import annotations

import math
import threading
from datetime import datetime, timezone
from typing import Any

from .config import IOT_SENSOR_STALE_TIMEOUT_SECONDS


UTC = timezone.utc
VALID_SOURCES = {"simulated", "esp32"}


def _utc_timestamp(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be a valid ISO 8601 timestamp.")

    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be a valid ISO 8601 timestamp.") from exc

    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone.")
    return parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")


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
    """Validate and retain the latest sensor reading for each device."""

    def __init__(self, stale_timeout_seconds: int = 30) -> None:
        self._lock = threading.Lock()
        self._readings: dict[str, dict[str, Any]] = {}
        self._stale_timeout_seconds = stale_timeout_seconds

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

        dht22 = readings.get("dht22")
        if (
            not isinstance(dht22, dict)
            or "temperature_c" not in dht22
            or "humidity_percent" not in dht22
        ):
            raise ValueError(
                "readings.dht22.temperature_c and humidity_percent are required."
            )
        temperature_c = _bounded_number(
            dht22["temperature_c"],
            "readings.dht22.temperature_c",
            -40,
            80,
        )
        humidity_percent = _bounded_number(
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
                "dht22": {
                    "temperature_c": temperature_c,
                    "humidity_percent": humidity_percent,
                },
                "flame": normalized_flame,
            },
            "received_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        }

    def store_reading(self, payload: Any) -> dict[str, Any]:
        reading = self._validate_reading(payload)
        with self._lock:
            self._readings[reading["device_id"]] = reading
        return reading

    def latest_readings(self, device_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if device_id is None:
                return list(self._readings.values())
            reading = self._readings.get(device_id)
            return [] if reading is None else [reading]

    def device_status(self, device_id: str | None = None) -> list[dict[str, Any]]:
        now = datetime.now(UTC)
        readings = self.latest_readings(device_id)
        status = []
        for reading in readings:
            received_at = datetime.fromisoformat(reading["received_at"].replace("Z", "+00:00"))
            age_seconds = max(0.0, (now - received_at).total_seconds())
            status.append(
                {
                    "device_id": reading["device_id"],
                    "source": reading["source"],
                    "last_seen": reading["received_at"],
                    "online": age_seconds <= self._stale_timeout_seconds,
                    "latest_reading": reading,
                }
            )
        return status


iot_sensor_service = IoTSensorService(IOT_SENSOR_STALE_TIMEOUT_SECONDS)
