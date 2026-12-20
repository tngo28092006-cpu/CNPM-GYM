import os
from datetime import date, datetime
from sqlalchemy.exc import IntegrityError
import secrets
import click
from dotenv import load_dotenv
from flask import Flask, abort, redirect, render_template, request, session, url_for
from flask_login import LoginManager, current_user, login_required, login_user, logout_user
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash
import dao
import admin_views
import admin_actions
from models import db, User, UserRole, Member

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
        return {"error": "Mã, email hoặc số điện thoại đã tồn tại."}, 409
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


# Tổng quan
@app.get("/admin/data")
@login_required
def admin_data():
    if current_user.role != UserRole.ADMIN:
        abort(403)
    return dao.dashboard(), 200, {"Cache-Control": "no-store"}


# Hội viên
@app.post("/admin/members")
@login_required
def change_member():
    if current_user.role != UserRole.ADMIN:
        abort(403)
    action = request.form.get("action")
    code = request.form.get("code", "").strip()
    if action not in ("create", "update", "delete") or not 1 <= len(code) <= 32:
        return {"error": "Kiểm tra mã hội viên."}, 400
    member = db.session.get(Member, code)
    if action == "create":
        if member:
            return {"error": "Mã hội viên đã tồn tại."}, 409
        member = Member(code=code)
    elif not member:
        return {"error": "Hội viên không còn tồn tại."}, 404

    if action != "delete":
        name = request.form.get("name", "").strip()
        phone = "".join(request.form.get("phone", "").split())
        months = request.form.get("months", type=int)
        try:
            registered = datetime.strptime(request.form.get("registered", ""), "%d/%m/%Y").date()
        except ValueError:
            return {"error": "Nhập ngày theo định dạng dd/mm/yyyy."}, 400
        if not 1 <= len(name) <= 80 or not phone.isdigit() or not 9 <= len(phone) <= 15:
            return {"error": "Kiểm tra họ tên và số điện thoại (9–15 chữ số)."}, 400
        if months not in (1, 3, 6, 12) or not date(1000, 1, 1) <= registered <= dao.today_vn():
            return {"error": "Kiểm tra gói tập và ngày đăng ký (không sau hôm nay)."}, 400
        db.session.add(member)
        member.name, member.phone = name, phone
        member.months, member.registered = months, registered
    try:
        db.session.flush()
        admin_actions.member_info(request.form, member, action == "delete")
        if action == "delete":
            db.session.delete(member)
        verb = {"delete": "Xóa", "update": "Cập nhật", "create": "Thêm"}[action]
        admin_actions.notify(f"{verb} hội viên {code}.")
        db.session.commit()
    except ValueError as error:
        db.session.rollback()
        return {"error": str(error)}, 400
    except IntegrityError:
        db.session.rollback()
        return {"error": "Mã hội viên, email hoặc số điện thoại đã tồn tại."}, 409
    return {"ok": True}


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
