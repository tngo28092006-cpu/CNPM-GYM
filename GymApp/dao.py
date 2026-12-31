from datetime import date, timedelta
from sqlalchemy import event, extract, func, inspect

from GymApp import db, utils
from GymApp.models import Exercise, Invoice, Member, Plan, TrainingRule, User, Workout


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


def next_member_code(number):
    # Dữ liệu mẫu có thể dùng mã khác với ID tài khoản.
    while db.session.get(Member, f"HV_{number:03}") is not None:
        number += 1
    return f"HV_{number:03}"


# Danh mục gói tập và bài tập
def plan_query(q="", duration=""):
    query = Plan.query.filter(Plan.months >= 0)
    months = db.cast(Plan.months, db.String) + " tháng"
    if duration:
        query = query.filter(months == duration)
    if q:
        title = Plan.code + " " + Plan.name + " " + months
        match = title.icontains(q, autoescape=True)
        price = q.replace(".", "").removesuffix("₫").strip()
        if price.isdecimal():
            match = db.or_(match, db.cast(Plan.price, db.String).contains(price))
        query = query.filter(match)
    return query.order_by(Plan.months)


def list_plans():
    return plan_query().all()


def exercise_query(q="", muscle="", status=""):
    query = Exercise.query
    if q:
        title = (Exercise.code + " " + Exercise.name + " " + Exercise.muscle
                 + " " + Exercise.equipment + " " + Exercise.status)
        query = query.filter(title.icontains(q, autoescape=True))
    if muscle:
        query = query.filter_by(muscle=muscle)
    if status:
        query = query.filter_by(status=status)
    return query.order_by(Exercise.code)


def active_exercise_codes(codes):
    return set(db.session.scalars(db.select(Exercise.code).filter(
        Exercise.code.in_(codes), Exercise.status == "Đang sử dụng")))


def filter_values(column):
    return db.session.scalars(db.select(column).distinct().order_by(column)).all()


# Phiếu chờ thanh toán
def get_pending_invoice(member_code, lock=False):
    query = Invoice.query.filter_by(pending_code=member_code)
    return (query.with_for_update() if lock else query).first()


def list_pending_invoices():
    return (Invoice.query.options(db.joinedload(Invoice.member))
            .filter(Invoice.paid_on.is_(None), Invoice.pending_code == Invoice.member_code)
            .order_by(Invoice.id.desc()).all())


# Hạn gói tập
def paid_invoices(member_code):
    return Invoice.query.filter(Invoice.member_code == member_code, Invoice.paid_on.is_not(None),
                                Invoice.valid_until.is_not(None))


def membership_end(member, lock=False):
    query = (paid_invoices(member.code).with_entities(Invoice.valid_until)
             .order_by(Invoice.valid_until.desc(), Invoice.id.desc()))
    last = (query.with_for_update() if lock else query).first()
    return last.valid_until if last else utils.expiry(member.registered, member.months)


# Giới hạn ngày tập theo hội viên
@event.listens_for(db.session, "after_flush")
def check_training_days(session, context):
    weeks = set()
    for item in session.new.union(session.dirty):
        if not isinstance(item, Workout) or item.status == "Đã hủy":
            continue
        # Chỉ kiểm tra khi thêm, chuyển ngày, đổi hội viên hoặc khôi phục buổi tập.
        fields = inspect(item).attrs
        if (item in session.new or fields.day.history.has_changes()
                or fields.member_code.history.has_changes()
                or "Đã hủy" in fields.status.history.deleted):
            monday = item.day - timedelta(days=item.day.weekday())
            weeks.add((item.member_code, monday))
    if not weeks:
        return

    limit = TrainingRule.weekly_limit()
    if limit == 7:
        return

    for code, monday in sorted(weeks):
        days = session.query(Workout.day).filter(
            Workout.member_code == code,
            Workout.day >= monday, Workout.day < monday + timedelta(days=7),
            Workout.status != "Đã hủy"
        ).with_for_update().all()
        if len({row.day for row in days}) > limit:
            raise ValueError(f"Mỗi hội viên được tập tối đa {limit} ngày/tuần.")


# Thống kê từ năm đầu có dữ liệu, luôn có năm trước để đối chiếu.
def first_report_year(today):
    dates = db.session.query(func.min(Member.registered)).union_all(db.session.query(func.min(Invoice.paid_on)))
    return min([today.year - 1] + [day.year for day, in dates if day])


def _monthly_totals(day, total, end):
    month = extract("month", day)
    rows = db.session.query(month, total).filter(day.between(date(end.year, 1, 1), end)).group_by(month)
    values = [0] * 12
    for number, amount in rows:
        values[int(number) - 1] = int(amount)
    return values


def count_active_members(today):
    # Hồ sơ cũ chưa có hóa đơn tính từ ngày đăng ký.
    ends = db.session.query(Invoice.member_code, func.max(Invoice.valid_until).label("end")).filter(
        Invoice.paid_on.is_not(None)).group_by(Invoice.member_code).subquery()
    elapsed = func.datediff(today, Member.registered)
    return db.session.query(func.count(Member.code)).outerjoin(
        ends, ends.c.member_code == Member.code).filter(
        Member.registered <= today,
        db.or_(ends.c.end > today, db.and_(ends.c.end.is_(None), elapsed < Member.months * utils.DAYS_PER_MONTH))
    ).scalar()


def monthly_report(today, year):
    end = min(today, date(year, 12, 31))
    return dict(labels=[f"T{n}" for n in range(1, 13)],
                registrations=_monthly_totals(Member.registered, func.count(Member.code), end),
                revenue=_monthly_totals(Invoice.paid_on, func.sum(Invoice.amount), end),
                active=count_active_members(today))
