from .health_routes import health_blueprint
from .camera_routes import camera_blueprint


def register_routes(app):
    app.register_blueprint(health_blueprint)
    app.register_blueprint(camera_blueprint)
