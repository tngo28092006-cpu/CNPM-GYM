import re

from flask_login import current_user
from werkzeug.security import check_password_hash, generate_password_hash

from models import db, Exercise, Member, Plan, TrainingRule



# Gói tập
def init_catalog():
    if db.session.get(TrainingRule, 1) is None:
        db.session.add(TrainingRule(id=1, max_days=7))
    if not Plan.query.first() and not Exercise.query.first():
        exercises = [
            ("Squat", "Chân, mông", "Thanh tạ"), ("Bench Press", "Ngực", "Ghế tập, thanh tạ"),
            ("Lunge", "Chân, mông", "Tạ đơn"), ("Lat Pulldown", "Lưng", "Máy kéo cáp"),
            ("Deadlift", "Lưng, chân", "Thanh tạ"), ("Leg Press", "Chân", "Máy đạp chân"),
            ("Dumbbell Row", "Lưng", "Tạ đơn"), ("Push-up", "Ngực, tay sau", "Không cần"),
        ]
        for i, (name, muscle, equipment) in enumerate(exercises, 1):
            db.session.add(Exercise(code=f"BT_{i:03}", name=name, muscle=muscle,
                                    equipment=equipment, status="Ngừng sử dụng" if i == 6 else "Đang sử dụng"))
    for i, (name, months, price) in enumerate([
        ("Cơ bản", 1, 500000), ("Tiêu chuẩn", 3, 1200000),
        ("Nâng cao", 6, 2000000), ("Cả năm", 12, 3500000)
    ], 1):
        if not Plan.query.filter_by(months=months).first():
            db.session.add(Plan(code=f"GT_{i:02}", name=name, months=months, price=price))
    db.session.commit()


def text(form, key, limit=80):
    value = form.get(key, "").strip()
    if not 0 < len(value) <= limit:
        raise ValueError(f"Vui lòng nhập đủ thông tin, tối đa {limit} ký tự mỗi trường.")
    return value


# Tài khoản
def account(form, phone):
    user = current_user
    email = text(form, "email", 128).lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Email không hợp lệ.")
    if not re.fullmatch(r"[0-9]{9,15}", phone):
        raise ValueError("Số điện thoại cần từ 9 đến 15 chữ số.")
    password = form.get("password", "")
    if password or form.get("confirm"):
        if not 8 <= len(password) <= 128 or password != form.get("confirm"):
            raise ValueError("Mật khẩu cần 8–128 ký tự và xác nhận trùng khớp.")
        user.password_hash = generate_password_hash(password)
    user.email, user.phone = email, phone
    return user


# QTV
def change(section, form):
    if section == "profile":
        if not check_password_hash(current_user.password_hash, form.get("current", "")):
            raise ValueError("Mật khẩu hiện tại không đúng.")
        phone = text(form, "phone")
        if Member.query.filter_by(phone=phone).first():
            raise ValueError("Số điện thoại đã thuộc về hội viên.")
        account(form, phone)
        return

    code = text(form, "code", 32)
    action = form.get("action")
    if action not in ("create", "update", "delete"):
        raise ValueError("Thao tác không hợp lệ.")
    if section == "plans":
        plan = db.session.get(Plan, code)
        price = form.get("price", type=int)
        if not plan or action != "update" or not price or not 0 < price <= 10**12:
            raise ValueError("Kiểm tra mã gói và giá.")
        plan.price = price
    elif section == "moves":
        move = db.session.get(Exercise, code)
        if action == "create":
            if move:
                raise ValueError("Mã bài tập đã tồn tại.")
            move = Exercise(code=code)
            db.session.add(move)
        elif not move:
            raise ValueError("Không tìm thấy bài tập.")
        if action == "delete":
            db.session.delete(move)
        else:
            move.name, move.muscle = text(form, "name"), text(form, "group")
            move.equipment, move.status = text(form, "equipment"), text(form, "status")
            if move.status not in ("Đang sử dụng", "Ngừng sử dụng"):
                raise ValueError("Trạng thái không hợp lệ.")
    else:
        raise ValueError("Mục không hợp lệ.")
