from flask import abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from GymApp import create_app, dao, db, login, utils
from GymApp.services import admin as admin_panel, billing, training
from GymApp.services.seed_data import seed_demo
from GymApp.services.mail import send_registration
from GymApp.models import Invoice, TrainingRule, UserRole, init_db

app = create_app()
app.jinja_env.globals["today_vn"] = utils.today_vn
app.add_template_filter(utils.money, "money")
login.user_loader(dao.get_user_by_id)
app.cli.add_command(seed_demo)


HOME = {
    UserRole.ADMIN: "admin",
    UserRole.TRAINER: "trainer_home",
    UserRole.RECEPTIONIST: "reception",
    UserRole.CASHIER: "cashier",
    UserRole.MEMBER: "member_home",
}


def require_role(role):
    if current_user.role != role:
        abort(403)


# Đăng nhập
@app.route("/login", methods=["GET", "POST"])
@app.route("/", methods=["GET", "POST"])
def login_view():
    if current_user.is_authenticated and current_user.role in HOME:
        return redirect(url_for(HOME[current_user.role]))
    error = None
    if request.method == "POST":
        user = dao.auth_user(request.form.get("username", ""), request.form.get("password", ""))
        if user and user.role == UserRole.MEMBER and not dao.get_member_by_user(user.id):
            user = None
        if user and user.role in HOME:
            session.clear()
            login_user(user, remember="remember" in request.form)
            return redirect(url_for(HOME[user.role]))
        error = "Thông tin đăng nhập không đúng hoặc tài khoản chưa được kích hoạt."
    return render_template("auth/login.html", error=error)


# Gửi xác nhận sau khi đã lưu tài khoản
def registration_notice(member, has_plan):
    next_step = ("Vui lòng thanh toán tại quầy lễ tân để kích hoạt gói tập."
                 if has_plan else "Bạn có thể chọn gói tập sau khi đăng nhập hoặc tại quầy lễ tân.")
    message = f"Đăng ký thành công. Mã hội viên của bạn là {member.code}."
    if has_plan:
        message += " " + next_step
    flash(message, "success")
    email_message = (
        f"Xin chào {member.name},\n\n"
        "Cảm ơn bạn đã đăng ký tại NPTGym. Tài khoản của bạn đã được tạo thành công.\n\n"
        f"Mã hội viên: {member.code}\n"
        f"Email đăng nhập: {member.user.email}\n\n"
        f"{next_step}\n\n"
        "Chúc bạn có những buổi tập thật hiệu quả tại NPTGym!\n\n"
        "Trân trọng,\nNPTGym"
    )
    if send_registration(member.user.email, email_message):
        flash("Đã gửi email xác nhận đăng ký.", "success")
    else:
        flash("Tài khoản đã được lưu, nhưng chưa gửi được email xác nhận.", "warning")


# Đăng ký hội viên trực tuyến
@app.route("/register", methods=["GET", "POST"])
def register_view():
    if current_user.is_authenticated:
        return redirect(url_for(HOME[current_user.role]))

    error = None
    if request.method == "POST":
        plan_code = request.form.get("plan", "").strip()
        try:
            member = billing.register_member(request.form)
            if plan_code:
                billing.create_invoice(member, plan_code)
            db.session.commit()
        except ValueError as exc:
            db.session.rollback()
            error = str(exc)
        except IntegrityError:
            db.session.rollback()
            error = "Email hoặc số điện thoại đã được sử dụng."
        else:
            registration_notice(member, bool(plan_code))
            return redirect(url_for("login_view"))

    return render_template("auth/register.html", error=error, today=utils.today_vn(),
                           plans=dao.list_plans()), 400 if error else 200


# Đăng xuất
@app.post("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login_view"))


@app.after_request
def private_pages(response):
    if request.endpoint in HOME.values() or request.endpoint in ("login_view", "register_view", "receipt"):
        response.cache_control.no_store = True
    return response


# QTV
@app.get("/admin")
@login_required
def admin():
    require_role(UserRole.ADMIN)
    return admin_panel.admin_page()


