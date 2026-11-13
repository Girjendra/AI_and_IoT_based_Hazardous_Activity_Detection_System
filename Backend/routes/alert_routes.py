from __future__ import annotations

from http import HTTPStatus

from flask import Blueprint, jsonify, request

from ..decision_engine.alert_service import alert_service


alert_blueprint = Blueprint("alerts", __name__, url_prefix="/api/alerts")


def _error_response(message: str, status_code: int):
    return jsonify({"status": "error", "message": message}), status_code


def _filters() -> tuple[str | None, str | None]:
    status = request.args.get("status")
    severity = request.args.get("severity")
    if status is not None and status not in {"active", "resolved"}:
        raise ValueError("status must be either 'active' or 'resolved'.")
    if severity is not None and severity not in {"WARNING", "CRITICAL"}:
        raise ValueError("severity must be either 'WARNING' or 'CRITICAL'.")
    return status, severity


@alert_blueprint.get("")
def alerts():
    try:
        status, severity = _filters()
    except ValueError as exc:
        return _error_response(str(exc), HTTPStatus.BAD_REQUEST)

    records = alert_service.get_alerts(status=status, severity=severity)
    return jsonify({
        "status": "success",
        "message": "Alerts retrieved.",
        "data": {"alerts": records, "count": len(records)},
    })


@alert_blueprint.get("/active")
def active_alerts():
    records = alert_service.get_active_alerts()
    return jsonify({
        "status": "success",
        "message": "Active alerts retrieved.",
        "data": {"alerts": records, "count": len(records)},
    })


@alert_blueprint.get("/summary")
def alert_summary():
    return jsonify({
        "status": "success",
        "message": "Alert summary retrieved.",
        "data": alert_service.get_alert_summary(),
    })


@alert_blueprint.get("/<alert_id>")
def get_alert(alert_id: str):
    record = alert_service.get_alert(alert_id)
    if record is None:
        return _error_response("Alert not found.", HTTPStatus.NOT_FOUND)
    return jsonify({
        "status": "success",
        "message": "Alert retrieved.",
        "data": record,
    })
