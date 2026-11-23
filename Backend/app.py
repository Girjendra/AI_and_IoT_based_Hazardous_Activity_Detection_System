import io
import atexit

from flask import Flask, Request
from flask_cors import CORS

from .config import (
    BACKEND_HOST,
    BACKEND_PORT,
    FRONTEND_ORIGINS,
    MAX_IMAGE_UPLOAD_BYTES,
    MAX_VIDEO_UPLOAD_BYTES,
)
from .routes import register_routes
from .routes.camera_routes import camera_service
from .iot_source_manager import iot_source_manager


class InMemoryVideoRequest(Request):
    def _get_file_stream(
        self,
        total_content_length,
        content_type,
        filename=None,
        content_length=None,
    ):
        if self.method == "POST" and self.path == "/api/inference/video":
            return io.BytesIO()
        return super()._get_file_stream(
            total_content_length=total_content_length,
            content_type=content_type,
            filename=filename,
            content_length=content_length,
        )


def create_app():
    app = Flask(__name__)
    app.request_class = InMemoryVideoRequest
    app.config["MAX_CONTENT_LENGTH"] = MAX_VIDEO_UPLOAD_BYTES
    CORS(app, resources={r"/api/*": {"origins": FRONTEND_ORIGINS}})
    register_routes(app)
    return app


app = create_app()
atexit.register(iot_source_manager.shutdown)
atexit.register(camera_service.shutdown)


if __name__ == "__main__":
    try:
        app.run(host=BACKEND_HOST, port=BACKEND_PORT, debug=False)
    finally:
        try:
            iot_source_manager.shutdown()
        finally:
            camera_service.shutdown()
