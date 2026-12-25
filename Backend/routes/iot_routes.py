from __future__ import annotations

import logging
import json
import sqlite3
from http import HTTPStatus

from flask import Blueprint, jsonify, request

from ..decision_engine.pipeline import decision_pipeline
from ..decision_engine.alert_service import alert_service
from ..iot_sensor_service import SensorStorageError, iot_sensor_service
from ..iot_source_manager import (
    IoTSourceConflictError,
    SimulatorManagementError,
    iot_source_manager,
)


LOGGER = logging.getLogger(__name__)
iot_blueprint = Blueprint("iot", __name__, url_prefix="/api/iot")
DEFAULT_HISTORY_LIMIT = 100
MAX_HISTORY_LIMIT = 1000


def _error_response(message: str, status_code: int):
    return jsonify({"status": "error", "message": message}), status_code


@iot_blueprint.get("/actuator-state")
def actuator_state():
    """Return the highest severity among all active AI and IoT alerts."""
    try:
        active_alerts = alert_service.get_active_alerts()
    except (OSError, sqlite3.Error, ValueError, json.JSONDecodeError):
        LOGGER.exception("Could not read active alerts for ESP32 actuator state")
        return _error_response(
            "Could not retrieve the current actuator state.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )

    severity_rank = {"NORMAL": 0, "WARNING": 1, "CRITICAL": 2}
    severity = max(
        (alert.get("severity") for alert in active_alerts),
        key=lambda value: severity_rank.get(value, 0),
        default="NORMAL",
    )
    severity = severity if severity in severity_rank else "NORMAL"
    outputs = {
        "NORMAL": {
            "leds": {"green": "ON", "yellow": "OFF", "red": "OFF"},
            "buzzer_mode": "OFF",
        },
        "WARNING": {
            "leds": {"green": "OFF", "yellow": "BLINK", "red": "OFF"},
            "buzzer_mode": "INTERMITTENT",
        },
        "CRITICAL": {
            "leds": {"green": "OFF", "yellow": "OFF", "red": "BLINK"},
            "buzzer_mode": "FAST_ALARM",
        },
    }[severity]
    return jsonify({
        "status": "success",
        "message": "Desired ESP32 actuator state retrieved.",
        "data": {
            "severity": severity,
            "state_id": "actuator-v1-" + severity,
            "active_alert_count": len(active_alerts),
            **outputs,
        },
    })


def _requested_device_id() -> str | None:
    device_id = request.args.get("device_id")
    if device_id is None:
        return None
    if not device_id.strip():
        raise ValueError("device_id must be a non-empty string.")
    if len(device_id.strip()) > 64:
        raise ValueError("device_id must not exceed 64 characters.")
    return device_id.strip()


def _requested_history_limit() -> int:
    values = request.args.getlist("limit")
    if not values:
        return DEFAULT_HISTORY_LIMIT
    if len(values) != 1 or not values[0].isascii() or not values[0].isdecimal():
        raise ValueError("limit must be a single positive integer.")
    limit = int(values[0])
    if not 1 <= limit <= MAX_HISTORY_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_HISTORY_LIMIT}.")
    return limit


