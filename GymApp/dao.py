from datetime import date, datetime, timedelta, timezone
from werkzeug.security import check_password_hash
from sqlalchemy import event, inspect

from GymApp import db
from GymApp.models import User, Member, Workout, Payment, TrainingRule, Invoice


# Đăng nhập
def get_user_by_id(user_id):
    return db.session.get(User, int(user_id))


def auth_user(username, password):
    key = username.strip().lower()
    user = User.query.filter((User.email == key) | (User.phone == key)).first()
    if user and check_password_hash(user.password_hash, password):
        return user


def now_vn():
    return datetime.now(timezone(timedelta(hours=7)))


def today_vn():
    return now_vn().date()


# Mỗi tháng tập có 30 ngày. Ngày hết hạn là ngày đầu tiên không còn được tập.
def expiry(start, months, previous_end=None):
    if previous_end and previous_end > start:
        start = previous_end
    return start + timedelta(days=30 * months)


# Hạn gói tập
def membership_end(member):
    end = db.session.query(db.func.max(Invoice.valid_until)).filter_by(member_code=member.code).scalar()
    return end or expiry(member.registered, member.months)


# Giới hạn ngày tập theo hội viên
@event.listens_for(db.session, "after_flush")
def check_training_days(session, context):
    workouts = []
    for item in session.new.union(session.dirty):
        if not isinstance(item, Workout) or item.status == "Đã hủy":
            continue
        # Chỉ kiểm tra khi thêm, chuyển ngày, đổi hội viên hoặc khôi phục buổi tập.
        fields = inspect(item).attrs
        if (item in session.new or fields.day.history.has_changes()
                or fields.member_code.history.has_changes()
                or "Đã hủy" in fields.status.history.deleted):
            workouts.append(item)
    if not workouts:
        return

    limit = TrainingRule.weekly_limit()
    if limit == 7:
        return

    for workout in workouts:
        monday = workout.day - timedelta(days=workout.day.weekday())
        next_monday = monday + timedelta(days=7)
        days = session.query(Workout.day).filter(
            Workout.member_code == workout.member_code,
            Workout.day >= monday, Workout.day < next_monday,
            Workout.status != "Đã hủy"
        ).with_for_update().all()
        if len({row.day for row in days}) > limit:
            raise ValueError(f"Mỗi hội viên được tập tối đa {limit} ngày/tuần.")


# Thống kê
def monthly_report(year):
    today = today_vn()
    first = date(year, 1, 1)
    last = min(date(year, 12, 31), today)
    labels = [f"T{n}" for n in range(1, 13)]
    registrations = [0] * 12
    revenue = [0] * 12
    active = 0
    ends = dict(db.session.query(Invoice.member_code, db.func.max(Invoice.valid_until))
                .group_by(Invoice.member_code).all())
    for code, start, months in db.session.query(Member.code, Member.registered, Member.months):
        if first <= start <= last:
            registrations[start.month - 1] += 1
        if start <= today < (ends.get(code) or expiry(start, months)):
            active += 1

    demo_total = 0
    payments = db.session.query(Payment.paid_on, Payment.amount, Invoice.confirmed_by).outerjoin(
        Invoice, Invoice.payment_id == Payment.id
    ).filter(Payment.paid_on.between(first, last))
    for day, amount, confirmed_by in payments:
        revenue[day.month - 1] += amount
        if confirmed_by == Invoice.DEMO:
            demo_total += amount

    return dict(labels=labels, registrations=registrations, revenue=revenue,
                active=active, demo_total=demo_total)
