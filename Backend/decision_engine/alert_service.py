from __future__ import annotations

import copy
import threading
import uuid
from datetime import datetime, timezone
from typing import Any


UTC = timezone.utc
ACTIVE_STATUS = "active"
RESOLVED_STATUS = "resolved"
SENSOR_SOURCES = {"simulated", "esp32", "iot_sensor"}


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


class AlertService:
    """Manage in-memory alert lifecycle from Decision Engine evaluations.

    ``source_health`` is optional and must explicitly identify healthy AI
    coverage, for example ``{"ai": [{"source_id": "camera-0",
    "status": "available"}]}``. IoT resolution uses the evaluation's
    ``sensor_status`` entries and only resolves sensors marked available.
    Alerts are retained after resolution, and a reappearing hazard receives a
    new alert ID.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._alerts: dict[str, dict[str, Any]] = {}
        self._active_by_identity: dict[tuple[Any, ...], str] = {}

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

        with self._lock:
            changed: list[dict[str, Any]] = []
            seen_identities: set[tuple[Any, ...]] = set()
            for hazard in evaluation.get("detected_hazards", []):
                if not isinstance(hazard, dict):
                    continue
                if hazard.get("severity") not in {"WARNING", "CRITICAL"}:
                    continue
                identity = self._identity(hazard)
                seen_identities.add(identity)
                alert_id = self._active_by_identity.get(identity)
                if alert_id is None:
                    alert = self._create_alert(hazard)
                else:
                    alert = self._update_alert(self._alerts[alert_id], hazard)
                changed.append(copy.deepcopy(alert))

            for alert in list(self._alerts.values()):
                if (
                    alert["status"] == ACTIVE_STATUS
                    and self._can_resolve(alert, evaluation, source_health)
                    and self._identity_from_alert(alert) not in seen_identities
                ):
                    self._resolve_alert(alert)
                    changed.append(copy.deepcopy(alert))
            return changed

    def get_alerts(
        self,
        status: str | None = None,
        severity: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            return [
                copy.deepcopy(alert)
                for alert in self._alerts.values()
                if (status is None or alert["status"] == status)
                and (severity is None or alert["severity"] == severity)
            ]

    def get_alert(self, alert_id: str) -> dict[str, Any] | None:
        with self._lock:
            alert = self._alerts.get(alert_id)
            return copy.deepcopy(alert) if alert is not None else None

    def get_active_alerts(self) -> list[dict[str, Any]]:
        return self.get_alerts(status=ACTIVE_STATUS)

    def get_alert_summary(self) -> dict[str, Any]:
        with self._lock:
            alerts = list(self._alerts.values())
            return {
                "total": len(alerts),
                "active": sum(alert["status"] == ACTIVE_STATUS for alert in alerts),
                "resolved": sum(alert["status"] == RESOLVED_STATUS for alert in alerts),
                "by_severity": {
                    severity: sum(alert["severity"] == severity for alert in alerts)
                    for severity in ("NORMAL", "WARNING", "CRITICAL")
                },
            }

    def _identity(self, hazard: dict[str, Any]) -> tuple[Any, ...]:
        return (
            _identity_value(hazard.get("hazard")),
            _identity_value(hazard.get("hazard_category")),
            _identity_value(hazard.get("source")),
            _identity_value(hazard.get("source_id")),
        )

    def _identity_from_alert(self, alert: dict[str, Any]) -> tuple[Any, ...]:
        return (
            _identity_value(alert["hazard"]),
            _identity_value(alert["hazard_category"]),
            _identity_value(alert["source"]),
            _identity_value(alert["source_id"]),
        )

    def _create_alert(self, hazard: dict[str, Any]) -> dict[str, Any]:
        now = _utc_iso()
        alert_id = str(uuid.uuid4())
        evidence = self._evidence(hazard)
        alert = {
            "alert_id": alert_id,
            "hazard": hazard.get("hazard"),
            "hazard_category": hazard.get("hazard_category"),
            "severity": hazard["severity"],
            "source": hazard.get("source"),
            "source_id": hazard.get("source_id"),
            "device_id": (
                hazard.get("source_id")
                if hazard.get("source") in SENSOR_SOURCES
                else None
            ),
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
            "evidence_history": [evidence],
        }
        self._alerts[alert_id] = alert
        self._active_by_identity[self._identity(hazard)] = alert_id
        return alert

    def _update_alert(
        self,
        alert: dict[str, Any],
        hazard: dict[str, Any],
    ) -> dict[str, Any]:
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
        alert.setdefault("evidence_history", []).append(self._evidence(hazard))
        return alert

    def _resolve_alert(self, alert: dict[str, Any]) -> None:
        alert["status"] = RESOLVED_STATUS
        alert["resolved_at"] = _utc_iso()
        alert["updated_at"] = alert["resolved_at"]
        self._active_by_identity.pop(self._identity_from_alert(alert), None)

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
            return any(
                isinstance(status, dict)
                and status.get("device_id") == source_id
                and status.get("status") == "available"
                for status in evaluation.get("sensor_status", [])
            )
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
