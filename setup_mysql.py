"""Chạy một lần tại máy cài MySQL: python setup_mysql.py"""
import json
import os
import secrets

import click
import pymysql
from dotenv import dotenv_values, set_key
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import generate_password_hash

from GymApp import db, ROOT
from GymApp.services import admin
from GymApp.dao import expiry, today_vn
from GymApp.models import Invoice, Member, Payment, Plan, User, UserRole

ENV = ROOT / ".env"
DATA = ROOT / "GymApp" / "data"
USERS = DATA / "users.json"
MEMBERS = DATA / "member.json"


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
def create_users():
    accounts = json.loads(USERS.read_text(encoding="utf-8"))
    pending = []
    for item in accounts:
        role = UserRole(item["role"])
        email = item["email"].strip().lower()
        phone = item["phone"]
        user = User.query.filter_by(email=email).first()
        if user and user.role == role:
            click.echo(f"{email} đã tồn tại, giữ nguyên mật khẩu.")
            continue
        if user or User.query.filter_by(phone=phone).first() or Member.query.filter_by(phone=phone).first():
            raise click.ClickException(f"Kiểm tra vai trò hoặc số điện thoại trùng của {email}.")
        pending.append(User(email=email, phone=phone, role=role))

    if not pending:
        return

    password = click.prompt("Mật khẩu chung cho QTV và nhân viên mới (8–128 ký tự)", type=str, hide_input=True,
                            confirmation_prompt="Nhập lại mật khẩu mẫu")
    if not 8 <= len(password) <= 128:
        raise click.ClickException("Mật khẩu phải có từ 8 đến 128 ký tự.")
    for user in pending:
        user.password_hash = generate_password_hash(password)
        db.session.add(user)
    db.session.commit()
    for user in pending:
        click.echo(f"Đã tạo {user.email} ({user.role.value})")


# Hội viên mẫu, chỉ dùng khi chạy với --demo-members
def create_demo_members():
    members = json.loads(MEMBERS.read_text(encoding="utf-8"))
    created = 0
    for item in members:
        code = item["code"]
        email = item["email"]
        phone = item["phone"]
        member = db.session.get(Member, code)
        if (member and member.user and member.user.role == UserRole.MEMBER
                and member.user.email == email and member.user.phone == phone):
            continue

        existing = User.query.filter((User.email == email) | (User.phone == phone)).first()
        if existing or member or Member.query.filter_by(phone=phone).first():
            raise click.ClickException(f"{code} bị trùng mã, email hoặc số điện thoại. Không ghi đè dữ liệu.")

        user = User(email=email, phone=phone, role=UserRole.MEMBER,
                    password_hash=generate_password_hash("123456"))
        member = Member(code=code, name=item["name"], phone=phone,
                        registered=today_vn(), months=0, user=user, gender=item["gender"],
                        birth_year=item["birth_year"])
        db.session.add(member)
        created += 1

    db.session.commit()
    click.echo(f"Đã thêm {created} hội viên mẫu. Giữ nguyên {len(members) - created} tài khoản cũ.")


# Doanh thu mẫu cho các tài khoản trong member.json
def create_demo_revenue():
    # Mỗi dòng gồm số tháng từ lần đăng ký đầu và thời hạn các gói đã mua.
    history = {
        "HV_901": (11, [12]),
        "HV_902": (10, [6, 6]),
        "HV_903": (9, [3, 3, 3, 3]),
        "HV_904": (8, [6, 3]),
        "HV_905": (7, [12]),
        "HV_906": (6, [1, 3, 1]),
        "HV_907": (5, [1, 1, 3, 6]),
        "HV_908": (4, [3, 1]),
        "HV_909": (2, [1, 1, 1]),
        "HV_910": (0, [12]),
    }
    today = today_vn()
    plans = {plan.months: plan for plan in Plan.query.all()}
    count = total = 0
    for item in json.loads(MEMBERS.read_text(encoding="utf-8")):
        code = item["code"]
        if code not in history:
            continue
        member = Member.query.filter_by(code=code).with_for_update().first()
        if (not member or not member.user or member.user.role != UserRole.MEMBER
                or member.user.email != item["email"] or member.user.phone != item["phone"]
                or member.phone != item["phone"] or member.name != item["name"]):
            click.echo(f"Bỏ qua {code} vì chưa có hồ sơ mẫu khớp.")
            continue
        if (member.months or Invoice.query.filter_by(member_code=code).first()
                or Payment.query.filter_by(member_code=code).first()):
            click.echo(f"Bỏ qua {code} vì đã có gói tập, phiếu hoặc giao dịch.")
            continue

        months_ago, purchases = history[code]
        # Phân bổ giao dịch theo tháng dương lịch, tính hạn gói theo số ngày.
        day = min(today.day, int(code[-2:]) + 3)
        end = None
        for months in purchases:
            year_offset, month = divmod(today.month - 1 - months_ago, 12)
            paid_on = today.replace(year=today.year + year_offset, month=month + 1, day=day)
            if end is None:
                member.registered = paid_on
            plan = plans.get(months)
            if not plan or paid_on > today:
                raise click.ClickException(f"Kiểm tra gói và ngày thanh toán mẫu của {code}.")
            payment = Payment(member_code=code, amount=plan.price, paid_on=paid_on)
            db.session.add(payment)
            db.session.flush()
            end = expiry(paid_on, months, end)
            db.session.add(Invoice(member_code=code, member_name=member.name,
                                   plan_name=plan.name, months=months, amount=plan.price,
                                   created=paid_on, payment_id=payment.id,
                                   confirmed_by=Invoice.DEMO, valid_until=end))
            member.months = months
            months_ago -= months
            count += 1
            total += plan.price
    db.session.commit()
    click.echo(f"Đã thêm {count} hóa đơn mẫu, tổng {admin.money(total)}.")


@click.command()
@click.option("--merge-members", is_flag=True, help="Gộp hồ sơ và HLV vào bảng hội viên.")
@click.option("--demo-revenue", is_flag=True, help="Thêm lịch sử thanh toán cho 10 hội viên mẫu.")
@click.option("--demo-members", is_flag=True, help="Thêm hội viên mẫu cho bản demo cục bộ.")
@click.option("--port", type=click.IntRange(1, 65535), default=3306)
def setup(port, demo_members, demo_revenue, merge_members):
    try:
        os.environ["DATABASE_URL"] = configure_mysql(port)
        from index import app

        with app.app_context():
            if db.engine.dialect.name != "mysql":
                raise click.ClickException("Ứng dụng chưa kết nối MySQL.")
            legacy = {"gym_member_info", "gym_member_trainers"} & set(inspect(db.engine).get_table_names())
            if legacy and not merge_members:
                raise click.ClickException("Dừng Flask và chạy python setup_mysql.py --merge-members trước.")
            if legacy:
                from GymApp.services.merge_members import merge_members as migrate
                password = click.prompt("Mật khẩu root MySQL", hide_input=True, show_default=False, default="")
                engine = create_engine(db.engine.url.set(username="root", password=password))
                try:
                    migrate(engine)
                finally:
                    engine.dispose()
            db.create_all()
            if merge_members:
                click.echo("Bảng gym_members đã sẵn sàng.")
                return
            admin.init_catalog()
            if not demo_revenue or demo_members:
                create_users()
            if demo_members:
                create_demo_members()
            if demo_revenue:
                create_demo_revenue()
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
