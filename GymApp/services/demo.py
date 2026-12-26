"""Dữ liệu minh họa, chỉ nạp khi được yêu cầu."""
import json
from datetime import date

import click
from flask.cli import with_appcontext
from werkzeug.security import check_password_hash, generate_password_hash

from GymApp import ROOT, db
from GymApp.dao import expiry, today_vn
from GymApp.models import Invoice, Member, Payment, Plan, User, UserRole, init_db
from GymApp.services.admin import money

MEMBERS = ROOT / "GymApp/data/member.json"


# Nhận diện hội viên mẫu theo mã, số điện thoại và các email đã dùng.
def matches_demo(member, item):
    emails = [item["email"], f"nptgym261demo{item['code'][3:]}@gmail.com"]
    number = int(item["code"][3:]) - 900
    if 1 <= number <= 10:
        emails.append(f"hv{number:02}@nptgym.test")
    return (member and member.user and member.user.role == UserRole.MEMBER
            and member.user.email in emails and member.user.phone == item["phone"]
            and member.phone == item["phone"])


# Hội viên mẫu, chỉ dùng khi chạy với --members hoặc --update-accounts
def create_demo_members(update_accounts=False):
    members = json.loads(MEMBERS.read_text(encoding="utf-8"))
    trainers = {u.email: u.id for u in User.query.filter_by(role=UserRole.TRAINER)}
    created = updated = 0
    for item in members:
        code = item["code"]
        email = item["email"]
        phone = item["phone"]
        member = db.session.get(Member, code)
        if matches_demo(member, item):
            if update_accounts:
                existing = User.query.filter_by(email=email).first()
                if existing and existing.id != member.user_id:
                    db.session.rollback()
                    raise click.ClickException(f"{email} đã thuộc về tài khoản khác.")
                user = member.user
                if user.email != email or not check_password_hash(user.password_hash, item["password"]):
                    user.email = email
                    user.password_hash = generate_password_hash(item["password"])
                    updated += 1
            continue

        existing = User.query.filter((User.email == email) | (User.phone == phone)).first()
        if existing or member or Member.query.filter_by(phone=phone).first():
            db.session.rollback()
            raise click.ClickException(f"{code} bị trùng mã, email hoặc số điện thoại. Không ghi đè dữ liệu.")

        user = User(email=email, phone=phone, role=UserRole.MEMBER,
                    password_hash=generate_password_hash(item["password"]))
        member = Member(code=code, name=item["name"], phone=phone,
                        registered=date.fromisoformat(item["registered"]), months=0, user=user, gender=item["gender"],
                        birth_year=item["birth_year"], trainer_id=trainers.get(item["trainer"]))
        db.session.add(member)
        created += 1

    db.session.commit()
    click.echo(f"Đã thêm {created} hội viên mẫu. Cập nhật {updated} tài khoản cũ. "
               f"Giữ nguyên {len(members) - created - updated} tài khoản.")


# Doanh thu mẫu cho các tài khoản trong member.json
def create_demo_revenue():
    today = today_vn()
    plans = {plan.months: plan for plan in Plan.query.all()}
    count = total = 0
    for item in json.loads(MEMBERS.read_text(encoding="utf-8")):
        code = item["code"]
        member = Member.query.filter_by(code=code).with_for_update().first()
        if not matches_demo(member, item) or member.name != item["name"]:
            click.echo(f"Bỏ qua {code} vì chưa có hồ sơ mẫu khớp.")
            continue
        if (member.months or Invoice.query.filter_by(member_code=code).first()
                or Payment.query.filter_by(member_code=code).first()):
            click.echo(f"Bỏ qua {code} vì đã có gói tập, phiếu hoặc giao dịch.")
            continue

        plan = plans.get(item["months"])
        start = date.fromisoformat(item["registered"])
        if not plan or start > today:
            raise click.ClickException(f"Kiểm tra gói và ngày đăng ký của {code}.")
        member.registered = start
        if not item["paid"]:
            db.session.add(Invoice(member_code=code, member_name=member.name,
                                   pending_code=code, created=start, plan_name=plan.name,
                                   months=plan.months, amount=plan.price))
            continue

        end = None
        for day in [item["registered"], *item["renewals"]]:
            paid_on = date.fromisoformat(day)
            if not start <= paid_on <= today:
                raise click.ClickException(f"Kiểm tra ngày thanh toán mẫu của {code}.")
            payment = Payment(member_code=code, amount=plan.price, paid_on=paid_on)
            db.session.add(payment)
            db.session.flush()
            end = expiry(paid_on, plan.months, end)
            db.session.add(Invoice(member_code=code, member_name=member.name,
                                   plan_name=plan.name, months=plan.months, amount=plan.price,
                                   created=paid_on, payment_id=payment.id,
                                   confirmed_by=Invoice.DEMO, valid_until=end))
            member.months = plan.months
            count += 1
            total += plan.price
    db.session.commit()
    click.echo(f"Đã thêm {count} hóa đơn mẫu, tổng {money(total)}.")


@click.command("seed-demo")
@click.option("--members", is_flag=True, help="Thêm hội viên từ member.json.")
@click.option("--revenue", is_flag=True, help="Thêm doanh thu cho hội viên mẫu.")
@click.option("--update-accounts", is_flag=True, help="Đồng bộ email và mật khẩu của hội viên mẫu từ member.json.")
@with_appcontext
def seed_demo(members, revenue, update_accounts):
    """Nạp dữ liệu thử nghiệm."""
    init_db()
    if not (members or revenue or update_accounts):
        members = revenue = True
    if members or update_accounts:
        create_demo_members(update_accounts=update_accounts)
    if revenue:
        create_demo_revenue()
