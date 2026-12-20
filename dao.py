from calendar import monthrange
from datetime import date, datetime, timedelta, timezone, time
from werkzeug.security import check_password_hash
from models import User, db, Member, Workout, Payment


# Đăng nhập
def get_user_by_id(user_id):
    return db.session.get(User, int(user_id))


def auth_user(username, password):
    key = username.strip().lower()
    user = User.query.filter((User.email == key) | (User.phone == key)).first()
    if user and check_password_hash(user.password_hash, password):
        return user

# QTV

# Lễ tân

# Thu ngân

# Hội viên

# HLV


def today_vn():
    return datetime.now(timezone(timedelta(hours=7))).date()


def expiry(start, months):
    year, month = divmod(start.month - 1 + months, 12)
    year += start.year
    month += 1
    return date(year, month, min(start.day, monthrange(year, month)[1]))


# Tổng quan
def dashboard():
    today = today_vn()
    members = []
    for m in Member.query.order_by(Member.registered.desc(), Member.code.desc()):
        active = m.registered <= today < expiry(m.registered, m.months)
        members.append([m.code, m.name, m.phone, f"{m.months} tháng",
                        m.registered.strftime("%d/%m/%Y"), "Hoạt động" if active else "Hết hạn"])

    schedule = schedule_for(today)
    start = today - timedelta(days=6)
    first = today.replace(day=1)
    daily = dict(db.session.query(Payment.paid_on, db.func.sum(Payment.amount))
                 .filter(Payment.paid_on.between(min(start, first), today))
                 .group_by(Payment.paid_on).all())
    week = [start + timedelta(days=i) for i in range(7)]
    return dict(members=members, schedule=schedule, today=today.strftime("%d/%m/%Y"),
                month=int(sum(v for d, v in daily.items() if d >= first)),
                week=[[d.strftime("%d/%m"), int(daily.get(d, 0))] for d in week])


# Lịch tập
def schedule_for(day):
    sessions = (db.session.query(Workout, Member.name)
                .join(Member, Member.code == Workout.member_code)
                .filter(Workout.day == day, Workout.status != "Đã hủy")
                .order_by(Workout.starts, Workout.id))
    return [[w.starts.strftime("%H:%M"), name, w.trainer, w.status] for w, name in sessions]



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
