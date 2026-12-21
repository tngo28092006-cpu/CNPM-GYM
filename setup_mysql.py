"""Chạy một lần tại máy cài MySQL: python setup_mysql.py"""
import os
import secrets
from pathlib import Path

import click
import pymysql
from dotenv import dotenv_values, set_key
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import generate_password_hash

from models import db, Member, User, UserRole

ENV = Path(__file__).with_name(".env")
STAFF = [
    ("Lễ tân", UserRole.RECEPTIONIST, "letan@nptgym.test", "0900001001"),
    ("Thu ngân", UserRole.CASHIER, "thungan@nptgym.test", "0900001002"),
]


# MySQL trên máy cá nhân
def configure_mysql(port):
    existing = os.getenv("DATABASE_URL") or dotenv_values(ENV).get("DATABASE_URL")
    if existing:
        url = make_url(existing)
        if url.drivername != "mysql+pymysql" or url.host not in ("localhost", "127.0.0.1") or not url.database:
            raise click.ClickException("DATABASE_URL đã có cấu hình khác. Kiểm tra lại trước khi chạy.")
        click.echo(f"Dùng MySQL đã cấu hình tại {url.host}, CSDL {url.database}.")
        return existing

    root_password = click.prompt("Mật khẩu root MySQL", hide_input=True, show_default=False, default="")
    # Tài khoản MySQL riêng cho Flask, không lưu mật khẩu root.
    username = "nptgym_" + secrets.token_hex(4)
    password = secrets.token_urlsafe(32) + "aA1!"
    with pymysql.connect(host="127.0.0.1", port=port, user="root", password=root_password,
                         connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute("CREATE DATABASE IF NOT EXISTS cnpm_gym CHARACTER SET utf8mb4")
            cursor.execute("CREATE USER %s@'127.0.0.1' IDENTIFIED BY %s", (username, password))
            cursor.execute(r"GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX, REFERENCES "
                           r"ON `cnpm\_gym`.* TO %s@'127.0.0.1'", (username,))

    url = URL.create("mysql+pymysql", username=username, password=password,
                     host="127.0.0.1", port=port, database="cnpm_gym", query={"charset": "utf8mb4"})
    value = url.render_as_string(hide_password=False)
    ENV.touch(mode=0o600, exist_ok=True)
    set_key(str(ENV), "DATABASE_URL", value)
    return value


# Tài khoản đăng nhập NPTGym
def create_staff():
    created = []
    for title, role, email, phone in STAFF:
        user = User.query.filter_by(email=email).first()
        if user and user.role == role:
            click.echo(f"{title} · {email} đã tồn tại, giữ nguyên mật khẩu.")
            continue
        if user or User.query.filter_by(phone=phone).first() or Member.query.filter_by(phone=phone).first():
            raise click.ClickException(f"Email hoặc số điện thoại của {title} đã được dùng. Không đổi tài khoản cũ.")
        password = secrets.token_urlsafe(12)
        db.session.add(User(email=email, phone=phone, role=role,
                            password_hash=generate_password_hash(password)))
        created.append((title, email, phone, password))
    db.session.commit()
    for title, email, phone, password in created:
        click.echo(f"{title} · {email} · {phone}")
        click.echo(f"Mật khẩu (chỉ hiển thị lần này): {password}")


@click.command()
@click.option("--port", type=click.IntRange(1, 65535), default=3306)
def setup(port):
    try:
        os.environ["DATABASE_URL"] = configure_mysql(port)
        from index import app, admin_actions

        with app.app_context():
            if db.engine.dialect.name != "mysql":
                raise click.ClickException("Ứng dụng chưa kết nối MySQL.")
            db.create_all()
            admin_actions.init_catalog()
            create_staff()
            click.echo(f"Đã kết nối MySQL · {db.engine.url.database}")
    except pymysql.MySQLError as error:
        if error.args[0] == 1045:
            raise click.ClickException("Không đăng nhập được MySQL. Kiểm tra mật khẩu root.")
        if error.args[0] == 2003:
            raise click.ClickException(f"Không kết nối được MySQL tại 127.0.0.1:{port}. Kiểm tra dịch vụ và cổng.")
        raise click.ClickException(f"Lỗi MySQL {error.args[0]}. Kiểm tra quyền tạo CSDL và tài khoản.")
    except SQLAlchemyError as error:
        cause = getattr(error, "orig", error)
        code = cause.args[0] if cause.args and isinstance(cause.args[0], int) else type(error).__name__
        raise click.ClickException(f"Lỗi {code}. Kiểm tra DATABASE_URL trong .env và quyền truy cập MySQL.")


if __name__ == "__main__":
    setup()
