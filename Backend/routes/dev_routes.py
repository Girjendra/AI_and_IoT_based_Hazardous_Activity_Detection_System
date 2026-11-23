from __future__ import annotations

import hmac
import logging
import os
from http import HTTPStatus
from uuid import UUID, uuid4

from flask import Blueprint, jsonify, request

from ..decision_engine.alert_service import alert_service


LOGGER = logging.getLogger(__name__)
dev_blueprint = Blueprint("development", __name__, url_prefix="/api/dev")
TEST_SOURCE = "actuator_test"
TEST_SOURCE_ID_PREFIX = "manual-actuator-test:"


def _error_response(message: str, status_code: int):
    return jsonify({"status": "error", "message": message}), status_code


def _authorized() -> bool | None:
    enabled = os.environ.get("ENABLE_ACTUATOR_TEST_ENDPOINT", "").strip().lower() == "true"
    configured_token = os.environ.get("ACTUATOR_TEST_TOKEN", "")
    if not enabled or not configured_token.strip():
        return None
    supplied_token = request.headers.get("X-Actuator-Test-Token", "")
    return hmac.compare_digest(supplied_token.encode("utf-8"), configured_token.encode("utf-8"))


@dev_blueprint.post("/actuator-test-alert")
def actuator_test_alert():
    authorization = _authorized()
    if authorization is None:
        return _error_response("Actuator test endpoint is not enabled.", HTTPStatus.NOT_FOUND)
    if not authorization:
        return _error_response("A valid actuator test token is required.", HTTPStatus.FORBIDDEN)

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error_response("Request body must be a JSON object.", HTTPStatus.BAD_REQUEST)

    action = payload.get("action")
    if action == "create":
        severity = payload.get("severity")
        if not isinstance(severity, str) or severity not in {"WARNING", "CRITICAL"}:
            return _error_response(
                "severity must be WARNING or CRITICAL for create action.",
                HTTPStatus.BAD_REQUEST,
            )
        test_id = str(uuid4())
        source_id = TEST_SOURCE_ID_PREFIX + test_id
        hazard = {
            "hazard": f"Actuator test {severity}",
            "hazard_category": "actuator_test",
            "severity": severity,
            "source": TEST_SOURCE,
            "source_id": source_id,
            "event_timestamp": None,
            "reason": "Synthetic development-only alert for physical actuator testing.",
        }
        try:
            changed = alert_service.process_evaluation({"detected_hazards": [hazard]})
        except Exception:
            LOGGER.exception("Could not create development actuator test alert")
            return _error_response("Could not create actuator test alert.", HTTPStatus.INTERNAL_SERVER_ERROR)
        created = next((item for item in changed if item.get("source_id") == source_id), None)
        if created is None:
            LOGGER.error("Alert service did not return the newly created actuator test alert")
            return _error_response("Could not confirm actuator test alert creation.", HTTPStatus.INTERNAL_SERVER_ERROR)
        return jsonify({
            "status": "success",
            "message": f"Synthetic {severity} actuator test alert created.",
            "data": {
                "test_id": test_id,
                "alert_id": created["alert_id"],
                "severity": severity,
                "status": created["status"],
            },
        }), HTTPStatus.CREATED

    if action == "resolve":
        raw_test_id = payload.get("test_id")
        if not isinstance(raw_test_id, str):
            return _error_response("test_id must be the UUID returned by create.", HTTPStatus.BAD_REQUEST)
        try:
            test_id = str(UUID(raw_test_id))
        except (AttributeError, ValueError):
            return _error_response("test_id must be a valid UUID.", HTTPStatus.BAD_REQUEST)

        source_id = TEST_SOURCE_ID_PREFIX + test_id
        try:
            active_test_alert = next((
                item for item in alert_service.get_active_alerts()
                if item.get("source") == TEST_SOURCE and item.get("source_id") == source_id
            ), None)
        except Exception:
            LOGGER.exception("Could not find development actuator test alert")
            return _error_response("Could not retrieve actuator test alert.", HTTPStatus.INTERNAL_SERVER_ERROR)
        if active_test_alert is None:
            return _error_response("No active actuator test alert matches test_id.", HTTPStatus.NOT_FOUND)

        try:
            changed = alert_service.process_evaluation(
                {"detected_hazards": []},
                source_health={"other": [{"source_id": source_id, "status": "available"}]},
            )
        except Exception:
            LOGGER.exception("Could not resolve development actuator test alert")
            return _error_response("Could not resolve actuator test alert.", HTTPStatus.INTERNAL_SERVER_ERROR)
        resolved = next((
            item for item in changed
            if item.get("source") == TEST_SOURCE
            and item.get("source_id") == source_id
            and item.get("alert_id") == active_test_alert.get("alert_id")
            and item.get("status") == "resolved"
        ), None)
        if resolved is None:
            LOGGER.error("Alert service did not confirm resolution of actuator test alert %s", test_id)
            return _error_response("Could not confirm actuator test alert resolution.", HTTPStatus.INTERNAL_SERVER_ERROR)
        return jsonify({
            "status": "success",
            "message": "Synthetic actuator test alert resolved.",
            "data": {
                "test_id": test_id,
                "alert_id": resolved["alert_id"],
                "severity": resolved["severity"],
                "status": resolved["status"],
            },
        })

    return _error_response("action must be either create or resolve.", HTTPStatus.BAD_REQUEST)
