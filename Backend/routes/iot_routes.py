from __future__ import annotations

import logging
from http import HTTPStatus

from flask import Blueprint, jsonify, request

from ..decision_engine.pipeline import decision_pipeline
from ..iot_sensor_service import iot_sensor_service
from ..iot_source_manager import (
    IoTSourceConflictError,
    SimulatorManagementError,
    iot_source_manager,
)


LOGGER = logging.getLogger(__name__)
iot_blueprint = Blueprint("iot", __name__, url_prefix="/api/iot")


def _error_response(message: str, status_code: int):
    return jsonify({"status": "error", "message": message}), status_code


def _requested_device_id() -> str | None:
    device_id = request.args.get("device_id")
    if device_id is None:
        return None
    if not device_id.strip():
        raise ValueError("device_id must be a non-empty string.")
    if len(device_id.strip()) > 64:
        raise ValueError("device_id must not exceed 64 characters.")
    return device_id.strip()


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

    if device_id is not None and not readings:
        return _error_response("No reading found for the requested device.", HTTPStatus.NOT_FOUND)
    return jsonify(
        {
            "status": "success",
            "message": "Latest sensor readings retrieved.",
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
