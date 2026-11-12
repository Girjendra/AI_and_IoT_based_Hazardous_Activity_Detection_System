from .health_routes import health_blueprint


def register_routes(app):
    app.register_blueprint(health_blueprint)
