from .health_routes import health_blueprint
from .alert_routes import alert_blueprint
from .camera_routes import camera_blueprint
from .dev_routes import dev_blueprint
from .image_inference_routes import image_inference_blueprint
from .iot_routes import iot_blueprint
from .video_inference_routes import video_inference_blueprint


def register_routes(app):
    app.register_blueprint(health_blueprint)
    app.register_blueprint(alert_blueprint)
    app.register_blueprint(camera_blueprint)
    app.register_blueprint(image_inference_blueprint)
    app.register_blueprint(iot_blueprint)
    app.register_blueprint(dev_blueprint)
    app.register_blueprint(video_inference_blueprint)
