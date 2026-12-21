from flask import abort, render_template, request
from models import Exercise, Plan, TrainingRule
import dao


# QTV
SECTIONS = {
    "stats": ("Thống kê", "bar-chart-line", "Hội viên và doanh thu theo tháng."),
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
        year = request.args.get("year", today.year, type=int)
        if not 1000 <= year <= today.year:
            abort(400)
        return render_template("admin.html", **context, year=year, current_year=today.year,
                               report=dao.monthly_report(year), money=money)

    if section == "rules":
        return render_template("admin.html", **context, max_days=TrainingRule.weekly_limit())

    rows = records(section)
    columns = (2, 4) if section == "moves" else (2,)
    filters = {i: sorted({row[i] for row in rows}) for i in columns}
    query = request.args.get("q", "").strip()
    rows = [row for row in rows if query.casefold() in " ".join(row).casefold()
            and all(request.args.get(f"f{i}") in (None, "", row[i]) for i in columns)]
    pages = max(1, (len(rows) + 7) // 8)
    page = min(pages, max(1, request.args.get("page", 1, type=int)))
    params = {f"f{i}": request.args.get(f"f{i}", "") for i in columns}
    return render_template("admin.html", **context, rows=rows[(page-1)*8:page*8],
                           total=len(rows), filters=filters, query=query,
                           page=page, pages=pages, params=params)
