import os
import secrets
from pathlib import Path

import click
import pymysql
from dotenv import load_dotenv, set_key
from sqlalchemy import inspect
from sqlalchemy.engine import URL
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
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise click.ClickException("Chưa kết nối CSDL. Chạy python -m GymApp.models để cấu hình MySQL.")
    secret_key = os.getenv("SECRET_KEY")
    if not secret_key and database_url.startswith("mysql") and (ROOT / ".env").is_file():
        secret_key = secrets.token_hex(32)
        set_key(str(ROOT / ".env"), "SECRET_KEY", secret_key)
        os.environ["SECRET_KEY"] = secret_key
    app = Flask(__name__, instance_path=str(ROOT / "instance"))
    app.config.update(
        SECRET_KEY=secret_key or secrets.token_hex(32),
        SQLALCHEMY_DATABASE_URI=database_url,
        SESSION_COOKIE_SAMESITE="Lax",
        REMEMBER_COOKIE_SAMESITE="Lax",
    )
    db.init_app(app)
    login.init_app(app)
    CSRFProtect(app)
    # Không chạy code mới trên CSDL thanh toán cũ trước khi chuyển đổi.
    if database_url.startswith("mysql"):
        with app.app_context():
            schema = inspect(db.engine)
            if schema.has_table("gym_payments") or (
                schema.has_table("gym_invoices")
                and "paid_on" not in {column["name"] for column in schema.get_columns("gym_invoices")}
            ):
                raise click.ClickException("Dừng ứng dụng và chạy python -m GymApp.merge_invoices để gộp hóa đơn.")
    return app


# Chỉ dùng khi cài MySQL lần đầu trên máy cá nhân
def init_mysql():
    load_dotenv(ROOT / ".env")
    if os.getenv("DATABASE_URL"):
        return
    root_password = click.prompt("Mật khẩu root MySQL", hide_input=True, show_default=False, default="")
    # Tài khoản MySQL riêng cho Flask, không lưu mật khẩu root.
    username = "nptgym_" + secrets.token_hex(4)
    password = secrets.token_urlsafe(32) + "aA1!"
    with pymysql.connect(host="127.0.0.1", port=3306, user="root", password=root_password,
                         connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute("CREATE DATABASE IF NOT EXISTS cnpm_gym CHARACTER SET utf8mb4")
            cursor.execute("CREATE USER %s@'127.0.0.1' IDENTIFIED BY %s", (username, password))
            cursor.execute(r"GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX, REFERENCES "
                           r"ON `cnpm\_gym`.* TO %s@'127.0.0.1'", (username,))

    url = URL.create("mysql+pymysql", username=username, password=password,
                     host="127.0.0.1", port=3306, database="cnpm_gym", query={"charset": "utf8mb4"})
    value = url.render_as_string(hide_password=False)
    env_file = ROOT / ".env"
    env_file.touch(mode=0o600, exist_ok=True)
    set_key(str(env_file), "DATABASE_URL", value)
    os.environ["DATABASE_URL"] = value
