from __future__ import annotations

import logging
from typing import Any

from flask import Blueprint, Response, jsonify, request

from ..camera_service import CameraService


LOGGER = logging.getLogger(__name__)
camera_blueprint = Blueprint("camera", __name__, url_prefix="/api/camera")
camera_service = CameraService()


def _error_response(message: str, status_code: int):
    return jsonify({"status": "error", "message": message}), status_code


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
