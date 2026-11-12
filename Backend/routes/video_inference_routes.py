from __future__ import annotations

import io
import logging
from http import HTTPStatus
from pathlib import Path

from flask import Blueprint, Response, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

from ..config import MAX_VIDEO_UPLOAD_BYTES
from ..video_inference_service import video_inference_service


LOGGER = logging.getLogger(__name__)
video_inference_blueprint = Blueprint(
    "video_inference",
    __name__,
    url_prefix="/api/inference",
)


def _error_response(message: str, status_code: int):
    return jsonify({"status": "error", "message": message}), status_code


@video_inference_blueprint.errorhandler(RequestEntityTooLarge)
def handle_upload_too_large(_error):
    return _error_response(
        "Uploaded video exceeds the 50 MB limit.",
        HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
    )


@video_inference_blueprint.post("/video")
def infer_video():
    if request.content_length and request.content_length > MAX_VIDEO_UPLOAD_BYTES:
        return _error_response(
            "Uploaded video exceeds the 50 MB limit.",
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        )

    uploaded_file = request.files.get("video")
    if uploaded_file is None:
        return _error_response(
            "A video file is required in the 'video' field.",
            HTTPStatus.BAD_REQUEST,
        )
    if not uploaded_file.filename:
        return _error_response(
            "The uploaded video must have a filename.",
            HTTPStatus.BAD_REQUEST,
        )

    confidence_value = request.form.get("confidence", "0.25")
    try:
        confidence = float(confidence_value)
    except (TypeError, ValueError):
        return _error_response(
            "Confidence must be a number between 0.0 and 1.0.",
            HTTPStatus.BAD_REQUEST,
        )

    try:
        video_bytes = video_inference_service.infer(
            uploaded_file.read(),
            uploaded_file.filename,
            confidence=confidence,
        )
    except ValueError as exc:
        return _error_response(str(exc), HTTPStatus.BAD_REQUEST)
    except FileNotFoundError:
        LOGGER.exception("Video inference model or dependency files are missing")
        return _error_response(
            "The video inference model is unavailable.",
            HTTPStatus.SERVICE_UNAVAILABLE,
        )
    except (OSError, RuntimeError):
        LOGGER.exception("Video inference failed")
        return _error_response(
            "Video inference failed.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )
    except Exception:
        LOGGER.exception("Unexpected video inference error")
        return _error_response(
            "An unexpected error occurred during video inference.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )

    filename_stem = secure_filename(Path(uploaded_file.filename).stem) or "video"
    video_stream = io.BytesIO(video_bytes)
    response = Response(
        video_stream,
        mimetype="video/mp4",
        headers={
            "Content-Disposition": f'inline; filename="annotated_{filename_stem}.mp4"',
        },
    )
    response.call_on_close(video_stream.close)
    return response
