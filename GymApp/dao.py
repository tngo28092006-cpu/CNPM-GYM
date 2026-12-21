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

def today_vn():
    return datetime.now(timezone(timedelta(hours=7))).date()


def expiry(start, months):
    year, month = divmod(start.month - 1 + months, 12)
    year += start.year
    month += 1
    return date(year, month, min(start.day, monthrange(year, month)[1]))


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
        ).distinct().count()
        if days > limit:
            raise ValueError(f"Mỗi hội viên được tập tối đa {limit} ngày/tuần.")


# Thống kê
def monthly_report(year):
    today = today_vn()
    registrations = [0] * 12
    revenue = [0] * 12
    active = 0
    ends = dict(db.session.query(Invoice.member_code, db.func.max(Invoice.valid_until))
                .group_by(Invoice.member_code).all())
    for code, start, months in db.session.query(Member.code, Member.registered, Member.months):
        if start.year == year and start <= today:
            registrations[start.month - 1] += 1
        if start <= today < (ends.get(code) or expiry(start, months)):
            active += 1

    first = date(year, 1, 1)
    last = min(today, date(year, 12, 31))
    for day, amount in db.session.query(Payment.paid_on, Payment.amount).filter(
            Payment.paid_on.between(first, last)):
        revenue[day.month - 1] += amount

    return dict(registrations=registrations, revenue=revenue, active=active)
