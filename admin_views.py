from datetime import date, timedelta
from flask import abort, render_template, request
from flask_login import current_user
from admin_actions import ROLES
from models import db, Employee, Exercise, MemberInfo, Notice, Payment, Plan, User

import dao


# QTV
SECTIONS = {
    "home": ("Tổng quan", "grid", "Chào mừng trở lại! Theo dõi tình hình phòng tập của bạn."),
    "members": ("Hội viên", "people", "Tìm, lọc và quản lý thông tin hội viên."),
    "trainers": ("Huấn luyện viên", "person-badge", "Quản lý hồ sơ và tài khoản huấn luyện viên."),
    "staff": ("Lễ tân", "person-vcard", "Danh sách nhân viên lễ tân."),
    "cashiers": ("Thu ngân", "wallet2", "Quản lý tài khoản thu ngân."),
    "plans": ("Gói tập", "credit-card", "Cập nhật giá cho bốn gói tập theo thời hạn."),
    "stats": ("Thống kê", "bar-chart-line", "Doanh thu trong 7 ngày gần nhất."),
    "moves": ("Bài tập", "activity", "Danh mục bài tập dùng để lập kế hoạch tập luyện."),
    "schedule": ("Lịch tập", "calendar3", "Tra cứu lịch theo ngày."),
}

HEADERS = {
    "members": ["Mã HV", "Họ và tên", "Số điện thoại", "Gói tập", "Ngày đăng ký", "Trạng thái"],
    "schedule": ["Giờ", "Hội viên", "Huấn luyện viên", "Trạng thái"],
    "trainers": ["Mã HLV", "Họ và tên", "Số điện thoại", "Email"],
    "staff": ["Mã NV", "Họ và tên", "Số điện thoại", "Email"],
    "cashiers": ["Mã NV", "Họ và tên", "Số điện thoại", "Email"],
    "plans": ["Mã gói", "Tên gói tập", "Thời hạn", "Giá (VNĐ)", "Mô tả", "Trạng thái"],
    "moves": ["Mã bài tập", "Tên bài tập", "Nhóm cơ", "Dụng cụ", "Trạng thái"],
}


def money(amount):
    return f"{amount:,} ₫".replace(",", ".")


# Thống kê
def monthly_report(today):
    try:
        first = date.fromisoformat(request.args.get("month", today.strftime("%Y-%m")) + "-01")
        end = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    except (ValueError, OverflowError):
        abort(400)
    receipts = Payment.query.filter(Payment.paid_on >= first, Payment.paid_on < end,
                                    Payment.paid_on <= today).order_by(Payment.paid_on.desc(), Payment.id.desc()).all()
    return dict(month=first.strftime("%Y-%m"), receipts=receipts, total=sum(r.amount for r in receipts))


# QTV
def records(section, data):
    if section in ROLES:
        employees = Employee.query.join(User).filter(User.role == ROLES[section]).order_by(Employee.code)
        return [[e.code, e.name, e.user.phone, e.user.email] for e in employees]
    if section == "moves":
        return [[e.code, e.name, e.muscle, e.equipment, e.status]
                for e in Exercise.query.order_by(Exercise.code)]
    if section == "plans":
        return [[p.code, p.name, f"{p.months} tháng", money(p.price), "Tập tự do", "Đang hoạt động"]
                for p in Plan.query.order_by(Plan.months)]
    return data.get(section, [])


# Bộ lọc
def admin_page():
    section = request.args.get("section", "home")
    if section not in SECTIONS:
        abort(404)
    data = dao.dashboard() if section in ("home", "members", "stats") else {}
    if section == "schedule":
        try:
            day = date.fromisoformat(request.args.get("day", dao.today_vn().isoformat()))
        except ValueError:
            abort(400)
        data.update(day=day.isoformat(), schedule=dao.schedule_for(day))
    rows = records(section, data)
    notices = Notice.query.filter_by(admin_id=current_user.id)
    unread = notices.filter_by(seen=False).count()
    columns = {"members": (3, 5), "moves": (2, 4), "plans": (2, 5)}.get(section, ())
    filters = {i: sorted({row[i] for row in rows}) for i in columns}
    if section == "members":
        filters[5] = ["Hoạt động", "Hết hạn"]
    query = request.args.get("q", "").strip()
    rows = [row for row in rows if query.casefold() in " ".join(row).casefold()
            and all(request.args.get(f"f{i}") in (None, "", row[i]) for i in columns)]
    pages = max(1, (len(rows) + 7) // 8)
    page = min(pages, max(1, request.args.get("page", 1, type=int)))
    params = {f"f{i}": request.args.get(f"f{i}", "") for i in columns}
    if section == "schedule":
        params["day"] = data["day"]
    maximum = max((amount for _, amount in data.get("week", [])), default=0)
    visible = rows[(page-1)*8:page*8]
    profiles = {}
    if section == "members":
        profiles = {m.code: m for m in MemberInfo.query.filter(MemberInfo.code.in_([r[0] for r in visible]))}
    return render_template(
        "admin.html", section=section, sections=SECTIONS, headers=HEADERS,
        data=data, money=money, step=max(1, (maximum + 2999999) // 3000000),
        today=data.get("today") or dao.today_vn().strftime("%d/%m/%Y"),
        profiles=profiles, roles=ROLES, unread=unread,
        notices=notices.order_by(Notice.id.desc()).limit(50).all(),
        report=monthly_report(dao.today_vn()) if section == "stats" else None,
        rows=visible, total=len(rows), filters=filters,
        query=query, page=page, pages=pages, params=params,
    )
