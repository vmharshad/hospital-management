"""Hospital Management System (HMS) - Flask application factory."""

import os

from flask import Flask

from . import db, views


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.update(
        SECRET_KEY=os.environ.get("HMS_SECRET_KEY", "dev-only-change-me"),
        DATABASE=os.environ.get(
            "HMS_DATABASE", os.path.join(app.instance_path, "hospital.db")
        ),
    )
    if test_config:
        app.config.update(test_config)

    os.makedirs(os.path.dirname(os.path.abspath(app.config["DATABASE"])), exist_ok=True)

    db.init_app(app)
    with app.app_context():
        db.init_db()

    app.register_blueprint(views.bp)
    app.register_blueprint(views.api_bp, url_prefix="/api")
    return app
