import re
from datetime import timedelta

from werkzeug.security import generate_password_hash

from GymApp import dao, db
from GymApp.models import Invoice, Member, Payment, Plan, User, UserRole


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
                    months=0, registered=dao.today_vn(), gender=gender, birth_year=year, user=user)
    db.session.add(member)
    db.session.flush()
    return member


# Nâng cấp trong 3 ngày tính từ thanh toán gói đang tập
def upgrade_offer(member):
    today = dao.today_vn()
    latest = (Invoice.query.join(Payment, Invoice.payment_id == Payment.id)
              .filter(Invoice.member_code == member.code)
              .order_by(Payment.paid_on.desc(), Payment.id.desc()).first())
    if not latest or not latest.valid_until:
        return None, 0

    start = latest.valid_until - timedelta(days=latest.months * 30)
    if not start <= today < latest.valid_until:
        return None, 0

    # Nếu đã nâng cấp một lần, cộng toàn bộ tiền đã trả cho gói này.
    original = latest
    credit = original.amount
    while original.upgrade_from_id:
        original = db.session.get(Invoice, original.upgrade_from_id)
        if not original or original.member_code != member.code or not original.payment_id:
            return None, 0
        credit += original.amount

    paid = db.session.get(Payment, original.payment_id).paid_on
    if not 0 <= (today - paid).days <= 3:
        return None, 0
    return latest, credit


# Gói đang sử dụng và các gói đã thanh toán nhưng chưa bắt đầu
def membership_info(member):
    today = dao.today_vn()
    bills = (Invoice.query.filter_by(member_code=member.code)
             .filter(Invoice.payment_id.is_not(None), Invoice.valid_until.is_not(None))
             .order_by(Invoice.valid_until, Invoice.id).all())
    replaced = {bill.upgrade_from_id for bill in bills if bill.upgrade_from_id}
    periods = [
        dict(months=bill.months, start=bill.valid_until - timedelta(days=30 * bill.months),
             end=bill.valid_until)
        for bill in bills if bill.id not in replaced
    ]
    queued = [period for period in periods if period["start"] > today]
    current = next((period for period in reversed(periods)
                    if period["start"] <= today < period["end"]), None)
    previous = next((period for period in reversed(periods) if period["end"] <= today), None)
    coverage_end = periods[-1]["end"] if periods else dao.expiry(member.registered, member.months)
    if not periods:
        current = dict(months=member.months, start=member.registered, end=coverage_end)
    elif not current and queued and not previous and member.registered <= today:
        # Hồ sơ cũ đã gia hạn nhưng kỳ tập trước chưa có hóa đơn.
        current = dict(months=None, start=member.registered, end=queued[0]["start"])
    period = current or previous or dict(months=0, end=coverage_end, start=member.registered)
    return dict(**period, active=period["start"] <= today < period["end"] and
                (bool(period["months"]) or current is not None),
                queued=queued, coverage_end=coverage_end)


# Danh sách hội viên tại quầy
def member_directory(query):
    rows = Member.query.outerjoin(User, Member.user_id == User.id).options(db.joinedload(Member.user))
    if query:
        rows = rows.filter(db.or_(Member.code.contains(query, autoescape=True),
                                  Member.name.contains(query, autoescape=True),
                                  Member.phone.contains(query, autoescape=True),
                                  User.email.contains(query, autoescape=True)))
    return rows.order_by(Member.registered.desc(), Member.code)


# Các gói hội viên được đăng ký và số tiền dự kiến phải trả
def plan_options(member):
    plans = Plan.query.order_by(Plan.months).all()
    if dao.today_vn() < dao.membership_end(member):
        plans = [plan for plan in plans if plan.months >= member.months]
    previous, credit = upgrade_offer(member)
    prices = {plan.code: max(0, plan.price - credit)
              for plan in plans if previous and plan.months > previous.months}
    return plans, prices


# Lập phiếu theo giá trong bảng gói tập
def create_invoice(member, plan_code):
    if not member:
        raise ValueError("Không tìm thấy hội viên.")
    plan = db.session.get(Plan, plan_code)
    if not plan:
        raise ValueError("Gói tập không hợp lệ.")
    if Invoice.query.filter_by(pending_code=member.code).first():
        raise ValueError("Hội viên đã có phiếu chờ thanh toán.")

    if dao.today_vn() < dao.membership_end(member) and plan.months < member.months:
        raise ValueError("Không được đăng ký gói thấp hơn gói đã mua gần nhất khi còn thời hạn tập.")

    previous, credit = upgrade_offer(member)
    upgrading = previous is not None and plan.months > previous.months
    invoice = Invoice(member_code=member.code, member_name=member.name,
                      pending_code=member.code, created=dao.today_vn(),
                      plan_name=plan.name, months=plan.months,
                      amount=max(0, plan.price - credit) if upgrading else plan.price,
                      upgrade_from_id=previous.id if upgrading else None)
    db.session.add(invoice)
    return invoice


# Hủy phiếu chưa thanh toán, không xóa hóa đơn đã thu
def cancel_invoice(invoice_id, member_code=None):
    rows = Invoice.query.filter_by(id=invoice_id)
    if member_code is not None:
        rows = rows.filter_by(member_code=member_code)
    invoice = rows.with_for_update().first()
    if not invoice or invoice.payment_id is not None or not invoice.pending_code:
        raise ValueError("Không tìm thấy phiếu chờ thanh toán có thể hủy.")
    db.session.delete(invoice)


# Xác nhận đã nhận tiền
def confirm_payment(invoice_id, receptionist):
    invoice = Invoice.query.filter_by(id=invoice_id).with_for_update().first()
    if not invoice or invoice.payment_id is not None:
        raise ValueError("Phiếu không tồn tại hoặc đã được thanh toán.")

    today = dao.today_vn()
    member = invoice.member
    if invoice.upgrade_from_id:
        previous = db.session.get(Invoice, invoice.upgrade_from_id)
        if not previous or previous.member_code != member.code or not previous.payment_id or not previous.valid_until:
            raise ValueError("Không tìm thấy gói tập được nâng cấp.")
        start = previous.valid_until - timedelta(days=previous.months * 30)
        end = dao.expiry(start, invoice.months)
        if today >= previous.valid_until or today >= end:
            raise ValueError("Gói cần nâng cấp đã hết hạn. Hãy hủy phiếu và đăng ký lại.")
    else:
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
    invoice_ends = {}
    changed = 0
    for invoice, paid_on in rows:
        code = invoice.member_code
        if invoice.upgrade_from_id:
            previous = db.session.get(Invoice, invoice.upgrade_from_id)
            start = invoice_ends[previous.id] - timedelta(days=previous.months * 30)
            ends[code] = dao.expiry(start, invoice.months)
        else:
            ends[code] = dao.expiry(paid_on, invoice.months, ends.get(code))
        invoice_ends[invoice.id] = ends[code]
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
