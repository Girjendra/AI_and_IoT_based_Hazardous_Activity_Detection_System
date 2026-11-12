from flask import Blueprint, jsonify


health_blueprint = Blueprint("health", __name__, url_prefix="/api")


@health_blueprint.get("/health")
def health_check():
    return jsonify(
        {
            "status": "success",
            "backend": "running",
            "message": "Backend is reachable",
        }
    )