@iot_blueprint.post("/readings")
def submit_reading():
    payload = request.get_json(silent=True)
    if payload is None:
        return _error_response(
            "Request body must be valid JSON.",
            HTTPStatus.BAD_REQUEST,
        )

    try:
        reading = iot_source_manager.store_reading(payload)
    except ValueError as exc:
        LOGGER.warning("Rejected IoT sensor reading: %s", exc)
        return _error_response(str(exc), HTTPStatus.BAD_REQUEST)
    except SensorStorageError:
        return _error_response("Could not store sensor reading.", HTTPStatus.INTERNAL_SERVER_ERROR)
    except IoTSourceConflictError as exc:
        return _error_response(str(exc), HTTPStatus.CONFLICT)
    except Exception:
        LOGGER.exception("Unexpected IoT sensor reading error")
        return _error_response(
            "An unexpected error occurred while storing the sensor reading.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )

    LOGGER.info(
        "Stored IoT sensor reading for device %s from %s.",
        reading["device_id"],
        reading["source"],
    )
    try:
        decision_pipeline.ingest_sensor_reading(reading)
    except (OSError, RuntimeError, TypeError, ValueError):
        LOGGER.exception("Decision pipeline rejected stored IoT sensor reading")
    return (
        jsonify(
            {
                "status": "success",
                "message": "Sensor reading stored.",
                "data": reading,
            }
        ),
        HTTPStatus.CREATED,
    )


@iot_blueprint.get("/readings/latest")
def latest_readings():
    try:
        device_id = _requested_device_id()
        readings = iot_sensor_service.latest_readings(device_id)
    except ValueError as exc:
        return _error_response(str(exc), HTTPStatus.BAD_REQUEST)
    except SensorStorageError:
        return _error_response("Could not retrieve sensor readings.", HTTPStatus.INTERNAL_SERVER_ERROR)

    if device_id is not None and not readings:
        return _error_response("No reading found for the requested device.", HTTPStatus.NOT_FOUND)
    return jsonify(
        {
            "status": "success",
            "message": "Latest sensor readings retrieved.",
            "data": {"readings": readings, "count": len(readings)},
        }
    )


@iot_blueprint.get("/readings/history")
def reading_history():
    try:
        device_id = _requested_device_id()
        limit = _requested_history_limit()
        readings = iot_sensor_service.reading_history(device_id=device_id, limit=limit)
    except ValueError as exc:
        return _error_response(str(exc), HTTPStatus.BAD_REQUEST)
    except SensorStorageError:
        return _error_response("Could not retrieve sensor reading history.", HTTPStatus.INTERNAL_SERVER_ERROR)
    return jsonify(
        {
            "status": "success",
            "message": "Sensor reading history retrieved.",
            "data": {"readings": readings, "count": len(readings)},
        }
    )


@iot_blueprint.get("/status")
def sensor_status():
    try:
        device_id = _requested_device_id()
        devices = iot_sensor_service.device_status(device_id)
    except ValueError as exc:
        return _error_response(str(exc), HTTPStatus.BAD_REQUEST)
    except SensorStorageError:
        return _error_response("Could not retrieve sensor status.", HTTPStatus.INTERNAL_SERVER_ERROR)

    for device in devices:
        if not iot_source_manager.is_source_active(device.get("source")):
            device["online"] = False

    if device_id is not None and not devices:
        return _error_response("No status found for the requested device.", HTTPStatus.NOT_FOUND)
    return jsonify(
        {
            "status": "success",
            "message": "IoT device status retrieved.",
            "data": {"devices": devices, "count": len(devices)},
        }
    )


@iot_blueprint.get("/source/status")
def source_status():
    return jsonify(
        {
            "status": "success",
            "message": "IoT data source status retrieved.",
            "data": iot_source_manager.status(),
        }
    )


@iot_blueprint.post("/source/simulator/start")
def start_simulator():
    try:
        data = iot_source_manager.start_simulator()
    except IoTSourceConflictError as exc:
        return _error_response(str(exc), HTTPStatus.CONFLICT)
    except SimulatorManagementError as exc:
        LOGGER.exception("Could not start managed IoT simulator")
        return _error_response(str(exc), HTTPStatus.SERVICE_UNAVAILABLE)
    return jsonify(
        {
            "status": "success",
            "message": "Sensor simulator is running.",
            "data": data,
        }
    )


@iot_blueprint.post("/source/simulator/stop")
def stop_simulator():
    try:
        data = iot_source_manager.stop_simulator()
    except IoTSourceConflictError as exc:
        return _error_response(str(exc), HTTPStatus.CONFLICT)
    except SimulatorManagementError as exc:
        LOGGER.exception("Could not stop managed IoT simulator")
        return _error_response(str(exc), HTTPStatus.INTERNAL_SERVER_ERROR)
    return jsonify(
        {
            "status": "success",
            "message": "Managed sensor simulator has stopped.",
            "data": data,
        }
    )


@iot_blueprint.post("/source/esp32/connect")
def connect_esp32():
    try:
        data = iot_source_manager.connect_esp32()
    except SimulatorManagementError as exc:
        LOGGER.exception("Could not stop simulator before enabling ESP32 source")
        return _error_response(str(exc), HTTPStatus.INTERNAL_SERVER_ERROR)
    return jsonify(
        {
            "status": "success",
            "message": "ESP32 source is awaiting a fresh valid sensor reading.",
            "data": data,
        }
    )
