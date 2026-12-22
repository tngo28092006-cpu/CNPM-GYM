import re

from werkzeug.security import generate_password_hash

from GymApp import dao, db
from GymApp.models import Invoice, Member, MemberInfo, Payment, Plan, User, UserRole


# Đăng ký hội viên
def register_member(form):
    name = form.get("name", "").strip()
    email = form.get("email", "").strip().lower()
    phone = form.get("phone", "").strip()
    password = form.get("password", "")
    gender = form.get("gender")
    year = form.get("birth_year", type=int)

    if not 1 <= len(name) <= 80 or not re.fullmatch(r"[0-9]{9,15}", phone):
        raise ValueError("Kiểm tra họ tên và số điện thoại (9–15 chữ số).")
    if len(email) > 128 or not re.fullmatch(r"[\w.+%-]+@[\w.-]+\.[a-z]{2,}", email):
        raise ValueError("Email không hợp lệ.")
    if not password.strip() or not 8 <= len(password) <= 128:
        raise ValueError("Mật khẩu cần 8–128 ký tự và không được chỉ chứa khoảng trắng.")
    if password != form.get("confirm"):
        raise ValueError("Mật khẩu xác nhận không khớp.")
    if gender not in ("Nam", "Nữ", "Khác") or not year or not 1900 <= year <= dao.today_vn().year:
        raise ValueError("Kiểm tra giới tính và năm sinh.")
    duplicate = User.query.filter((User.email == email) | (User.phone == phone)).first()
    if duplicate or Member.query.filter_by(phone=phone).first():
        raise ValueError("Email hoặc số điện thoại đã được sử dụng.")

    user = User(email=email, phone=phone, role=UserRole.MEMBER,
                password_hash=generate_password_hash(password))
    db.session.add(user)
    db.session.flush()

    number = user.id
    codes = set(db.session.scalars(db.select(Member.code)))
    while f"HV_{number:03}" in codes:
        number += 1
    member = Member(code=f"HV_{number:03}", name=name, phone=phone,
                    months=0, registered=dao.today_vn())
    db.session.add(member)
    db.session.flush()
    db.session.add(MemberInfo(code=member.code, gender=gender, birth_year=year, user=user))
    return member


# Lập phiếu theo giá trong bảng gói tập
def create_invoice(member, plan_code):
    if not member:
        raise ValueError("Không tìm thấy hội viên.")
    plan = db.session.get(Plan, plan_code)
    if not plan:
        raise ValueError("Gói tập không hợp lệ.")
    if Invoice.query.filter_by(pending_code=member.code).first():
        raise ValueError("Hội viên đã có phiếu chờ thanh toán.")

    invoice = Invoice(member_code=member.code, member_name=member.name,
                      pending_code=member.code, created=dao.today_vn(),
                      plan_name=plan.name, months=plan.months, amount=plan.price)
    db.session.add(invoice)
    return invoice


# Xác nhận đã nhận tiền
def confirm_payment(invoice_id, receptionist):
    invoice = Invoice.query.filter_by(id=invoice_id).with_for_update().first()
    if not invoice or invoice.payment_id is not None:
        raise ValueError("Phiếu không tồn tại hoặc đã được thanh toán.")

    today = dao.today_vn()
    member = invoice.member
    end = dao.expiry(today, invoice.months, dao.membership_end(member))
    payment = Payment(member_code=member.code, amount=invoice.amount, paid_on=today)
    db.session.add(payment)
    db.session.flush()

    # Chỉ ghi nhận nếu phiếu vẫn đang chờ. Nếu không, route sẽ rollback cả khoản thu.
    updated = Invoice.query.filter_by(id=invoice_id, payment_id=None).update({
        "payment_id": payment.id, "confirmed_by": receptionist.email,
        "valid_until": end, "pending_code": None
    })
    if not updated:
        raise ValueError("Phiếu đã được thanh toán.")
    member.months = invoice.months
    return payment.id


# Tính lại hạn các hóa đơn cũ theo thứ tự thanh toán của từng hội viên
def update_expiry():
    rows = db.session.query(Invoice, Payment.paid_on).join(
        Payment, Invoice.payment_id == Payment.id
    ).order_by(Invoice.member_code, Payment.paid_on, Payment.id)
    ends = {}
    changed = 0
    for invoice, paid_on in rows:
        code = invoice.member_code
        ends[code] = dao.expiry(paid_on, invoice.months, ends.get(code))
        if invoice.valid_until != ends[code]:
            invoice.valid_until = ends[code]
            changed += 1
    db.session.commit()
    return changed


# Lịch sử thu tiền, gồm cả giao dịch trước khi có bảng hóa đơn
def history(query):
    rows = db.session.query(Payment, Invoice, Member).outerjoin(
        Invoice, Invoice.payment_id == Payment.id
    ).outerjoin(Member, Member.code == Payment.member_code)
    if query:
        rows = rows.filter(db.or_(Payment.member_code == query, Member.phone == query,
                                  Member.name.contains(query, autoescape=True),
                                  Invoice.member_name.contains(query, autoescape=True)))
    return rows.order_by(Payment.paid_on.desc(), Payment.id.desc())
