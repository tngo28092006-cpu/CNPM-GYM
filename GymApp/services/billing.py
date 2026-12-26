from datetime import timedelta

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

    if not 1 <= len(name) <= 80 or not User.valid_phone(phone):
        raise ValueError("Kiểm tra họ tên và số điện thoại (9–15 chữ số).")
    if not User.valid_email(email):
        raise ValueError("Email không hợp lệ.")
    if not User.valid_password(password):
        raise ValueError("Mật khẩu cần 8–128 ký tự và không được chỉ chứa khoảng trắng.")
    if password != form.get("confirm"):
        raise ValueError("Mật khẩu xác nhận không khớp.")
    if gender not in ("Nam", "Nữ", "Khác") or not year or not 1900 <= year <= dao.today_vn().year:
        raise ValueError("Kiểm tra giới tính và năm sinh.")
    duplicate = User.query.filter((User.email == email) | (User.phone == phone)).first()
    if duplicate or Member.query.filter_by(phone=phone).first():
        raise ValueError("Email hoặc số điện thoại đã được sử dụng.")

    user = User(email=email, phone=phone, role=UserRole.MEMBER)
    user.set_password(password)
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


# Ngày bắt đầu của gói ghi trên hóa đơn đã thanh toán
def plan_start(invoice):
    return invoice.valid_until - timedelta(days=invoice.months * 30)


# Hóa đơn đã thu, mới thanh toán nhất ở đầu danh sách
def paid_bills(member, lock=False):
    rows = (db.session.query(Invoice, Payment.paid_on)
            .join(Payment, Invoice.payment_id == Payment.id)
            .filter(Invoice.member_code == member.code, Invoice.valid_until.is_not(None))
            .order_by(Payment.paid_on.desc(), Payment.id.desc()))
    if lock:
        rows = rows.populate_existing().with_for_update()
    return rows.all()


def coverage_end(member, bills):
    return max((bill.valid_until for bill, _ in bills),
               default=dao.expiry(member.registered, member.months))


# Nâng cấp trong 3 ngày tính từ thanh toán gói đang tập
def upgrade_offer(member, bills):
    today = dao.today_vn()
    if not bills:
        return None, 0
    latest, paid = bills[0]
    if not plan_start(latest) <= today < latest.valid_until:
        return None, 0

    # Nếu đã nâng cấp một lần, cộng toàn bộ tiền đã trả cho gói này.
    by_id = {bill.id: (bill, paid_on) for bill, paid_on in bills}
    original = latest
    credit = original.amount
    seen = {original.id}
    while original.upgrade_from_id:
        key = original.upgrade_from_id
        if key not in by_id or key in seen:
            return None, 0
        original, paid = by_id[key]
        credit += original.amount
        seen.add(key)

    if not 0 <= (today - paid).days <= 3:
        return None, 0
    return latest, credit


