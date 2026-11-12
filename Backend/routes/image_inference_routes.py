from __future__ import annotations

import logging
from http import HTTPStatus

from flask import Blueprint, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

from ..config import MAX_IMAGE_UPLOAD_BYTES
from ..image_inference_service import image_inference_service


LOGGER = logging.getLogger(__name__)
image_inference_blueprint = Blueprint(
    "image_inference",
    __name__,
    url_prefix="/api/inference",
)


def _error_response(message: str, status_code: int):
    return jsonify({"status": "error", "message": message}), status_code


@image_inference_blueprint.errorhandler(RequestEntityTooLarge)
def handle_upload_too_large(_error):
    return _error_response("Uploaded image exceeds the 10 MB limit.", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)


@image_inference_blueprint.post("/image")
def infer_image():
    if request.content_length and request.content_length > MAX_IMAGE_UPLOAD_BYTES:
        return _error_response(
            "Uploaded image exceeds the 10 MB limit.",
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        )

    uploaded_file = request.files.get("image")
    if uploaded_file is None:
        return _error_response("An image file is required in the 'image' field.", HTTPStatus.BAD_REQUEST)
    if not uploaded_file.filename:
        return _error_response("The uploaded image must have a filename.", HTTPStatus.BAD_REQUEST)

    confidence_value = request.form.get("confidence", "0.25")
    try:
        confidence = float(confidence_value)
    except (TypeError, ValueError):
        return _error_response("Confidence must be a number between 0.0 and 1.0.", HTTPStatus.BAD_REQUEST)

    try:
        result = image_inference_service.infer(
            uploaded_file.read(),
            uploaded_file.filename,
            confidence=confidence,
        )
    except ValueError as exc:
        return _error_response(str(exc), HTTPStatus.BAD_REQUEST)
    except FileNotFoundError:
        LOGGER.exception("Image inference model or dependency files are missing")
        return _error_response("The image inference model is unavailable.", HTTPStatus.SERVICE_UNAVAILABLE)
    except (OSError, RuntimeError):
        LOGGER.exception("Image inference failed")
        return _error_response("Image inference failed.", HTTPStatus.INTERNAL_SERVER_ERROR)
    except Exception:
        LOGGER.exception("Unexpected image inference error")
        return _error_response(
            "An unexpected error occurred during image inference.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )

    return jsonify(
        {
            "status": "success",
            "message": "Image inference completed.",
            "data": result,
        }
    )
