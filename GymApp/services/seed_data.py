"""Dữ liệu minh họa, chỉ nạp khi được yêu cầu."""
import json
from datetime import date

import click
from flask.cli import with_appcontext

from GymApp import ROOT, db, utils
from GymApp.models import Invoice, Member, Plan, User, UserRole, init_db


@click.command("seed-demo")
@with_appcontext
def seed_demo():
    """Nạp hội viên và doanh thu mẫu."""
    init_db()
    members = json.loads((ROOT / "GymApp/data/member.json").read_text(encoding="utf-8"))
    trainers = {u.email: u.id for u in User.query.filter_by(role=UserRole.TRAINER)}
    plans = {plan.months: plan for plan in Plan.query.all()}
    today = utils.today_vn()
    created = count = total = 0

    for item in members:
        code, email, phone = item["code"], item["email"], item["phone"]
        member = Member.query.filter_by(code=code).with_for_update().first()
        # Không ghi đè hồ sơ hoặc mật khẩu đã có.
        if not (member and member.user and member.user.role == UserRole.MEMBER
                and member.user.email == email and member.user.phone == phone and member.phone == phone):
            existing = User.query.filter((User.email == email) | (User.phone == phone)).first()
            if existing or member or Member.query.filter_by(phone=phone).first():
                raise click.ClickException(f"{code} bị trùng mã, email hoặc số điện thoại. Không ghi đè dữ liệu.")

            user = User(email=email, phone=phone, role=UserRole.MEMBER)
            user.set_password(item["password"])
            member = Member(code=code, name=item["name"], phone=phone,
                            registered=date.fromisoformat(item["registered"]), months=0, user=user,
                            gender=item["gender"], birth_year=item["birth_year"], trainer_id=trainers.get(item["trainer"]))
            db.session.add(member)
            created += 1

        if member.name != item["name"] or member.months or Invoice.query.filter_by(member_code=code).first():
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
            end = utils.expiry(paid_on, plan.months, end)
            db.session.add(Invoice(member_code=code, member_name=member.name,
                                   plan_name=plan.name, months=plan.months, amount=plan.price,
                                   created=paid_on, paid_on=paid_on,
                                   confirmed_by=Invoice.DEMO, valid_until=end))
            member.months = plan.months
            count += 1
            total += plan.price

    db.session.commit()
    click.echo(f"Đã thêm {created} hội viên và {count} hóa đơn mẫu, tổng {utils.money(total)}.")