# Gói đang sử dụng và các gói đã thanh toán nhưng chưa bắt đầu
def membership_info(member):
    today = dao.today_vn()
    bills = sorted((bill for bill, _ in paid_bills(member)),
                   key=lambda bill: (bill.valid_until, bill.id))
    replaced = {bill.upgrade_from_id for bill in bills if bill.upgrade_from_id}
    periods = [
        dict(months=bill.months, start=plan_start(bill),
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
    active = current is not None and current["start"] <= today < current["end"]
    return dict(**period, active=active, queued=queued, coverage_end=coverage_end)


# Danh sách hội viên tại quầy
def member_directory(query):
    rows = Member.query.outerjoin(User, Member.user_id == User.id).options(db.joinedload(Member.user))
    if query:
        rows = rows.filter(db.or_(Member.code.contains(query, autoescape=True),
                                  Member.name.contains(query, autoescape=True),
                                  Member.phone.contains(query, autoescape=True),
                                  User.email.contains(query, autoescape=True)))
    return rows.order_by(Member.registered.desc(), Member.code)


# Không hạ gói khi còn thời hạn đã mua
def minimum_months(member, end):
    return member.months if dao.today_vn() < end else 0


# Các gói hội viên được đăng ký và số tiền dự kiến phải trả
def plan_options(member):
    bills = paid_bills(member)
    plans = dao.list_plans(minimum_months(member, coverage_end(member, bills)))
    previous, credit = upgrade_offer(member, bills)
    prices = {plan.code: max(0, plan.price - credit)
              for plan in plans if previous and plan.months > previous.months}
    return plans, prices


# Khóa hồ sơ hội viên để hai thao tác thu tiền/đăng ký không chạy chồng nhau
def lock_member(code):
    member = Member.query.filter_by(code=code).populate_existing().with_for_update().first()
    if not member:
        raise ValueError("Không tìm thấy hội viên.")
    return member


# Lập phiếu theo giá trong bảng gói tập
def create_invoice(member, plan_code):
    if not member:
        raise ValueError("Không tìm thấy hội viên.")
    member = lock_member(member.code)
    plan = db.session.get(Plan, plan_code, populate_existing=True, with_for_update=True)
    if not plan:
        raise ValueError("Gói tập không hợp lệ.")
    if Invoice.query.filter_by(pending_code=member.code).with_for_update().first():
        raise ValueError("Hội viên đã có phiếu chờ thanh toán.")

    bills = paid_bills(member, lock=True)
    if plan.months < minimum_months(member, coverage_end(member, bills)):
        raise ValueError("Không được đăng ký gói thấp hơn gói đã mua gần nhất khi còn thời hạn tập.")

    previous, credit = upgrade_offer(member, bills)
    upgrading = previous is not None and plan.months > previous.months
    invoice = Invoice(member_code=member.code, member_name=member.name,
                      pending_code=member.code, created=dao.today_vn(),
                      plan_name=plan.name, months=plan.months,
                      amount=max(0, plan.price - credit) if upgrading else plan.price,
                      upgrade_from_id=previous.id if upgrading else None)
    db.session.add(invoice)
    return invoice


# Chỉ xử lý phiếu đang chờ, luôn khóa hội viên trước rồi đến phiếu
def lock_pending_invoice(invoice_id, member_code=None):
    rows = Invoice.query.filter_by(id=invoice_id)
    if member_code is not None:
        rows = rows.filter_by(member_code=member_code)
    invoice = rows.first()
    if not invoice:
        raise ValueError("Không tìm thấy phiếu chờ thanh toán.")
    member = lock_member(invoice.member_code)
    invoice = rows.populate_existing().with_for_update().first()
    if not invoice or invoice.payment_id is not None or invoice.pending_code != member.code:
        raise ValueError("Phiếu không tồn tại hoặc không còn chờ thanh toán.")
    return member, invoice


# Hủy phiếu chưa thanh toán, không xóa hóa đơn đã thu
def cancel_invoice(invoice_id, member_code=None):
    try:
        _, invoice = lock_pending_invoice(invoice_id, member_code)
    except ValueError:
        raise ValueError("Không tìm thấy phiếu chờ thanh toán có thể hủy.") from None
    db.session.delete(invoice)


# Xác nhận đã nhận tiền
def confirm_payment(invoice_id, receptionist):
    member, invoice = lock_pending_invoice(invoice_id)
    if invoice.amount < 0 or invoice.months <= 0:
        raise ValueError("Thông tin số tiền hoặc thời hạn phiếu không hợp lệ.")
    today = dao.today_vn()
    bills = paid_bills(member, lock=True)
    if invoice.upgrade_from_id:
        previous = bills[0][0] if bills else None
        if not previous or previous.id != invoice.upgrade_from_id:
            raise ValueError("Gói cần nâng cấp đã thay đổi. Hãy hủy phiếu và đăng ký lại.")
        start = plan_start(previous)
        end = dao.expiry(start, invoice.months)
        if today >= previous.valid_until or today >= end:
            raise ValueError("Gói cần nâng cấp đã hết hạn. Hãy hủy phiếu và đăng ký lại.")
    else:
        end = dao.expiry(today, invoice.months, coverage_end(member, bills))
    payment = Payment(member_code=member.code, amount=invoice.amount, paid_on=today)
    db.session.add(payment)
    db.session.flush()

    # Chỉ ghi nhận nếu phiếu vẫn đang chờ. Nếu không, route sẽ rollback cả khoản thu.
    updated = Invoice.query.filter_by(id=invoice_id, payment_id=None, pending_code=member.code).update({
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
