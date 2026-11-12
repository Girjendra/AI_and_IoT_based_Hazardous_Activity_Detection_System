from flask import Flask
from flask_cors import CORS

from .config import (
    BACKEND_HOST,
    BACKEND_PORT,
    FRONTEND_ORIGINS,
    MAX_IMAGE_UPLOAD_BYTES,
)
from .routes import register_routes
from .routes.camera_routes import camera_service


def create_app():
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_IMAGE_UPLOAD_BYTES
    CORS(app, resources={r"/api/*": {"origins": FRONTEND_ORIGINS}})
    register_routes(app)
    return app


app = create_app()


if __name__ == "__main__":
    try:
        app.run(host=BACKEND_HOST, port=BACKEND_PORT, debug=False)
    finally:
        camera_service.shutdown()
