from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from os import path, getenv
import secrets


URL_PREFIX = getenv("URL_PREFIX", "")


def create_app():
    app = Flask(__name__, static_url_path=f"{URL_PREFIX}/static")

    # Secret key for session support (flashcard/quiz state)
    app.secret_key = getenv("SECRET_KEY", secrets.token_hex(32))

    from .home_dash import home_dash
    from .gamify import gamify_bp

    app.register_blueprint(home_dash, url_prefix=URL_PREFIX)
    app.register_blueprint(gamify_bp, url_prefix=URL_PREFIX)

    return app
