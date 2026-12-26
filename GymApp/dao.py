from datetime import date, datetime, timedelta, timezone
from sqlalchemy import case, event, extract, func, inspect

from GymApp import db
from GymApp.models import User, Member, Workout, Payment, TrainingRule, Invoice, Plan


# Đăng nhập
def get_user_by_id(user_id):
    return db.session.get(User, int(user_id))


def auth_user(username, password):
    key = username.strip().lower()
    user = User.query.filter((User.email == key) | (User.phone == key)).first()
    if user and user.check_password(password):
        return user


def now_vn():
    return datetime.now(timezone(timedelta(hours=7)))


def today_vn():
    return now_vn().date()


# Danh sách gói tập, sắp xếp theo thời hạn
def list_plans(min_months=0):
    return Plan.query.filter(Plan.months >= min_months).order_by(Plan.months).all()


# Mỗi tháng tập có 30 ngày. Ngày hết hạn là ngày đầu tiên không còn được tập.
def expiry(start, months, previous_end=None):
    if previous_end and previous_end > start:
        start = previous_end
    return start + timedelta(days=30 * months)


# Hạn gói tập
def membership_end(member):
    end = db.session.query(func.max(Invoice.valid_until)).filter(
        Invoice.member_code == member.code, Invoice.payment_id.is_not(None)).scalar()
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
    registrations = [0] * 12
    revenue = [0] * 12

    month = extract("month", Member.registered)
    rows = db.session.query(month, func.count(Member.code)).filter(
        Member.registered.between(first, last)).group_by(month).all()
    for number, count in rows:
        registrations[int(number) - 1] = count

    month = extract("month", Payment.paid_on)
    demo_amount = case((Invoice.confirmed_by == Invoice.DEMO, Payment.amount), else_=0)
    rows = db.session.query(month, func.sum(Payment.amount), func.sum(demo_amount)).outerjoin(
        Invoice, Invoice.payment_id == Payment.id
    ).filter(Payment.paid_on.between(first, last)).group_by(month).all()
    demo_total = 0
    for number, amount, sample in rows:
        revenue[int(number) - 1] = int(amount)
        demo_total += int(sample)

    # Hạn gói từ hóa đơn đã thu; hồ sơ cũ chưa có hóa đơn tính 30 ngày/tháng.
    ends = db.session.query(Invoice.member_code, func.max(Invoice.valid_until).label("end")).filter(
        Invoice.payment_id.is_not(None)).group_by(Invoice.member_code).subquery()
    if db.engine.dialect.name == "sqlite":
        elapsed = func.julianday(today) - func.julianday(Member.registered)
    else:
        elapsed = func.datediff(today, Member.registered)
    active = db.session.query(func.count(Member.code)).outerjoin(
        ends, ends.c.member_code == Member.code).filter(
        Member.registered <= today,
        db.or_(ends.c.end > today, db.and_(ends.c.end.is_(None), elapsed < Member.months * 30))
    ).scalar()

    return dict(labels=[f"T{n}" for n in range(1, 13)], registrations=registrations,
                revenue=revenue, active=active, demo_total=demo_total)
