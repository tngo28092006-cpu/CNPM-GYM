from datetime import date, timedelta
from sqlalchemy import event, extract, func, inspect

from GymApp import db, utils
from GymApp.models import Exercise, Invoice, Member, Payment, Plan, TrainingRule, User, Workout


# Đăng nhập
def get_user_by_id(user_id):
    return db.session.get(User, int(user_id))


def auth_user(username, password):
    key = username.strip().lower()
    user = User.query.filter((User.email == key) | (User.phone == key)).first()
    if user and user.check_password(password):
        return user


# Hồ sơ hội viên và danh sách hội viên được phân công cho HLV
def get_member_by_user(user_id, required=False):
    query = Member.query.filter_by(user_id=user_id)
    return query.first_or_404() if required else query.first()


def list_members(trainer_id):
    return Member.query.filter_by(trainer_id=trainer_id).order_by(Member.name).all()


# Danh mục gói tập và bài tập
def list_plans():
    return Plan.query.filter(Plan.months >= 0).order_by(Plan.months).all()


def list_exercises(active_only=False):
    query = Exercise.query
    if active_only:
        query = query.filter_by(status="Đang sử dụng")
    return query.order_by(Exercise.code).all()


# Phiếu chờ thanh toán
def get_pending_invoice(member_code, lock=False):
    query = Invoice.query.filter_by(pending_code=member_code)
    return (query.with_for_update() if lock else query).first()


def list_pending_invoices():
    return (Invoice.query.options(db.joinedload(Invoice.member))
            .filter(Invoice.payment_id.is_(None), Invoice.pending_code == Invoice.member_code)
            .order_by(Invoice.id.desc()).all())


# Hạn gói tập
def membership_end(member):
    end = db.session.query(func.max(Invoice.valid_until)).filter(
        Invoice.member_code == member.code, Invoice.payment_id.is_not(None)).scalar()
    return end or utils.expiry(member.registered, member.months)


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
    today = utils.today_vn()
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
    rows = db.session.query(month, func.sum(Payment.amount)).filter(
        Payment.paid_on.between(first, last)).group_by(month).all()
    for number, amount in rows:
        revenue[int(number) - 1] = int(amount)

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
                revenue=revenue, active=active)
