from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from flask import Blueprint, Response, jsonify, request

from ..ai_detection_event_service import (
    AIDetectionStorageError,
    ai_detection_event_service,
)
from ..camera_service import CameraService


LOGGER = logging.getLogger(__name__)
camera_blueprint = Blueprint("camera", __name__, url_prefix="/api/camera")
camera_service = CameraService()
DEFAULT_DETECTION_HISTORY_LIMIT = 100
MAX_DETECTION_HISTORY_LIMIT = 1000


def _error_response(message: str, status_code: int):
    return jsonify({"status": "error", "message": message}), status_code


def _requested_camera_index() -> int | None:
    values = request.args.getlist("camera_index")
    if not values:
        return None
    if len(values) != 1 or not values[0].isascii() or not values[0].isdecimal():
        raise ValueError("camera_index must be a single non-negative integer.")
    return int(values[0])


def _requested_detection_history_limit() -> int:
    values = request.args.getlist("limit")
    if not values:
        return DEFAULT_DETECTION_HISTORY_LIMIT
    if len(values) != 1 or not values[0].isascii() or not values[0].isdecimal():
        raise ValueError("limit must be a single positive integer.")
    limit = int(values[0])
    if not 1 <= limit <= MAX_DETECTION_HISTORY_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_DETECTION_HISTORY_LIMIT}.")
    return limit


def _requested_detection_history_cursor() -> tuple[str, str | None] | None:
    timestamps = request.args.getlist("after_timestamp")
    event_ids = request.args.getlist("after_event_id")
    if not timestamps and not event_ids:
        return None
    if len(timestamps) != 1 or len(event_ids) > 1 or (not timestamps and event_ids):
        raise ValueError("after_timestamp must be supplied once; after_event_id is optional.")
    return timestamps[0], event_ids[0] if event_ids else None


@camera_blueprint.post("/start")
def start_camera():
    if request.is_json:
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return _error_response(
                "Request JSON must be an object with an optional camera_index.",
                400,
            )
    elif request.data:
        return _error_response("Request body must be valid JSON.", 400)
    else:
        body = {}

    camera_index = body.get("camera_index", 0)
    try:
        data = camera_service.start(camera_index)
    except ValueError as exc:
        return _error_response(str(exc), 400)
    except RuntimeError as exc:
        return _error_response(str(exc), 409)
    return jsonify({"status": "success", "message": "Camera capture started.", "data": data})


@camera_blueprint.post("/stop")
def stop_camera():
    try:
        data = camera_service.stop()
    except RuntimeError:
        LOGGER.exception("Camera stop failed")
        return _error_response("Camera could not be stopped safely.", 500)
    return jsonify({"status": "success", "message": "Camera capture stopped.", "data": data})


@camera_blueprint.get("/status")
def camera_status():
    return jsonify(camera_service.status())


@camera_blueprint.get("/detections/latest")
def latest_detection():
    event = camera_service.latest_detection_event()
    if event is None:
        return _error_response("No live camera detection event is available.", 404)
    return jsonify({"status": "success", "message": "Latest camera detection retrieved.", "data": event})


@camera_blueprint.get("/detection-events/latest")
def latest_persisted_detection_event():
    try:
        camera_index = _requested_camera_index()
        event = ai_detection_event_service.latest_event(camera_index=camera_index)
    except ValueError as exc:
        return _error_response(str(exc), HTTPStatus.BAD_REQUEST)
    except AIDetectionStorageError:
        return _error_response(
            "Could not retrieve the latest persisted detection event.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )
    if event is None:
        return _error_response("No persisted detection event was found.", HTTPStatus.NOT_FOUND)
    return jsonify({
        "status": "success",
        "message": "Latest persisted detection event retrieved.",
        "data": event,
    })


@camera_blueprint.get("/detection-events/summary")
def detection_event_summary():
    try:
        summary = ai_detection_event_service.detection_summary()
    except AIDetectionStorageError:
        return _error_response(
            "Could not retrieve the persisted detection event summary.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )
    return jsonify({
        "status": "success",
        "message": "Persisted detection event summary retrieved.",
        "data": summary,
    })


@camera_blueprint.get("/detection-events/history")
def detection_event_history():
    try:
        camera_index = _requested_camera_index()
        limit = _requested_detection_history_limit()
        cursor = _requested_detection_history_cursor()
        events = ai_detection_event_service.event_history(
            camera_index=camera_index,
            limit=limit,
            after_timestamp=cursor[0] if cursor else None,
            after_event_id=cursor[1] if cursor else None,
        )
    except ValueError as exc:
        return _error_response(str(exc), HTTPStatus.BAD_REQUEST)
    except AIDetectionStorageError:
        return _error_response(
            "Could not retrieve detection event history.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )
    return jsonify({
        "status": "success",
        "message": "Detection event history retrieved.",
        "data": {"events": events, "count": len(events), "limit": limit},
    })


@camera_blueprint.delete("/detection-events/history")
def clear_detection_event_history():
    # Drain events already queued by the capture thread so they are included in
    # this clear operation. New camera frames may be persisted after it returns.
    if not camera_service.flush_detection_events(timeout=5.0):
        return _error_response(
            "Detection events are still being stored. Try clearing history again shortly.",
            HTTPStatus.SERVICE_UNAVAILABLE,
        )
    try:
        deleted_count = ai_detection_event_service.clear_history()
    except AIDetectionStorageError:
        return _error_response(
            "Could not clear persisted detection history.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )
    return jsonify({
        "status": "success",
        "message": "Persisted AI detection history cleared.",
        "data": {"deleted_count": deleted_count},
    })


@camera_blueprint.get("/stream")
def camera_stream():
    generation = camera_service.stream_generation()
    if generation is None:
        return _error_response("Camera is not running.", 409)

    def generate():
        last_sequence = 0
        while True:
            result = camera_service.latest_frame(
                generation=generation,
                last_sequence=last_sequence,
                timeout=None,
            )
            if result is None:
                return
            frame, last_sequence = result
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                b"X-Frame-Sequence: "
                + str(last_sequence).encode("ascii")
                + b"\r\n\r\n"
                + frame
                + b"\r\n"
            )

    response = Response(
        generate(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Accel-Buffering"] = "no"
    return response
