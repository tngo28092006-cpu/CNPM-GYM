import os
import re
from unittest.mock import patch

from werkzeug.security import check_password_hash

from tests.test_auth import AppTestCase
from index import app
from GymApp import dao, db
from GymApp.models import Invoice, Member, Payment, User, UserRole, init_catalog


class RegistrationTest(AppTestCase):
    def setUp(self):
        super().setUp()
        with app.app_context():
            init_catalog()
        self.form = dict(name="Lê An", email="An@example.org", phone="0912345678",
                         gender="Nữ", birth_year="2000", password="example456", confirm="example456",
                         csrf_token=self.token("/register"))
        config = patch.dict(os.environ, SMTP_HOST="")
        config.start()
        self.addCleanup(config.stop)

    def register(self, **changes):
        return self.client.post("/register", data={**self.form, **changes}, follow_redirects=True)

    def test_account_then_plan(self):
        self.assertIn('href="/register"', self.client.get("/").text)
        response = self.register(role="admin")
        self.assertIn("Đăng ký thành công", response.text)
        with app.app_context():
            info = Member.query.one()
            self.assertEqual((info.gender, info.birth_year, info.trainer_id), ("Nữ", 2000, None))
            self.assertIn(info.code, response.text)
            self.assertEqual(info.user.role, UserRole.MEMBER)
            self.assertEqual(info.user.email, "an@example.org")
            self.assertTrue(check_password_hash(info.user.password_hash, self.form["password"]))
            self.assertEqual(Invoice.query.count(), 0)
        self.assertEqual(self.login(self.form["phone"], self.form["password"]).location, "/member")
        token = self.token("/member")
        self.assertEqual(self.client.get("/register").location, "/member")
        self.assertEqual(self.client.post("/member/plan", data={"plan": "GT_01"}).status_code, 400)
        for _ in range(2):
            self.client.post("/member/plan", data=dict(plan="GT_01", member_code="OTHER", amount=1,
                                                       method="online", csrf_token=token))
        self.assertIn("Chờ thanh toán", self.client.get("/member").text)
        with app.app_context():
            invoice = Invoice.query.one()
            self.assertEqual(invoice.pending_code, Member.query.one().code)
            self.assertEqual(invoice.amount, 500000)
            self.assertEqual(Payment.query.count(), 0)

    def test_counter_confirmation(self):
        self.assertIn("thanh toán tại quầy", self.register(plan="GT_02").text)
        with app.app_context():
            invoice = Invoice.query.one()
            self.assertIsNone(invoice.payment_id)
            self.assertEqual(Member.query.one().months, 0)
            today = dao.today_vn()
            report = dao.monthly_report(today.year)
            self.assertEqual(sum(report["registrations"]), 1)
            self.assertEqual(sum(report["revenue"]), 0)
            self.assertEqual(report["active"], 0)
            path = f"/reception/confirm/{invoice.id}"
        self.login("receptionist@example.org")
        self.assertIn("Lê An", self.client.get("/reception").text)
        token = self.token("/reception")
        self.assertEqual(self.client.post("/member/plan", data=dict(csrf_token=token)).status_code, 403)
        self.client.post(path, data=dict(csrf_token=token))
        with app.app_context():
            self.assertEqual(Member.query.one().months, 3)
            self.assertEqual(Payment.query.one().amount, 1200000)
            self.assertEqual(dao.monthly_report(today.year)["active"], 1)
        self.client.post("/logout", data=dict(csrf_token=token))
        self.assertEqual(self.login("an@example.org", self.form["password"]).location, "/member")
        self.assertIn("Gói còn hạn", self.client.get("/member").text)

    def test_rejected_registration(self):
        for values in [dict(csrf_token=""), dict(name=" "), dict(gender=""), dict(birth_year=3000),
                       dict(phone="09"), dict(email=""), dict(email="a@b"), dict(confirm="mistake"),
                       dict(password="        ", confirm="        "), dict(plan="bad"),
                       dict(email="ADMIN@example.org"), dict(phone="0900000000")]:
            with self.subTest(values=values):
                response = self.register(**values)
                self.assertEqual(response.status_code, 400)
                self.assertNotIn(self.form["password"], response.text)
        with app.app_context():
            self.assertEqual(User.query.count(), len(UserRole))
            self.assertEqual(Member.query.count(), 0)
            self.assertEqual(Invoice.query.count(), 0)
        self.assertIn("Đăng ký thành công", self.register().text)
        self.assertEqual(self.register(phone="0912345679").status_code, 400)
        self.assertEqual(self.register(email="other@example.org").status_code, 400)

    @patch.dict(os.environ, SMTP_HOST="smtp.example.org", SMTP_PORT="587",
                SMTP_USER="gym@example.org", SMTP_PASSWORD="test-only")
    @patch("GymApp.services.mail.smtplib.SMTP")
    def test_confirmation_email(self, smtp):
        response = self.register()
        self.assertIn("Đăng ký thành công", response.text)
        self.assertIn("Đã gửi email xác nhận", response.text)
        server = smtp.return_value
        server.starttls.assert_called_once()
        server.send_message.assert_called_once()
        mail = server.send_message.call_args.args[0]
        self.assertEqual(mail["To"], "an@example.org")
        self.assertIn("HV_", mail.get_content())
        self.assertNotIn(self.form["password"], mail.get_content())
        smtp.side_effect = OSError("offline")
        response = self.register(email="new@example.org", phone="0981111111")
        self.assertIn("Đăng ký thành công", response.text)
        self.assertIn("chưa gửi được email xác nhận", response.text)
        with app.app_context():
            self.assertEqual(Member.query.count(), 2)


    @patch.dict(os.environ, SMTP_HOST="smtp.example.org", SMTP_PORT="587",
                SMTP_USER="gym@example.org", SMTP_PASSWORD="test-only")
    @patch("GymApp.services.mail.smtplib.SMTP")
    def test_counter_email(self, smtp):
        self.login("receptionist@example.org")
        form = {**self.form, "csrf_token": self.token("/reception"),
                "action": "register", "plan": "GT_01"}
        self.client.post("/reception", data={**form, "plan": "bad"})
        smtp.assert_not_called()
        response = self.client.post("/reception", data=form, follow_redirects=True)
        self.assertIn("Đã gửi email xác nhận", response.text)
        mail = smtp.return_value.send_message.call_args.args[0]
        self.assertEqual(mail["To"], "an@example.org")
        self.assertIn("HV_", mail.get_content())
        self.assertNotIn(self.form["password"], mail.get_content())
        self.client.post("/reception", data=form)
        smtp.assert_called_once()

    def test_shared_registration_fields(self):
        fields = ("name", "gender", "birth_year", "phone", "email", "password", "confirm")
        online = self.client.get("/register").text
        self.login("receptionist@example.org")
        counter = self.client.get("/reception").text
        for page in (online, counter):
            for field in fields:
                self.assertIn(f'name="{field}"', page)
            ids = re.findall(r'\bid="([^"]+)"', page)
            self.assertEqual(len(ids), len(set(ids)))
            self.assertIn('data-password=', page)
        self.assertIn('id="register-plan"', counter)
        self.assertIn('id="renew-plan"', counter)
        self.assertIn('Chọn gói tập', counter)
