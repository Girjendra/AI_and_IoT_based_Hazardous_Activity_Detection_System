from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Iterable

from ..config import IOT_SENSOR_STALE_TIMEOUT_SECONDS
from .rules import (
    AI_CLASS_RULES,
    CORRELATION_WINDOW_SECONDS,
    HUMIDITY_NORMAL_MAX,
    HUMIDITY_NORMAL_MIN,
    MIN_AI_CONFIDENCE,
    MQ2_CRITICAL_MAX,
    MQ2_NORMAL_MAX,
    MQ2_WARNING_MAX,
    SEVERITY_CRITICAL,
    SEVERITY_NORMAL,
    SEVERITY_RANK,
    SEVERITY_WARNING,
    TEMPERATURE_NORMAL_MAX,
    TEMPERATURE_WARNING_MAX,
)


UTC = timezone.utc


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be an ISO 8601 timestamp.")
    try:
        timestamp = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be an ISO 8601 timestamp.") from exc
    if timestamp.tzinfo is None:
        raise ValueError("timestamp must include a timezone.")
    return timestamp.astimezone(UTC)


def _utc_iso(timestamp: datetime) -> str:
    return timestamp.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _finite_number(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
    )


class DecisionEngine:
    """Evaluate supplied recent AI and IoT events without performing inference."""

    def __init__(
        self,
        *,
        min_ai_confidence: float = MIN_AI_CONFIDENCE,
        correlation_window_seconds: int = CORRELATION_WINDOW_SECONDS,
    ) -> None:
        if not math.isfinite(min_ai_confidence) or not 0.0 <= min_ai_confidence <= 1.0:
            raise ValueError("min_ai_confidence must be between 0.0 and 1.0.")
        if correlation_window_seconds < 0:
            raise ValueError("correlation_window_seconds must not be negative.")
        self.min_ai_confidence = min_ai_confidence
        self.correlation_window_seconds = correlation_window_seconds

    def evaluate(
        self,
        ai_events: Iterable[dict[str, Any]] | None = None,
        sensor_readings: Iterable[dict[str, Any]] | None = None,
        evaluation_timestamp: str | datetime | None = None,
    ) -> dict[str, Any]:
        evaluation_time = self._evaluation_time(evaluation_timestamp)
        hazards: list[dict[str, Any]] = []
        reasons: list[str] = []
        validation_issues: list[str] = []

        ai_event_list = list(ai_events or ())
        sensor_reading_list = list(sensor_readings or ())
        recent_ai_events = self._recent_events(
            ai_event_list,
            evaluation_time,
            "AI event",
            validation_issues,
        )
        recent_sensor_readings = self._recent_events(
            sensor_reading_list,
            evaluation_time,
            "IoT reading",
            validation_issues,
        )

        for event, event_time in recent_ai_events:
            self._evaluate_ai_event(event, event_time, hazards, reasons, validation_issues)

        sensor_status = self._sensor_status(
            sensor_reading_list,
            recent_sensor_readings,
            evaluation_time,
            validation_issues,
        )
        for reading, reading_time in recent_sensor_readings:
            self._evaluate_sensor_reading(reading, reading_time, hazards, reasons, validation_issues)

        overall_severity = self._overall_severity(hazards)
        primary_hazard = self._primary_hazard(hazards)
        return {
            "evaluation_timestamp": _utc_iso(evaluation_time),
            "overall_severity": overall_severity,
            "hazard_active": overall_severity != SEVERITY_NORMAL,
            "detected_hazards": hazards,
            "hazard_category": primary_hazard.get("hazard_category") if primary_hazard else None,
            "source": primary_hazard.get("source") if primary_hazard else None,
            "source_id": primary_hazard.get("source_id") if primary_hazard else None,
            "measured_value": primary_hazard.get("measured_value") if primary_hazard else None,
            "threshold": primary_hazard.get("threshold") if primary_hazard else None,
            "confidence": primary_hazard.get("confidence") if primary_hazard else None,
            "event_timestamps": self._event_timestamps(
                recent_ai_events,
                recent_sensor_readings,
            ),
            "reasons": reasons,
            "sensor_status": sensor_status,
            "validation_issues": validation_issues,
        }

    def _evaluation_time(self, value: str | datetime | None) -> datetime:
        if value is None:
            return datetime.now(UTC)
        if isinstance(value, datetime):
            if value.tzinfo is None:
                raise ValueError("evaluation_timestamp must include a timezone.")
            return value.astimezone(UTC)
        return _parse_timestamp(value)

    def _recent_events(
        self,
        events: Iterable[dict[str, Any]],
        evaluation_time: datetime,
        label: str,
        validation_issues: list[str],
    ) -> list[tuple[dict[str, Any], datetime]]:
        recent: list[tuple[dict[str, Any], datetime]] = []
        for index, event in enumerate(events):
            if not isinstance(event, dict):
                validation_issues.append(f"{label} {index} is not an object.")
                continue
            try:
                event_time = _parse_timestamp(event.get("timestamp"))
            except ValueError as exc:
                validation_issues.append(f"{label} {index} ignored: {exc}")
                continue
            age_seconds = (evaluation_time - event_time).total_seconds()
            if 0 <= age_seconds <= self.correlation_window_seconds:
                recent.append((event, event_time))
        return recent

    def _evaluate_ai_event(
        self,
        event: dict[str, Any],
        event_time: datetime,
        hazards: list[dict[str, Any]],
        reasons: list[str],
        validation_issues: list[str],
    ) -> None:
        if event.get("source") != "live_camera":
            return
        detections = event.get("detections")
        if not isinstance(detections, list):
            validation_issues.append("Live camera event ignored: detections must be a list.")
            return
        for index, detection in enumerate(detections):
            if not isinstance(detection, dict):
                validation_issues.append(f"AI detection {index} ignored: expected an object.")
                continue
            class_id = detection.get("class_id")
            class_name = detection.get("class_name")
            rule = AI_CLASS_RULES.get(class_id)
            if rule is None or class_name != rule["class_name"]:
                validation_issues.append(f"AI detection {index} ignored: unknown class mapping.")
                continue
            confidence = detection.get("confidence")
            if not _finite_number(confidence) or not 0.0 <= confidence <= 1.0:
                validation_issues.append(f"AI detection {index} ignored: invalid confidence.")
                continue
            if confidence < self.min_ai_confidence:
                continue
            if rule["severity"] == SEVERITY_NORMAL:
                reasons.append(
                    f"{class_name} detected by live camera; informational only."
                )
                continue
            self._append_hazard(
                hazards,
                hazard_name=class_name,
                category=rule["category"],
                severity=rule["severity"],
                source="live_camera",
                source_id=event.get("source_id") or event.get("camera_index"),
                measured_value=confidence,
                threshold=f"confidence >= {self.min_ai_confidence:.2f}",
                confidence=confidence,
                event_time=event_time,
                reason=f"{class_name} detected with {confidence:.1%} confidence.",
            )
            reasons.append(hazards[-1]["reason"])

    def _evaluate_sensor_reading(
        self,
        reading: dict[str, Any],
        reading_time: datetime,
        hazards: list[dict[str, Any]],
        reasons: list[str],
        validation_issues: list[str],
    ) -> None:
        values = reading.get("readings")
        if not isinstance(values, dict):
            validation_issues.append("IoT reading ignored: readings must be an object.")
            return
        source = reading.get("source", "iot_sensor")
        source_id = reading.get("device_id")

        mq2 = values.get("mq2", {})
        raw_adc = mq2.get("raw_adc") if isinstance(mq2, dict) else None
        if _finite_number(raw_adc) and isinstance(raw_adc, int) and 0 <= raw_adc <= MQ2_CRITICAL_MAX:
            if raw_adc <= MQ2_NORMAL_MAX:
                severity = SEVERITY_NORMAL
            elif raw_adc <= MQ2_WARNING_MAX:
                severity = SEVERITY_WARNING
            else:
                severity = SEVERITY_CRITICAL
            if severity != SEVERITY_NORMAL:
                self._append_hazard(
                    hazards, "MQ-2 gas level", "gas", severity, source, source_id,
                    raw_adc, "0-1599 NORMAL; 1600-2999 WARNING; 3000-4095 CRITICAL",
                    None, reading_time, f"MQ-2 raw ADC value is {raw_adc}.",
                )
                reasons.append(hazards[-1]["reason"])
        else:
            validation_issues.append("MQ-2 reading unavailable or invalid.")

        dht22 = values.get("dht22")
        if dht22 is not None and not isinstance(dht22, dict):
            validation_issues.append("DHT22 reading ignored: expected an object.")
        elif isinstance(dht22, dict):
            if "temperature_c" in dht22:
                temperature = dht22["temperature_c"]
                if _finite_number(temperature) and -40 <= temperature <= 80:
                    severity = (
                        SEVERITY_NORMAL if temperature < TEMPERATURE_NORMAL_MAX
                        else SEVERITY_WARNING if temperature < TEMPERATURE_WARNING_MAX
                        else SEVERITY_CRITICAL
                    )
                    if severity != SEVERITY_NORMAL:
                        self._append_hazard(
                            hazards, "Temperature", "temperature", severity, source, source_id,
                            temperature, "below 40 C NORMAL; 40-49.99 C WARNING; 50 C or higher CRITICAL",
                            None, reading_time, f"Temperature is {temperature} C.",
                        )
                        reasons.append(hazards[-1]["reason"])
                else:
                    validation_issues.append("DHT22 temperature is unavailable or invalid.")

            if "humidity_percent" in dht22:
                humidity = dht22["humidity_percent"]
                if _finite_number(humidity) and 0 <= humidity <= 100:
                    if humidity < HUMIDITY_NORMAL_MIN or humidity > HUMIDITY_NORMAL_MAX:
                        self._append_hazard(
                            hazards, "Humidity", "humidity", SEVERITY_WARNING, source, source_id,
                            humidity, "30-70% NORMAL; outside that range WARNING",
                            None, reading_time, f"Humidity is {humidity}%.",
                        )
                        reasons.append(hazards[-1]["reason"])
                else:
                    validation_issues.append("DHT22 humidity is unavailable or invalid.")

        flame = values.get("flame", {})
        detected = flame.get("detected") if isinstance(flame, dict) else None
        if isinstance(detected, bool):
            if detected:
                self._append_hazard(
                    hazards, "Flame detected", "flame", SEVERITY_CRITICAL, source, source_id,
                    detected, "detected=true means CRITICAL",
                    None, reading_time, "Flame sensor reports a detected flame.",
                )
                reasons.append(hazards[-1]["reason"])
        else:
            validation_issues.append("Flame reading unavailable or invalid.")

    def _sensor_status(
        self,
        all_readings: Iterable[dict[str, Any]],
        recent_readings: list[tuple[dict[str, Any], datetime]],
        evaluation_time: datetime,
        validation_issues: list[str],
    ) -> list[dict[str, str]]:
        statuses: list[dict[str, str]] = []
        latest_readings: dict[Any, tuple[dict[str, Any], datetime]] = {}
        device_order: list[Any] = []
        for reading in all_readings:
            device_id = reading.get("device_id") if isinstance(reading, dict) else None
            if device_id not in latest_readings and device_id not in device_order:
                device_order.append(device_id)
            if not isinstance(reading, dict):
                continue
            try:
                reading_time = _parse_timestamp(reading.get("timestamp"))
            except ValueError:
                continue
            latest = latest_readings.get(device_id)
            if latest is None or reading_time > latest[1]:
                latest_readings[device_id] = (reading, reading_time)

        for device_id in device_order:
            latest = latest_readings.get(device_id)
            latest_reading = latest[0] if latest else None
            latest_time = latest[1] if latest else None
            age = (
                (evaluation_time - latest_time).total_seconds()
                if latest_time is not None
                else None
            )
            in_correlation_window = (
                age is not None
                and 0 <= age <= self.correlation_window_seconds
            )
            values = latest_reading.get("readings") if latest_reading else None
            complete, availability_reason = self._validate_sensor_fields(values)
            if in_correlation_window and complete:
                statuses.append({
                    "device_id": str(device_id),
                    "status": "available",
                    "available_fields": self._available_sensor_fields(values),
                })
            elif in_correlation_window:
                statuses.append({
                    "device_id": str(device_id),
                    "status": "unavailable",
                    "reason": availability_reason,
                })
            else:
                state = (
                    "stale"
                    if age is not None and age > IOT_SENSOR_STALE_TIMEOUT_SECONDS
                    else "unavailable"
                )
                statuses.append({
                    "device_id": str(device_id),
                    "status": state,
                    "reason": (
                        "No valid sensor reading within the sensor stale timeout."
                        if state == "unavailable"
                        else "The latest sensor reading exceeded the stale timeout."
                    ),
                })
        if not statuses:
            statuses.append({
                "device_id": "unknown",
                "status": "unavailable",
                "reason": "No IoT sensor readings were supplied.",
            })
        return statuses

    @staticmethod
    def _validate_sensor_fields(values: Any) -> tuple[bool, str]:
        if not isinstance(values, dict):
            return False, "The sensor reading is missing the readings object."

        missing_or_invalid: list[str] = []
        mq2 = values.get("mq2")
        raw_adc = mq2.get("raw_adc") if isinstance(mq2, dict) else None
        if (
            isinstance(raw_adc, bool)
            or not isinstance(raw_adc, int)
            or not 0 <= raw_adc <= 4095
        ):
            missing_or_invalid.append("MQ-2 raw_adc")

        dht22 = values.get("dht22")
        if dht22 is not None and not isinstance(dht22, dict):
            missing_or_invalid.append("DHT22 object")
        elif isinstance(dht22, dict):
            if "temperature_c" in dht22:
                temperature = dht22["temperature_c"]
                if not _finite_number(temperature) or not -40 <= temperature <= 80:
                    missing_or_invalid.append("DHT22 temperature_c")
            if "humidity_percent" in dht22:
                humidity = dht22["humidity_percent"]
                if not _finite_number(humidity) or not 0 <= humidity <= 100:
                    missing_or_invalid.append("DHT22 humidity_percent")

        flame = values.get("flame")
        detected = flame.get("detected") if isinstance(flame, dict) else None
        if not isinstance(detected, bool):
            missing_or_invalid.append("flame detected")

        if missing_or_invalid:
            return (
                False,
                "The recent sensor reading is missing or invalid: "
                + ", ".join(missing_or_invalid)
                + ".",
            )
        return True, ""

    @staticmethod
    def _available_sensor_fields(values: dict[str, Any]) -> list[str]:
        available: list[str] = []
        mq2 = values.get("mq2")
        raw_adc = mq2.get("raw_adc") if isinstance(mq2, dict) else None
        if (
            isinstance(raw_adc, int)
            and not isinstance(raw_adc, bool)
            and 0 <= raw_adc <= MQ2_CRITICAL_MAX
        ):
            available.append("mq2.raw_adc")

        dht22 = values.get("dht22")
        if isinstance(dht22, dict):
            temperature = dht22.get("temperature_c")
            if _finite_number(temperature) and -40 <= temperature <= 80:
                available.append("dht22.temperature_c")
            humidity = dht22.get("humidity_percent")
            if _finite_number(humidity) and 0 <= humidity <= 100:
                available.append("dht22.humidity_percent")

        flame = values.get("flame")
        if isinstance(flame, dict) and isinstance(flame.get("detected"), bool):
            available.append("flame.detected")
        return available

    @staticmethod
    def _event_timestamps(
        ai_events: list[tuple[dict[str, Any], datetime]],
        sensor_readings: list[tuple[dict[str, Any], datetime]],
    ) -> list[str]:
        timestamps = {
            _utc_iso(event_time)
            for _, event_time in [*ai_events, *sensor_readings]
        }
        return sorted(timestamps)

    @staticmethod
    def _append_hazard(
        hazards: list[dict[str, Any]],
        hazard_name: str,
        category: str,
        severity: str,
        source: str,
        source_id: Any,
        measured_value: Any,
        threshold: str,
        confidence: float | None,
        event_time: datetime,
        reason: str,
    ) -> None:
        hazards.append(
            {
                "hazard": hazard_name,
                "hazard_category": category,
                "severity": severity,
                "source": source,
                "source_id": source_id,
                "measured_value": measured_value,
                "threshold": threshold,
                "confidence": confidence,
                "event_timestamp": _utc_iso(event_time),
                "reason": reason,
            }
        )

    @staticmethod
    def _overall_severity(hazards: list[dict[str, Any]]) -> str:
        return max(
            (hazard["severity"] for hazard in hazards),
            key=lambda severity: SEVERITY_RANK[severity],
            default=SEVERITY_NORMAL,
        )

    @staticmethod
    def _primary_hazard(hazards: list[dict[str, Any]]) -> dict[str, Any] | None:
        if not hazards:
            return None
        return max(hazards, key=lambda hazard: SEVERITY_RANK[hazard["severity"]])


__all__ = ["DecisionEngine"]
