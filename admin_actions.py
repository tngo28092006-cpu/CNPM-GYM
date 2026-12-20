from datetime import datetime, timedelta, timezone
import re

from flask_login import current_user
from werkzeug.security import check_password_hash, generate_password_hash

from models import db, Employee, Exercise, Member, MemberInfo, Notice, Plan, User, UserRole, Workout

ROLES = {"trainers": UserRole.TRAINER, "staff": UserRole.RECEPTIONIST,
         "cashiers": UserRole.CASHIER}
LABELS = {"trainers": "HLV", "staff": "lễ tân", "cashiers": "thu ngân",
          "members": "hội viên", "moves": "bài tập", "plans": "gói tập"}


# Gói tập
def init_catalog():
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


# Thông báo
def notify(message):
    now = datetime.now(timezone(timedelta(hours=7))).replace(tzinfo=None)
    for admin in User.query.filter_by(role=UserRole.ADMIN):
        db.session.add(Notice(admin_id=admin.id, created=now, message=message))


def text(form, key, limit=80):
    value = form.get(key, "").strip()
    if not 0 < len(value) <= limit:
        raise ValueError(f"Vui lòng nhập đủ thông tin, tối đa {limit} ký tự mỗi trường.")
    return value


# Tài khoản
def account(form, role, phone, user=None):
    email = text(form, "email", 128).lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Email không hợp lệ.")
    if not re.fullmatch(r"[0-9]{9,15}", phone):
        raise ValueError("Số điện thoại cần từ 9 đến 15 chữ số.")
    password = form.get("password", "")
    if user is None:
        user = User(role=role)
        db.session.add(user)
    elif user.role != role:
        raise ValueError("Vai trò tài khoản không phù hợp.")
    if not user.id or password or form.get("confirm"):
        if not 8 <= len(password) <= 128 or password != form.get("confirm"):
            raise ValueError("Mật khẩu cần 8–128 ký tự và xác nhận trùng khớp.")
        user.password_hash = generate_password_hash(password)
    user.email, user.phone = email, phone
    return user


# Hội viên
def member_info(form, member, deleting):
    info = db.session.get(MemberInfo, member.code)
    if deleting:
        if info:
            if info.user and info.user.role == UserRole.MEMBER:
                db.session.delete(info.user)
            db.session.delete(info)
            db.session.flush()
        return
    if not info:
        info = MemberInfo(code=member.code)
        db.session.add(info)
    if "gender" in form:
        info.gender = form["gender"]
        if info.gender not in ("", "Nam", "Nữ", "Khác"):
            raise ValueError("Giới tính không hợp lệ.")
    if "birth_year" in form:
        year = form.get("birth_year", type=int)
        if form["birth_year"] and (not year or not 1900 <= year <= datetime.now().year):
            raise ValueError("Năm sinh không hợp lệ.")
        info.birth_year = year
    if form.get("email") or form.get("password") or form.get("confirm") or info.user:
        info.user = account(form, UserRole.MEMBER, member.phone, info.user)
    elif User.query.filter_by(phone=member.phone).first():
        raise ValueError("Số điện thoại đã được dùng cho một tài khoản.")


# Nhân viên
def employee(form, section, code, action, name):
    role = ROLES[section]
    item = db.session.get(Employee, code)
    if action == "create":
        if item:
            raise ValueError("Mã nhân viên đã tồn tại.")
        item = Employee(code=code)
    elif not item or item.user.role != role:
        raise ValueError("Không tìm thấy nhân viên đúng vai trò.")
    if role == UserRole.TRAINER and action != "create":
        linked = Workout.query.filter_by(trainer=item.name)
        if action == "delete" and linked.first():
            raise ValueError("HLV còn lịch tập liên kết. Hãy xử lý lịch trước khi xóa.")
        if action == "update" and name != item.name:
            linked.update({Workout.trainer: name})
    if action == "delete":
        db.session.delete(item)
        db.session.delete(item.user)
        return
    if role == UserRole.TRAINER:
        conflict = Employee.query.join(User).filter(
            User.role == role, Employee.name == name, Employee.code != code).first()
        if conflict:
            raise ValueError("Tên HLV đã dùng trong lịch tập. Vui lòng thêm tên phân biệt.")
    phone = "".join(text(form, "phone").split())
    if Member.query.filter_by(phone=phone).first():
        raise ValueError("Số điện thoại đã thuộc về hội viên.")
    item.user = account(form, role, phone, item.user)
    item.name = name
    db.session.add(item)


# QTV
def change(section, form):
    if section == "notices":
        Notice.query.filter_by(admin_id=current_user.id, seen=False).update({"seen": True})
        return
    if section == "profile":
        if not check_password_hash(current_user.password_hash, form.get("current", "")):
            raise ValueError("Mật khẩu hiện tại không đúng.")
        phone = text(form, "phone")
        if Member.query.filter_by(phone=phone).first():
            raise ValueError("Số điện thoại đã thuộc về hội viên.")
        account(form, UserRole.ADMIN, phone, current_user)
        db.session.add(Notice(admin_id=current_user.id, message="Đã cập nhật tài khoản quản trị.",
                              created=datetime.now(timezone(timedelta(hours=7))).replace(tzinfo=None)))
        return

    code = text(form, "code", 32)
    action = form.get("action")
    verbs = {"create": "Thêm", "update": "Cập nhật", "delete": "Xóa"}
    if action not in verbs:
        raise ValueError("Thao tác không hợp lệ.")
    if section == "plans":
        plan = db.session.get(Plan, code)
        price = form.get("price", type=int)
        if not plan or action != "update" or not price or not 0 < price <= 10**12:
            raise ValueError("Kiểm tra mã gói và giá.")
        plan.price = price
    elif section in ROLES:
        employee(form, section, code, action, text(form, "name") if action != "delete" else None)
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
    notify(f"{verbs[action]} {LABELS[section]} {code}.")
