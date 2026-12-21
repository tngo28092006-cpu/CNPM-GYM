import os
import secrets
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

ROOT = Path(__file__).resolve().parent.parent
db = SQLAlchemy()
login = LoginManager()
login.login_view = "login_view"
login.login_message = None


# Cấu hình ứng dụng
def create_app():
    load_dotenv(ROOT / ".env")
    app = Flask(__name__, instance_path=str(ROOT / "instance"))
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL") or "sqlite:///preview.db",
        SESSION_COOKIE_SAMESITE="Lax",
        REMEMBER_COOKIE_SAMESITE="Lax",
    )
    db.init_app(app)
    login.init_app(app)
    CSRFProtect(app)
    return app