@app.post("/admin/manage/<section>")
@login_required
def manage(section):
    if section not in ("plans", "moves"):
        abort(404)
    require_role(UserRole.ADMIN)
    try:
        admin_panel.change(section, request.form)
        db.session.commit()
    except ValueError as error:
        db.session.rollback()
        return {"error": str(error)}, 400
    except IntegrityError:
        db.session.rollback()
        return {"error": "Mã bài tập đã tồn tại hoặc dữ liệu đã thay đổi."}, 409
    return {"ok": True}


# Quy định tập luyện
@app.post("/admin/rules")
@login_required
def save_rule():
    require_role(UserRole.ADMIN)
    days = request.form.get("max_days", type=int)
    if days not in range(1, 8):
        flash("Số ngày tập phải từ 1 đến 7.", "danger")
    else:
        db.session.merge(TrainingRule(id=1, max_days=days))
        db.session.commit()
        flash("Đã lưu quy định tập luyện.", "success")
    return redirect(url_for("admin", section="rules"))


# Lễ tân
@app.route("/reception", methods=["GET", "POST"])
@login_required
def reception():
    require_role(UserRole.RECEPTIONIST)

    found_member = None
    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "register":
                member = billing.register_member(request.form)
            elif action in ("lookup", "renew"):
                found_member = billing.find_member(request.form.get("member", ""))
                member = found_member
            else:
                abort(400)
            if action != "lookup":
                invoice = billing.create_invoice(member, request.form.get("plan", ""))
                db.session.commit()
                flash(f"Đã lập phiếu cho {invoice.member_name} ({invoice.member_code}).", "success")
                if action == "register":
                    registration_notice(member, True)
                return redirect(url_for("reception"))
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
        except IntegrityError:
            db.session.rollback()
            flash("Trùng thông tin hội viên hoặc đã có phiếu đang chờ.", "danger")

    return render_template("billing/reception.html", role="Lễ tân", today=utils.today_vn(),
                           plans=dao.list_plans(), found_member=found_member,
                           pending=dao.list_pending_invoices())


# Hủy phiếu tại quầy hoặc tài khoản hội viên
@app.post("/invoices/<int:invoice_id>/cancel")
@login_required
def cancel_invoice(invoice_id):
    if current_user.role == UserRole.MEMBER:
        member = dao.get_member_by_user(current_user.id, required=True)
        member_code, home = member.code, "member_home"
    elif current_user.role == UserRole.RECEPTIONIST:
        member_code, home = None, "reception"
    else:
        abort(403)
    try:
        billing.cancel_invoice(invoice_id, member_code)
        db.session.commit()
        flash("Đã hủy phiếu chờ thanh toán.", "success")
    except ValueError as error:
        db.session.rollback()
        flash(str(error), "danger")
    return redirect(url_for(home))


@app.post("/reception/confirm/<int:invoice_id>")
@login_required
def confirm_payment(invoice_id):
    require_role(UserRole.RECEPTIONIST)
    try:
        billing.confirm_payment(invoice_id, current_user)
        db.session.commit()
        flash(f"Đã thu tiền và gửi hóa đơn HD_{invoice_id:04} cho Thu ngân.", "success")
    except ValueError as error:
        db.session.rollback()
        flash(str(error), "danger")
    return redirect(url_for("reception"))


# Thu ngân
@app.get("/cashier")
@login_required
def cashier():
    require_role(UserRole.CASHIER)
    query = request.args.get("q", "").strip()
    history = billing.history(query).paginate(per_page=15, error_out=False)
    return render_template("billing/cashier.html", role="Thu ngân", history=history, query=query)


@app.get("/cashier/invoices/<int:invoice_id>")
@login_required
def receipt(invoice_id):
    require_role(UserRole.CASHIER)
    invoice = Invoice.query.filter(Invoice.id == invoice_id, Invoice.paid_on.is_not(None)).first_or_404()
    return render_template("billing/receipt.html", role="Thu ngân", invoice=invoice)


