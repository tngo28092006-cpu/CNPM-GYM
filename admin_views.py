from flask import abort, render_template, request, session

import dao


# QTV
SECTIONS = {
    "home": ("Tổng quan", "grid", "Chào mừng trở lại! Theo dõi tình hình phòng tập của bạn."),
    "members": ("Hội viên", "user", "Tìm, lọc và quản lý thông tin hội viên."),
    "trainers": ("Huấn luyện viên", "user", "Danh sách huấn luyện viên mẫu."),
    "staff": ("Lễ tân", "user", "Danh sách nhân viên lễ tân."),
    "plans": ("Gói tập", "card", "Cập nhật giá mẫu cho bốn gói tập theo thời hạn."),
    "stats": ("Thống kê", "chart", "Doanh thu trong 7 ngày gần nhất."),
    "moves": ("Bài tập", "weight", "Danh mục bài tập mẫu dùng để lập kế hoạch tập luyện."),
    "schedule": ("Lịch tập hôm nay", "grid", "Các buổi tập trong ngày."),
}

HEADERS = {
    "members": ["Mã HV", "Họ và tên", "Số điện thoại", "Gói tập", "Ngày đăng ký", "Trạng thái"],
    "schedule": ["Giờ", "Hội viên", "Huấn luyện viên", "Trạng thái"],
    "trainers": ["Mã HLV", "Họ và tên"],
    "staff": ["Mã NV", "Họ và tên"],
    "plans": ["Mã gói", "Tên gói tập", "Thời hạn", "Giá (VNĐ)", "Mô tả", "Trạng thái"],
    "moves": ["Mã bài tập", "Tên bài tập", "Nhóm cơ", "Dụng cụ", "Trạng thái"],
}


def money(amount):
    return f"{amount:,} ₫".replace(",", ".")


# Dữ liệu mẫu
PLANS = [
    [f"GT_{i:02}", name, f"{months} tháng", money(price), "Tập tự do", "Đang hoạt động"]
    for i, (name, months, price) in enumerate([
        ("Cơ bản", 1, 500000), ("Tiêu chuẩn", 3, 1200000),
        ("Nâng cao", 6, 2000000), ("Cả năm", 12, 3500000)
    ], 1)
]
MOVES = [
    [f"BT_{i:03}", name, group, equipment, "Ngừng sử dụng" if i == 6 else "Đang sử dụng"]
    for i, (name, group, equipment) in enumerate([
        ("Squat", "Chân, mông", "Thanh tạ"), ("Bench Press", "Ngực", "Ghế tập, thanh tạ"),
        ("Lunge", "Chân, mông", "Tạ đơn"), ("Lat Pulldown", "Lưng", "Máy kéo cáp"),
        ("Deadlift", "Lưng, chân", "Thanh tạ"), ("Leg Press", "Chân", "Máy đạp chân"),
        ("Dumbbell Row", "Lưng", "Tạ đơn"), ("Push-up", "Ngực, tay sau", "Không cần")
    ], 1)
]


def change_sample(section):
    form = request.form
    code = form.get("code", "").strip()
    action = form.get("action")
    if section not in ("moves", "plans"):
        abort(404)
    rows = session.get(section, MOVES if section == "moves" else PLANS)
    rows = [row.copy() for row in rows]
    row = next((item for item in rows if item[0] == code), None)
    if action != "create" and row is None:
        return {"error": "Không tìm thấy mã."}, 404
    if section == "plans":
        price = form.get("price", type=int)
        if action != "update" or not price or not 0 < price <= 10**12:
            return {"error": "Giá không hợp lệ."}, 400
        row[3] = money(price)
    elif action == "delete":
        rows.remove(row)
    elif action in ("create", "update"):
        values = [form.get(k, "").strip() for k in ("code", "name", "group", "equipment", "status")]
        if not all(0 < len(v) <= 80 for v in values):
            return {"error": "Kiểm tra thông tin bài tập."}, 400
        if action == "create":
            if row:
                return {"error": "Mã đã tồn tại."}, 409
            rows.insert(0, values)
        else:
            row[:] = values
    else:
        abort(400)
    session[section] = rows
    return {"ok": True}


# Bộ lọc
def admin_page():
    section = request.args.get("section", "home")
    if section not in SECTIONS:
        abort(404)
    data = dao.dashboard() if section in ("home", "members", "schedule", "stats") else {}
    tables = {
        "trainers": [["HLV_01", "Minh Khang"], ["HLV_02", "Thanh Mai"]],
        "moves": session.get("moves", MOVES), "plans": session.get("plans", PLANS),
    }
    rows = tables.get(section, data.get(section, []))
    columns = {"members": (3, 5), "moves": (2, 4), "plans": (2, 5)}.get(section, ())
    filters = {i: sorted({row[i] for row in rows}) for i in columns}
    query = request.args.get("q", "").strip()
    rows = [row for row in rows if query.casefold() in " ".join(row).casefold()
            and all(request.args.get(f"f{i}") in (None, "", row[i]) for i in columns)]
    pages = max(1, (len(rows) + 7) // 8)
    page = min(pages, max(1, request.args.get("page", 1, type=int)))
    params = {f"f{i}": request.args.get(f"f{i}", "") for i in columns}
    maximum = max((amount for _, amount in data.get("week", [])), default=0)
    return render_template(
        "admin.html", section=section, sections=SECTIONS, headers=HEADERS,
        data=data, money=money, step=max(1, (maximum + 2999999) // 3000000),
        today=data.get("today") or dao.today_vn().strftime("%d/%m/%Y"),
        rows=rows[(page-1)*8:page*8], total=len(rows), filters=filters,
        query=query, page=page, pages=pages, params=params,
    )
