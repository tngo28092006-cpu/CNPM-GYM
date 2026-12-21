import os
from sqlalchemy.exc import IntegrityError
import secrets
import click
from dotenv import load_dotenv
from flask import Flask, flash, abort, redirect, render_template, request, session, url_for
from flask_login import LoginManager, current_user, login_required, login_user, logout_user
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash
import dao
import admin_views
import admin_actions
from models import db, User, UserRole, TrainingRule

# Cấu hình
load_dotenv()
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
    SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL") or "sqlite:///preview.db",
    SESSION_COOKIE_SAMESITE="Lax",
    REMEMBER_COOKIE_SAMESITE="Lax",
)
db.init_app(app)
CSRFProtect(app)
login = LoginManager(app)
login.login_view = "login_view"
login.login_message = None
login.user_loader(dao.get_user_by_id)


# QTV
@app.cli.command("init-admin")
@click.option("--email", prompt="Email")
@click.option("--phone", prompt="Số điện thoại")
@click.password_option()
def init_admin(email, phone, password):
    """Tạo tài khoản quản trị trên máy chạy ứng dụng."""
    email = email.strip().lower()
    if "@" not in email or not phone.isdigit() or len(password) < 8:
        raise click.ClickException("Kiểm tra email, số điện thoại và mật khẩu tối thiểu 8 ký tự.")
    db.create_all()
    admin_actions.init_catalog()
    if User.query.filter((User.email == email) | (User.phone == phone)).first():
        raise click.ClickException("Email hoặc số điện thoại đã tồn tại.")
    db.session.add(User(email=email, phone=phone, role=UserRole.ADMIN,
                        password_hash=generate_password_hash(password)))
    db.session.commit()
    click.echo("Đã tạo quản trị viên.")


# Đăng nhập
@app.route("/login", methods=["GET", "POST"])
@app.route("/", methods=["GET", "POST"])
def login_view():
    if current_user.is_authenticated:
        return redirect(url_for("admin"))
    error = None
    if request.method == "POST":
        user = dao.auth_user(request.form.get("username", ""), request.form.get("password", ""))
        if user and user.role == UserRole.ADMIN:
            session.clear()
            login_user(user, remember="remember" in request.form)
            return redirect(url_for("admin"))
        error = "Thông tin đăng nhập không đúng hoặc tài khoản chưa có quyền quản trị."
    return render_template("login.html", error=error)


# QTV
@app.get("/admin")
@login_required
def admin():
    if current_user.role != UserRole.ADMIN:
        abort(403)
    return admin_views.admin_page(), 200, {"Cache-Control": "no-store"}


@app.post("/admin/manage/<section>")
@login_required
def manage(section):
    if section not in ("plans", "moves", "profile"):
        abort(404)
    if current_user.role != UserRole.ADMIN:
        abort(403)
    try:
        admin_actions.change(section, request.form)
        db.session.commit()
    except ValueError as error:
        db.session.rollback()
        return {"error": str(error)}, 400
    except IntegrityError:
        db.session.rollback()
        return {"error": "Mã bài tập, email hoặc số điện thoại đã tồn tại."}, 409
    return {"ok": True}


@app.cli.command("init-db")
def init_db():
    db.create_all()
    admin_actions.init_catalog()
    click.echo("Đã khởi tạo các bảng còn thiếu.")


@app.cli.command("seed-demo")
def seed_demo():
    db.create_all()
    admin_actions.init_catalog()
    try:
        dao.seed_demo()
    except ValueError as error:
        raise click.ClickException(str(error)) from error
    click.echo("Đã thêm dữ liệu mẫu gồm 248 hội viên.")


# Quy định tập luyện
@app.post("/admin/rules")
@login_required
def save_rule():
    if current_user.role != UserRole.ADMIN:
        abort(403)
    days = request.form.get("max_days", type=int)
    if days not in range(1, 8):
        flash("Số ngày tập phải từ 1 đến 7.", "danger")
    else:
        db.session.merge(TrainingRule(id=1, max_days=days))
        db.session.commit()
        flash("Đã lưu quy định tập luyện.", "success")
    return redirect(url_for("admin", section="rules"))


# Đăng xuất
@app.post("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login_view"))


# Lễ tân

# Thu ngân

# Hội viên

# HLV

# Khởi chạy
if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        admin_actions.init_catalog()
    app.run()