# Hội viên
@app.route("/member", methods=["GET", "POST"])
@login_required
def member_home():
    require_role(UserRole.MEMBER)
    member = dao.get_member_by_user(current_user.id, required=True)
    password_error = None
    if request.method == "POST":
        try:
            current_user.change_password(request.form.get("current", ""),
                                         request.form.get("password", ""),
                                         request.form.get("confirm"))
        except ValueError as error:
            password_error = str(error)
        else:
            db.session.commit()
            flash("Đã đổi mật khẩu thành công.", "success")
            return redirect(url_for("member_home"))

    membership = billing.membership_info(member)
    pending = dao.get_pending_invoice(member.code)
    plans = dao.list_plans() if not pending else []
    return render_template("training/member.html", role="Hội viên", member=member,
                           membership=membership, pending=pending,
                           plans=plans,
                           trainers=training.trainers(),
                           workouts=training.schedule(current_user, member.code),
                           password_error=password_error), 400 if password_error else 200


# Đăng ký gói tập, thanh toán tại quầy
@app.post("/member/plan")
@login_required
def register_plan():
    require_role(UserRole.MEMBER)
    member = dao.get_member_by_user(current_user.id, required=True)
    try:
        billing.create_invoice(member, request.form.get("plan", ""))
        db.session.commit()
        flash("Đã đăng ký gói tập. Vui lòng thanh toán tại quầy lễ tân.", "success")
    except ValueError as error:
        db.session.rollback()
        flash(str(error), "danger")
    except IntegrityError:
        db.session.rollback()
        flash("Hội viên đã có phiếu chờ thanh toán.", "danger")
    return redirect(url_for("member_home"))


@app.post("/member/trainer")
@login_required
def select_trainer():
    require_role(UserRole.MEMBER)
    member = dao.get_member_by_user(current_user.id, required=True)
    try:
        training.select_trainer(member, request.form.get("trainer_id", type=int))
        db.session.commit()
        if member.trainer_id is None:
            flash("Đã lưu lựa chọn tự tập.", "success")
        else:
            flash("Đã lưu huấn luyện viên cá nhân.", "success")
    except ValueError as error:
        db.session.rollback()
        flash(str(error), "danger")
    except IntegrityError:
        db.session.rollback()
        flash("Thông tin HLV đã thay đổi. Vui lòng chọn lại.", "danger")
    return redirect(url_for("member_home"))


# Huấn luyện viên
@app.route("/trainer", methods=["GET", "POST"])
@app.route("/trainer/workouts/<int:workout_id>/edit", methods=["GET", "POST"])
@login_required
def trainer_home(workout_id=None):
    require_role(UserRole.TRAINER)
    editing = None
    if workout_id is not None:
        editing = training.editable_workout(current_user, workout_id)
        if not editing:
            abort(404)

    if request.method == "POST":
        try:
            if editing:
                training.edit_workout(current_user, editing, request.form)
                message = "Đã cập nhật lịch tập."
            else:
                count = training.create_workout(current_user, request.form)
                message = f"Đã lưu {count} buổi tập cho hội viên."
            db.session.commit()
            flash(message, "success")
            return redirect(url_for("trainer_home"))
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
        except IntegrityError:
            db.session.rollback()
            flash("Dữ liệu đã thay đổi. Vui lòng kiểm tra lại lịch tập.", "danger")

    members = dao.list_members(current_user.id)
    exercises = dao.list_exercises(active_only=True)
    return render_template("training/trainer.html", role="Huấn luyện viên", members=members,
                           exercises=exercises, editing=editing,
                           editing_member=next((m for m in members if editing and m.code == editing.member_code), None),
                           assigned_codes={member.code for member in members},
                           workouts=training.schedule(current_user),
                           limit=TrainingRule.weekly_limit(), account_name=training.trainer_name(current_user.email)), 400 if request.method == "POST" else 200


@app.post("/trainer/workouts/<int:workout_id>/cancel")
@login_required
def cancel_workout(workout_id):
    require_role(UserRole.TRAINER)
    try:
        training.cancel_workout(current_user, workout_id)
        db.session.commit()
        flash("Đã hủy lịch tập.", "success")
    except ValueError as error:
        db.session.rollback()
        flash(str(error), "danger")
    return redirect(url_for("trainer_home"))


# Khởi chạy
if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run()
