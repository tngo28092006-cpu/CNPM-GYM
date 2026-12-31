from datetime import date

from flask import abort, render_template, request

from GymApp import dao, db, utils
from GymApp.models import Exercise, Plan, TrainingRule, WorkoutExercise


# QTV
SECTIONS = {
    "stats": ("Thống kê", "bar-chart-line", "Hội viên và doanh thu theo tháng."),
    "plans": ("Gói tập", "credit-card", "Cập nhật giá theo thời hạn gói tập."),
    "moves": ("Bài tập", "activity", "Thêm, sửa hoặc xóa bài tập trong danh mục."),
    "rules": ("Quy định", "calendar-week", "Giới hạn số ngày tập mỗi tuần của hội viên."),
}

HEADERS = {
    "plans": ["Mã gói", "Tên gói tập", "Thời hạn", "Giá (VNĐ)"],
    "moves": ["Mã bài tập", "Tên bài tập", "Nhóm cơ", "Dụng cụ", "Trạng thái"],
}


# Trang quản trị
def admin_page():
    section = request.args.get("section", "stats")
    if section not in SECTIONS:
        abort(404)
    context = dict(section=section, sections=SECTIONS, headers=HEADERS)

    if section == "stats":
        today = utils.today_vn()
        periods = {f"{y}-{m:02}": date(y, m, 1)
                   for y in range(today.year, dao.first_report_year(today) - 1, -1)
                   for m in range(today.month if y == today.year else 12, 0, -1)}
        key = request.args.get("month", today.strftime("%Y-%m"))
        if key.isdecimal() and len(key) <= 2:  # Liên kết cũ chỉ có tháng.
            key = f"{today.year}-{key.zfill(2)}"
        if key not in periods:
            abort(400)
        selected = periods[key]
        return render_template("admin/index.html", **context, periods=periods, selected=selected,
                               report=dao.monthly_report(today, selected.year))

    if section == "rules":
        return render_template("admin/index.html", **context, max_days=TrainingRule.weekly_limit())

    query = request.args.get("q", "").strip()
    params = {"f2": request.args.get("f2", "")}
    if section == "moves":
        params["f4"] = request.args.get("f4", "")
        filters = {2: dao.filter_values(Exercise.muscle), 4: dao.filter_values(Exercise.status)}
        rows = dao.exercise_query(query, params["f2"], params["f4"])
    else:
        filters = {2: [f"{m} tháng" for m in dao.filter_values(Plan.months) if m >= 0]}
        rows = dao.plan_query(query, params["f2"])

    per_page = 8
    pages = max(1, (rows.order_by(None).count() + per_page - 1) // per_page)
    page = min(pages, max(1, request.args.get("page", 1, type=int)))
    items = rows.offset((page - 1) * per_page).limit(per_page).all()
    return render_template("admin/index.html", **context, rows=items, filters=filters,
                           query=query, page=page, pages=pages, params=params)


def text(form, key, limit=80):
    value = form.get(key, "").strip()
    if not 0 < len(value) <= limit:
        raise ValueError(f"Vui lòng nhập đủ thông tin, tối đa {limit} ký tự mỗi trường.")
    return value


# QTV
def change(section, form):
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
