from calendar import monthrange
from datetime import date, datetime, timedelta, timezone, time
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


# Dữ liệu mẫu
def seed_demo():
    if Member.query.first() or Workout.query.first() or Payment.query.first():
        raise ValueError("Đã có dữ liệu. Không thêm mẫu.")
    today = today_vn()
    names = ["Nguyễn An", "Trần Bình", "Lê Chi", "Phạm Duy", "Võ Hà", "Đỗ Khánh",
             "Bùi Linh", "Đặng Minh"]
    for i in range(248):
        number = 248 - i
        m = Member(code=f"HV_{number:03}", name=names[i] if i < len(names) else f"Hội viên {number:03}",
                   phone=f"0900000{number:03}", months=(3, 6, 1, 12)[i % 4],
                   registered=today - timedelta(days=i % 25 if i < 196 else 400))
        if i < 12:
            m.sessions.append(Workout(day=today, starts=time(8+i),
                                      trainer=("Minh Khang", "Thanh Mai")[i % 2],
                                      status="Đã xác nhận"))
        db.session.add(m)
    for i, amount in enumerate([500000, 1200000, 2000000, 3500000, 500000, 1200000, 500000]):
        db.session.add(Payment(paid_on=today-timedelta(days=i), amount=amount,
                               member_code=f"HV_{248-i}"))
    db.session.commit()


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
def report_years():
    current = today_vn().year
    years = set(range(current - 4, current + 1))
    for column in (Member.registered, Payment.paid_on):
        for year, in db.session.query(db.extract("year", column)).distinct():
            if year <= current:
                years.add(int(year))
    return sorted(years, reverse=True)


def monthly_report(year, month=0):
    today = today_vn()
    if month:
        size = monthrange(year, month)[1]
        first, last = date(year, month, 1), date(year, month, size)
        labels = [f"{day:02}/{month:02}" for day in range(1, size + 1)]
    else:
        size = 12
        first, last = date(year, 1, 1), date(year, 12, 31)
        labels = [f"T{n}" for n in range(1, 13)]
    last = min(last, today)
    registrations = [0] * size
    revenue = [0] * size
    active = 0
    ends = dict(db.session.query(Invoice.member_code, db.func.max(Invoice.valid_until))
                .group_by(Invoice.member_code).all())
    for code, start, months in db.session.query(Member.code, Member.registered, Member.months):
        if first <= start <= last:
            registrations[(start.day if month else start.month) - 1] += 1
        if start <= today < (ends.get(code) or expiry(start, months)):
            active += 1

    demo_total = 0
    payments = db.session.query(Payment.paid_on, Payment.amount, Invoice.confirmed_by).outerjoin(
        Invoice, Invoice.payment_id == Payment.id
    ).filter(Payment.paid_on.between(first, last))
    for day, amount, confirmed_by in payments:
        revenue[(day.day if month else day.month) - 1] += amount
        if confirmed_by == Invoice.DEMO:
            demo_total += amount

    return dict(labels=labels, registrations=registrations, revenue=revenue,
                active=active, demo_total=demo_total)
