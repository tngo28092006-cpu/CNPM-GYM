import re

from flask import abort, render_template, request
from flask_login import current_user
from werkzeug.security import check_password_hash, generate_password_hash

from GymApp import dao, db
from GymApp.models import Exercise, Member, Plan, TrainingRule, WorkoutExercise


# QTV
SECTIONS = {
    "stats": ("Thống kê", "bar-chart-line", "Hội viên và doanh thu theo tháng hoặc năm."),
    "plans": ("Gói tập", "credit-card", "Cập nhật giá theo thời hạn gói tập."),
    "moves": ("Bài tập", "activity", "Thêm, sửa hoặc xóa bài tập trong danh mục."),
    "rules": ("Quy định", "calendar-week", "Giới hạn số ngày tập mỗi tuần của hội viên."),
}

HEADERS = {
    "plans": ["Mã gói", "Tên gói tập", "Thời hạn", "Giá (VNĐ)", "Mô tả", "Trạng thái"],
    "moves": ["Mã bài tập", "Tên bài tập", "Nhóm cơ", "Dụng cụ", "Trạng thái"],
}


def money(amount):
    return f"{amount:,} ₫".replace(",", ".")


# Danh mục
def records(section):
    if section == "moves":
        return [[e.code, e.name, e.muscle, e.equipment, e.status]
                for e in Exercise.query.order_by(Exercise.code)]
    if section == "plans":
        return [[p.code, p.name, f"{p.months} tháng", money(p.price), "Tập tự do", "Đang hoạt động"]
                for p in Plan.query.order_by(Plan.months)]


# Trang quản trị
def admin_page():
    section = request.args.get("section", "stats")
    if section not in SECTIONS:
        abort(404)
    today = dao.today_vn()
    context = dict(section=section, sections=SECTIONS, headers=HEADERS,
                   today=today.strftime("%d/%m/%Y"))

    if section == "stats":
        try:
            year = int(request.args.get("year", today.year))
            month = int(request.args.get("month", 0))
        except ValueError:
            abort(400)
        if not 1000 <= year <= today.year or not 0 <= month <= 12:
            abort(400)
        years = sorted(set(dao.report_years()) | {year}, reverse=True)
        return render_template("admin/index.html", **context, year=year, years=years, month=month,
                               report=dao.monthly_report(year, month), money=money)

    if section == "rules":
        return render_template("admin/index.html", **context, max_days=TrainingRule.weekly_limit())

    rows = records(section)
    columns = (2, 4) if section == "moves" else (2,)
    filters = {i: sorted({row[i] for row in rows}) for i in columns}
    query = request.args.get("q", "").strip()
    rows = [row for row in rows if query.casefold() in " ".join(row).casefold()
            and all(request.args.get(f"f{i}") in (None, "", row[i]) for i in columns)]
    pages = max(1, (len(rows) + 7) // 8)
    page = min(pages, max(1, request.args.get("page", 1, type=int)))
    params = {f"f{i}": request.args.get(f"f{i}", "") for i in columns}
    return render_template("admin/index.html", **context, rows=rows[(page-1)*8:page*8],
                           total=len(rows), filters=filters, query=query,
                           page=page, pages=pages, params=params)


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
            if WorkoutExercise.query.filter_by(exercise_code=code).first():
                raise ValueError("Bài tập đã có trong lịch. Hãy chuyển sang Ngừng sử dụng.")
            db.session.delete(move)
        else:
            move.name, move.muscle = text(form, "name"), text(form, "group")
            move.equipment, move.status = text(form, "equipment"), text(form, "status")
            if move.status not in ("Đang sử dụng", "Ngừng sử dụng"):
                raise ValueError("Trạng thái không hợp lệ.")
    else:
        raise ValueError("Mục không hợp lệ.")
