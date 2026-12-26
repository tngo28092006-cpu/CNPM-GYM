import os
import re
import unittest

# Mặc định kiểm thử SQLite trong bộ nhớ; chỉ dùng MySQL trên database thử nghiệm trống.
from sqlalchemy import inspect
from sqlalchemy.engine import make_url

TEST_DATABASE_URL = os.environ.get("GYM_TEST_MYSQL_URL") or "sqlite://"
TEST_URL = make_url(TEST_DATABASE_URL)
if TEST_DATABASE_URL != "sqlite://" and (
        TEST_URL.drivername != "mysql+pymysql"
        or TEST_URL.host not in ("127.0.0.1", "localhost")
        or TEST_URL.database != "cnpm_gym_test"):
    raise RuntimeError("Chỉ được kiểm thử MySQL cục bộ với CSDL riêng cnpm_gym_test.")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["SECRET_KEY"] = "nptgym-tests-only"
os.environ["SMTP_HOST"] = ""  # Kiểm thử không gửi email thật.
from index import app
from GymApp import db
from werkzeug.security import generate_password_hash
from GymApp.models import User, UserRole, init_catalog
from sqlalchemy.exc import StatementError


# Dữ liệu và thao tác dùng chung
class AppTestCase(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        with app.app_context():
            if db.engine.url != TEST_URL:
                raise RuntimeError("Đang kết nối nhầm CSDL, dừng kiểm thử.")
            schema = inspect(db.engine)
            if schema.get_table_names() or schema.get_view_names():
                raise RuntimeError("CSDL thử nghiệm phải trống, không tự xóa dữ liệu đang có.")
            self.addCleanup(self.clean_test_db)
            db.create_all()
            for i, role in enumerate(UserRole):
                db.session.add(User(email=role.value+"@example.org", phone="090000000"+str(i),
                                    password_hash=generate_password_hash("example123"), role=role))
            db.session.commit()

    def clean_test_db(self):
        with app.app_context():
            if db.engine.url != TEST_URL:
                raise RuntimeError("Đang kết nối nhầm CSDL, không xóa bảng.")
            db.session.rollback()
            db.drop_all()

    def token(self, path):
        html = self.client.get(path).text
        return re.search('name="csrf_token" value="([^"]+)"', html)[1]

    def login(self, name, password="example123"):
        return self.client.post("/", data=dict(username=name, password=password,
                                               csrf_token=self.token("/"), remember="on"))


# Đăng nhập
class LoginTest(AppTestCase):
    def test_access(self):
        self.assertEqual(self.client.get("/admin").status_code, 302)
        self.assertEqual(self.client.post("/login").status_code, 400)
        for name in ["0900000000", "admin@example.org"]:
            self.assertEqual(self.login(name).location, "/admin")
            self.assertEqual(self.client.get("/admin").status_code, 200)
            self.client.post("/logout", data=dict(csrf_token=self.token("/admin")))
            self.assertEqual(self.client.get("/admin").status_code, 302)

    def test_rejected(self):
        self.assertIn('role="alert"', self.login("member@example.org").text)
        self.assertIn('role="alert"', self.login("admin@example.org", "wrong").text)
        self.assertEqual(self.client.get("/admin").status_code, 302)

    def test_role_mapping(self):
        with app.app_context():
            user = User(email="new@example.org", phone="0123456789", password_hash="unused")
            db.session.add(user)
            db.session.commit()
            self.assertIs(user.role, UserRole.MEMBER)
            stored = db.session.execute(db.text("SELECT role FROM gym_users")).scalars()
            self.assertEqual(set(stored), {role.value for role in UserRole})
            user.role = "adimn"
            with self.assertRaises(StatementError):
                db.session.flush()
            db.session.rollback()

    def test_role_access_matrix(self):
        from GymApp import dao
        from GymApp.models import Member
        with app.app_context():
            init_catalog()
            user = User.query.filter_by(role=UserRole.MEMBER).one()
            db.session.add(Member(code="HV_TEST", name="An", phone=user.phone,
                                  user=user, months=0, registered=dao.today_vn()))
            db.session.commit()
        homes = {UserRole.ADMIN: "/admin", UserRole.MEMBER: "/member",
                 UserRole.TRAINER: "/trainer", UserRole.CASHIER: "/cashier",
                 UserRole.RECEPTIONIST: "/reception"}
        protected = [*homes.items(), (UserRole.RECEPTIONIST, "/reception/members")]
        posts = [
            ({UserRole.ADMIN}, "/admin/rules"),
            ({UserRole.RECEPTIONIST}, "/reception/confirm/0"),
            ({UserRole.MEMBER}, "/member/plan"),
            ({UserRole.MEMBER}, "/member/trainer"),
            ({UserRole.RECEPTIONIST, UserRole.MEMBER}, "/invoices/0/cancel"),
            ({UserRole.TRAINER}, "/trainer/workouts/0/edit"),
            ({UserRole.TRAINER}, "/trainer/workouts/0/cancel"),
        ]
        for role, home in homes.items():
            self.client = app.test_client()
            self.assertEqual(self.login(role.value + "@example.org").location, home)
            token = self.token(home)
            for owner, path in protected:
                self.assertEqual(self.client.get(path).status_code, 200 if role == owner else 403)
            for allowed, path in posts:
                if path and role not in allowed:
                    self.assertEqual(self.client.post(path, data=dict(csrf_token=token)).status_code, 403)

    def test_management(self):
        from GymApp.models import Exercise, Plan
        with app.app_context():
            init_catalog()
        self.login("admin@example.org")
        token = self.token("/admin")

        def submit(section, **values):
            return self.client.post("/admin/manage/" + section, data=dict(csrf_token=token, **values))

        self.assertEqual(submit("plans", action="update", code="GT_01", price=-1).status_code, 400)
        self.assertEqual(submit("plans", action="update", code="GT_01", price=640000).status_code, 200)
        move = dict(code="BT_021", name="Squat", group="Chân", equipment="Tạ", status="Đang sử dụng")
        self.assertEqual(submit("moves", action="create", **move).status_code, 200)
        move["status"] = "Ngừng sử dụng"
        self.assertEqual(submit("moves", action="update", **move).status_code, 200)
        with app.app_context():
            init_catalog()
            self.assertEqual(db.session.get(Plan, "GT_01").price, 640000)
            self.assertEqual(db.session.get(Exercise, "BT_021").status, move["status"])
        self.assertEqual(submit("moves", action="delete", code="BT_021").status_code, 200)

    def test_profile(self):
        self.login("admin@example.org")
        data = dict(csrf_token=self.token("/admin"), email="new@example.org", phone="0912345678",
                    current="bad", password="changed123", confirm="changed123")
        self.assertEqual(self.client.post("/admin/manage/profile", data=data).status_code, 400)
        data.update(current="example123")
        self.assertEqual(self.client.post("/admin/manage/profile", data=data).status_code, 200)
        self.client.post("/logout", data=dict(csrf_token=data["csrf_token"]))
        self.assertEqual(self.login("new@example.org", "changed123").location, "/admin")

    def test_admin_scope(self):
        self.login("admin@example.org")
        for section in ["stats", "plans", "moves", "rules"]:
            self.assertEqual(self.client.get("/admin?section=" + section).status_code, 200)
        token = self.token("/admin")
        for section in ["members", "staff", "trainers", "schedule", "cashiers", "passwords"]:
            self.assertEqual(self.client.get("/admin?section=" + section).status_code, 404)
            result = self.client.post("/admin/manage/" + section, data=dict(csrf_token=token))
            self.assertEqual(result.status_code, 404)
        self.assertEqual(self.client.post("/admin/members", data=dict(csrf_token=token)).status_code, 404)
        self.assertEqual(self.client.get("/admin/data").status_code, 404)

    def test_admin_can_only_change_own_password(self):
        from GymApp import dao
        self.login("admin@example.org")
        self.assertNotIn("Mật khẩu hội viên", self.client.get("/admin").text)
        token = self.token("/admin")
        form = dict(csrf_token=token, email="admin@example.org", phone="0900000000",
                    current="example123", password="newpass123", confirm="newpass123")
        self.assertEqual(self.client.post("/admin/member-password", data={
            **form, "member": "member@example.org"
        }).status_code, 404)
        # Thông tin tài khoản khác gửi thêm không thay đổi đối tượng được cập nhật.
        self.assertEqual(self.client.post("/admin/manage/profile", data={
            **form, "member": "member@example.org", "user_id": 2
        }).status_code, 200)
        with app.app_context():
            self.assertTrue(dao.auth_user("admin@example.org", "newpass123"))
            self.assertFalse(dao.auth_user("admin@example.org", "example123"))
            for role in UserRole:
                if role != UserRole.ADMIN:
                    self.assertTrue(dao.auth_user(role.value + "@example.org", "example123"))
                    self.assertFalse(dao.auth_user(role.value + "@example.org", "newpass123"))
        self.client.post("/logout", data=dict(csrf_token=token))
        self.assertNotIn("Quên mật khẩu?", self.client.get("/login").text)

    def test_seed_default_uses_json(self):
        from unittest.mock import patch
        with patch("GymApp.services.demo.create_demo_members") as members, patch(
                "GymApp.services.demo.create_demo_revenue") as revenue:
            result = app.test_cli_runner().invoke(args=["seed-demo"])
            self.assertEqual(result.exit_code, 0, result.output)
            members.assert_called_once_with(update_accounts=False)
            revenue.assert_called_once()

    def test_statistics(self):
        from datetime import date
        from unittest.mock import patch
        from GymApp.models import Member, Payment
        from GymApp import dao
        with app.app_context(), patch("GymApp.dao.today_vn", return_value=date(2026, 2, 28)):
            for i, start in enumerate([date(2025, 12, 1), date(2026, 1, 31), date(2026, 2, 1)]):
                db.session.add(Member(code=str(i), phone=str(i), name="An",
                                      registered=start, months=1))
                db.session.add(Payment(amount=500000, paid_on=start))
            db.session.commit()
            result = dao.monthly_report(2026)
            # Ngày 28/02, gói 30 ngày mua ngày 31/01 vẫn còn hạn.
            self.assertEqual(result["active"], 2)
            self.assertEqual(result["registrations"], [1, 1] + [0]*10)
            self.assertEqual(result["revenue"], [500000, 500000] + [0]*10)
            self.assertEqual(dao.monthly_report(2025)["revenue"][11], 500000)
            self.login("admin@example.org")
            page = self.client.get("/admin?section=stats").text
            self.assertIn("Doanh thu tháng 02/2026", page)
            self.assertIn("500.000 ₫", page)
            self.assertNotIn("1.000.000 ₫", page)
            self.assertNotIn('name="year"', page)
            self.assertNotIn("Cả năm", page)
            self.assertNotIn("Bảng số liệu", page)
            self.assertNotIn("<table", page)
            self.assertEqual(page.count("<canvas"), 2)

    def test_membership_expiry(self):
        from datetime import date
        from GymApp import dao
        for start in [date(2026, 12, 22), date(2026, 1, 31), date(2028, 2, 29)]:
            for months in (0, 1, 2, 3, 6, 12):
                self.assertEqual((dao.expiry(start, months) - start).days, months * 30)

    def test_update_expiry(self):
        from datetime import date
        from GymApp import dao
        from GymApp.models import Member, Payment, Invoice
        from GymApp.services import billing
        with app.app_context():
            init_catalog()
            member = Member(code="A", name="Mai", phone="0901234567",
                            registered=date(2026, 12, 22), months=1)
            db.session.add(member)
            db.session.flush()
            # Mua lần đầu, gia hạn sớm rồi mua lại sau khi hết hạn.
            for paid, end in [(date(2026, 12, 22), date(2027, 1, 22)),
                              (date(2027, 1, 10), date(2027, 2, 22)),
                              (date(2027, 3, 1), date(2027, 4, 1))]:
                payment = Payment(member_code=member.code, paid_on=paid, amount=500000)
                db.session.add(payment)
                db.session.flush()
                db.session.add(Invoice(member=member, member_name=member.name, plan_name="Cơ bản",
                                       created=paid, months=1, amount=payment.amount,
                                       payment_id=payment.id, valid_until=end))
            billing.create_invoice(member, "GT_01")
            db.session.commit()
        result = app.test_cli_runner().invoke(args=["update-expiry"])
        self.assertEqual(result.exit_code, 0, result.output)
        with app.app_context():
            self.assertEqual([i.valid_until for i in Invoice.query.order_by(Invoice.id)],
                             [date(2027, 1, 21), date(2027, 2, 20), date(2027, 3, 31), None])
            self.assertEqual(dao.membership_end(Member.query.one()), date(2027, 3, 31))
            self.assertEqual(billing.update_expiry(), 0)
            self.assertEqual(sum(p.amount for p in Payment.query), 1500000)

    def test_weekly_limit(self):
        from datetime import date
        from GymApp.models import Member, TrainingRule, Workout
        self.login("admin@example.org")
        token = self.token("/admin")
        response = self.client.post("/admin/rules", data=dict(csrf_token=token, max_days=1),
                                    follow_redirects=True)
        self.assertEqual(response.text.count("Đã lưu quy định tập luyện."), 1)
        for n in [0, 8, "abc"]:
            self.client.post("/admin/rules", data=dict(csrf_token=token, max_days=n))
        with app.app_context():
            self.assertEqual(TrainingRule.weekly_limit(), 1)
            db.session.add(Member(code="A", phone="0901234567", name="An",
                                  registered=date(2026, 1, 1), months=12))
            db.session.commit()

            def book(day, status="Đã xác nhận"):
                db.session.add(Workout(member_code="A", day=date(2026, 1, day),
                                       trainer="B", status=status))

            book(5)
            book(5)
            book(6, "Đã hủy")
            book(12)
            db.session.commit()
            book(11)
            with self.assertRaises(ValueError):
                db.session.commit()
            db.session.rollback()
            self.assertEqual(Workout.query.count(), 4)

    def test_counter(self):
        from GymApp import dao
        from GymApp.models import Invoice, Payment, Plan, Member

        with app.app_context():
            init_catalog()
        self.assertEqual(self.login("receptionist@example.org").location, "/reception")
        token = self.token("/reception")
        data = dict(csrf_token=token, action="register", name="Hà Mai", email="mai@test.vn",
                    phone="0901122334", gender="Nữ", birth_year=2000, password="testpass1",
                    confirm="testpass1", plan="GT_01", amount=1, role="admin")
        self.assertEqual(self.client.get("/cashier").status_code, 403)
        self.assertEqual(self.client.get("/admin").status_code, 403)
        self.client.post("/reception", data={**data, "plan": "bad"})
        with app.app_context():
            self.assertEqual(Member.query.count(), 0)
            self.assertIsNone(User.query.filter_by(email=data["email"]).first())
        self.assertEqual(self.client.post("/reception", data=data).status_code, 302)
        self.assertIn("đã được sử dụng", self.client.post("/reception", data=data).text)
        with app.app_context():
            info = Member.query.one()
            self.assertEqual(info.user.role, UserRole.MEMBER)
            invoice = Invoice.query.one()
            code = invoice.member_code
            path = f"/reception/confirm/{invoice.id}"
            year = dao.today_vn().year
            self.assertEqual(dao.monthly_report(year)["active"], 0)
            self.assertEqual(Payment.query.count(), 0)
            db.session.get(Plan, "GT_01").price = 900000
            db.session.commit()

        self.client.post("/logout", data=dict(csrf_token=token))
        self.assertEqual(self.login("cashier@example.org").location, "/cashier")
        token = self.token("/cashier")
        self.assertNotIn("Hà Mai", self.client.get("/cashier").text)
        self.assertEqual(self.client.post(path, data=dict(csrf_token=token)).status_code, 403)
        self.assertEqual(self.client.get("/reception").status_code, 403)
        self.client.post("/logout", data=dict(csrf_token=token))
        self.login("receptionist@example.org")
        token = self.token("/reception")
        for _ in range(2):
            self.client.post(path, data=dict(csrf_token=token, amount=1))
        with app.app_context():
            payment = Payment.query.one()
            self.assertEqual(payment.amount, 500000)
            self.assertEqual(Invoice.query.one().payment_id, payment.id)
            self.assertEqual(dao.monthly_report(year)["active"], 1)
            self.assertEqual(sum(dao.monthly_report(year)["revenue"]), 500000)
            first_end = dao.membership_end(Member.query.one())
            self.assertEqual((first_end - payment.paid_on).days, 30)

        self.client.post("/reception", data=dict(csrf_token=token, action="renew", member=code, plan="GT_01"))
        with app.app_context():
            next_id = Invoice.query.filter_by(pending_code=code).one().id
        self.client.post(f"/reception/confirm/{next_id}", data=dict(csrf_token=token))
        with app.app_context():
            self.assertEqual((dao.membership_end(Member.query.one()) - first_end).days, 30)
            self.assertEqual(Payment.query.count(), 2)
        self.client.post("/logout", data=dict(csrf_token=token))
        self.login("cashier@example.org")
        history = self.client.get("/cashier?q=" + code).text
        self.assertIn("500.000 ₫", history)
        self.assertIn("900.000 ₫", history)
        self.assertNotIn("500.000 ₫", self.client.get("/cashier?q=unknown").text)
        receipt = self.client.get("/cashier/invoices/1").text
        self.assertIn("receptionist@example.org", receipt)
        self.assertNotIn("In hóa đơn", receipt)
        self.client.post("/logout", data=dict(csrf_token=self.token("/cashier")))
        self.assertEqual(self.login(data["phone"], "testpass1").location, "/member")
        self.assertIn("Gói còn hạn", self.client.get("/member").text)
        self.assertEqual(self.client.get("/cashier/invoices/1").status_code, 403)

    def test_old_payment(self):
        from GymApp import dao
        from GymApp.models import Payment
        with app.app_context():
            db.session.add(Payment(paid_on=dao.today_vn(), amount=300000, member_code="HV_001"))
            db.session.commit()
        self.login("cashier@example.org")
        self.assertIn("300.000 ₫", self.client.get("/cashier?q=HV_001").text)
        self.assertIn("Giao dịch cũ", self.client.get("/cashier/invoices/1").text)
        self.assertEqual(self.client.get("/cashier/invoices/2").status_code, 404)

    def test_staff_creation(self):
        for i, role in enumerate(["receptionist", "cashier"]):
            args = ["init-staff", role, "--email", role+"2@test.vn", "--phone", "098112345"+str(i)]
            result = app.test_cli_runner().invoke(args=args, input="example123\nexample123\n")
            self.assertEqual(result.exit_code, 0, result.output)
            with app.app_context():
                self.assertEqual(User.query.filter_by(email=args[3]).one().role.value, role)

    def test_trainer_login(self):
        self.assertEqual(self.login("trainer@example.org").location, "/trainer")
        self.assertIn("trainer@example.org", self.client.get("/trainer").text)
        for url in ("/admin", "/reception", "/cashier", "/member"):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_month_filter(self):
        from datetime import date
        from GymApp import dao
        from GymApp.models import Payment, Member
        with app.app_context():
            for i, day in enumerate((date(2024, 2, 29), date(2024, 3, 1))):
                db.session.add(Payment(amount=500000, paid_on=day))
                db.session.add(Member(code=str(i), name="An", phone=str(i), months=1, registered=day))
            db.session.commit()
            result = dao.monthly_report(2024)
            self.assertEqual(result["revenue"][1:3], [500000, 500000])
            self.assertEqual(result["registrations"][1:3], [1, 1])
        from unittest.mock import patch
        self.login("admin@example.org")
        with patch("GymApp.dao.today_vn", return_value=date(2024, 3, 2)):
            page = self.client.get("/admin?section=stats&year=2023&month=2").text
            self.assertIn("Doanh thu tháng 02/2024", page)
            self.assertIn("500.000 ₫", page)
            self.assertIn("Hội viên đăng ký tháng 02/2024", page)
            self.assertIn("0 ₫", self.client.get("/admin?month=1").text)
        for invalid in ["0", "13", "abc"]:
            self.assertEqual(self.client.get("/admin?month=" + invalid).status_code, 400)

    def test_demo_revenue(self):
        from datetime import date
        from unittest.mock import patch
        from GymApp.services.demo import create_demo_members, create_demo_revenue
        from GymApp.models import Invoice, Payment, Member
        from GymApp import dao
        today = date(2026, 12, 26)
        with (app.app_context(), patch("GymApp.services.demo.today_vn", return_value=today),
              patch("GymApp.dao.today_vn", return_value=today)):
            init_catalog()
            trainer = User.query.filter_by(role=UserRole.TRAINER).first()
            trainer.email = "hlvphuc@nptgym.com"
            create_demo_members()
            original = db.session.get(Member, "HV_901")
            original.user.email = "hv01@nptgym.test"
            original.user.password_hash = generate_password_hash("123456")
            another = db.session.get(Member, "HV_911")
            another.user.email = "nptgym261demo911@gmail.com"
            old_hash = original.user.password_hash
            db.session.commit()
            create_demo_members()
            self.assertEqual(Member.query.count(), 100)
            self.assertEqual(original.user.password_hash, old_hash)
            self.assertEqual(original.user.email, "hv01@nptgym.test")
            self.assertTrue(dao.auth_user("nptgym261demo911@gmail.com", "12345678"))
            self.assertTrue(Member.query.filter_by(trainer_id=trainer.id).first())
            self.assertTrue(Member.query.filter_by(trainer_id=None).first())
            db.session.add(Payment(member_code=original.code, amount=123000, paid_on=original.registered))
            db.session.commit()
            create_demo_revenue()
            first = Payment.query.count()
            self.assertEqual(original.months, 0)
            self.assertFalse(Invoice.query.filter_by(member_code=original.code).first())
            self.assertGreater(first, 100)
            report = dao.monthly_report(2026)
            self.assertEqual(sum(report["registrations"]), 100)
            self.assertTrue(all(report["revenue"]))
            self.assertTrue(0 < report["active"] < 95)
            self.assertEqual(Invoice.query.filter_by(payment_id=None).count(), 4)
            self.assertEqual(report["demo_total"], sum(p.amount for p in Payment.query) - 123000)
            # Đồng bộ cả hai nhóm tài khoản mẫu cũ mà không thay đổi hóa đơn.
            invoice_count = Invoice.query.count()
            ids = {m.code: m.user_id for m in Member.query.all()}
            staff = User.query.filter_by(role=UserRole.ADMIN).one()
            staff_hash = staff.password_hash
            staff.email = "nptgymhv911@gmail.com"
            db.session.commit()
            runner = app.test_cli_runner()
            conflict = runner.invoke(args=["seed-demo", "--update-accounts"])
            self.assertNotEqual(conflict.exit_code, 0)
            self.assertEqual(original.user.email, "hv01@nptgym.test")
            self.assertEqual(original.user.password_hash, old_hash)
            staff.email = "admin@example.org"
            db.session.commit()
            result = runner.invoke(args=["seed-demo", "--update-accounts"])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("Cập nhật 2 tài khoản cũ", result.output)
            self.assertTrue(dao.auth_user("nptgymhv901@gmail.com", "12345678"))
            self.assertTrue(dao.auth_user("nptgymhv911@gmail.com", "12345678"))
            self.assertFalse(dao.auth_user("nptgymhv901@gmail.com", "123456"))
            self.assertFalse(dao.auth_user("hv01@nptgym.test", "123456"))
            self.assertFalse(dao.auth_user("nptgym261demo911@gmail.com", "12345678"))
            self.assertEqual(staff.password_hash, staff_hash)
            self.assertEqual({m.code: m.user_id for m in Member.query.all()}, ids)
            hashes = {m.user_id: m.user.password_hash for m in Member.query.all()}
            result = runner.invoke(args=["seed-demo", "--update-accounts"])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("Cập nhật 0 tài khoản cũ", result.output)
            self.assertEqual({m.user_id: m.user.password_hash for m in Member.query.all()}, hashes)
            create_demo_revenue()
            self.assertEqual(Payment.query.count(), first)
            self.assertEqual(Invoice.query.count(), invoice_count)
            self.assertEqual(dao.monthly_report(2026), report)
            demo_id = Invoice.query.filter_by(confirmed_by=Invoice.DEMO).first().payment_id

        self.login("cashier@example.org")
        history = self.client.get("/cashier").text
        self.assertIn("HD_", history)
        self.assertNotIn(">Mẫu<", history)
        receipt = self.client.get(f"/cashier/invoices/{demo_id}").text
        self.assertIn(f"HD_{demo_id:04}", receipt)
        self.assertNotIn("Hóa đơn mẫu", receipt)
        self.assertNotIn("Không có giá trị thanh toán", receipt)
        self.assertNotIn("In hóa đơn", receipt)
        self.assertIn("Tổng đã thu", receipt)
        self.assertIn("Ngày hết hạn", receipt)

    def test_member_password(self):
        from datetime import date
        from GymApp.models import Member
        with app.app_context():
            user = User.query.filter_by(role=UserRole.MEMBER).one()
            db.session.add(Member(code="HV_900", name="Mai", registered=date.today(),
                                  months=0, phone=user.phone, user=user))
            db.session.commit()

        self.login("member@example.org")
        token = self.token("/member")
        data = dict(current="example123", password="new-pass89", confirm="new-pass89",
                    csrf_token=token, username="admin@example.org")
        self.assertEqual(self.client.post("/member").status_code, 400)
        for invalid in (dict(current="wrong"), dict(confirm="mismatch"),
                        dict(password="short", confirm="short"),
                        dict(password="example123", confirm="example123")):
            response = self.client.post("/member", data={**data, **invalid})
            self.assertEqual(response.status_code, 400)
            self.assertIn('role="alert"', response.text)
        result = self.client.post("/member", data=data, follow_redirects=True)
        self.assertIn("Đã đổi mật khẩu thành công", result.text)
        self.client.post("/logout", data=dict(csrf_token=token))
        self.assertIsNone(self.login("member@example.org").location)
        self.assertEqual(self.login("member@example.org", "new-pass89").location, "/member")
        self.client.post("/logout", data=dict(csrf_token=self.token("/member")))
        self.assertEqual(self.login("admin@example.org").location, "/admin")
        self.assertEqual(self.client.post("/member", data={"csrf_token": self.token("/admin")}).status_code, 403)
