import os
import re
import unittest

os.environ["DATABASE_URL"] = "sqlite://"
from index import app, db, User, generate_password_hash
from models import UserRole
from sqlalchemy.exc import StatementError


# Đăng nhập
class LoginTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        with app.app_context():
            db.create_all()
            for i, role in enumerate(UserRole):
                db.session.add(User(email=role.value+"@example.org", phone="090000000"+str(i),
                                    password_hash=generate_password_hash("example123"), role=role))
            db.session.commit()

    def tearDown(self):
        with app.app_context():
            assert str(db.engine.url) == "sqlite://"
            db.drop_all()

    def token(self, path):
        html = self.client.get(path).text
        return re.search('name="csrf_token" value="([^"]+)"', html)[1]

    def login(self, name, password="example123"):
        return self.client.post("/", data=dict(username=name, password=password,
                                               csrf_token=self.token("/"), remember="on"))

    def test_access(self):
        self.assertEqual(self.client.get("/admin").status_code, 302)
        self.assertEqual(self.client.post("/login").status_code, 400)
        for name in ["0900000000", "admin@example.org"]:
            self.assertEqual(self.login(name).location, "/admin")
            self.assertEqual(self.client.get("/admin").status_code, 200)
            self.client.post("/logout", data=dict(csrf_token=self.token("/admin")))
            self.assertEqual(self.client.get("/admin").status_code, 302)

    def test_rejected(self):
        for role in UserRole:
            if role != UserRole.ADMIN:
                self.assertIn('role="alert"', self.login(role.value+"@example.org").text)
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

    def test_management(self):
        from admin_actions import init_catalog
        from models import Exercise, Plan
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
        for section in ["members", "staff", "trainers", "schedule", "cashiers"]:
            self.assertEqual(self.client.get("/admin?section=" + section).status_code, 404)
            result = self.client.post("/admin/manage/" + section, data=dict(csrf_token=token))
            self.assertEqual(result.status_code, 404)
        self.assertEqual(self.client.post("/admin/members", data=dict(csrf_token=token)).status_code, 404)
        self.assertEqual(self.client.get("/admin/data").status_code, 404)

    def test_statistics(self):
        from datetime import date
        from unittest.mock import patch
        from models import Member, Payment
        import dao
        with app.app_context(), patch("dao.today_vn", return_value=date(2026, 2, 28)):
            for i, start in enumerate([date(2025, 12, 1), date(2026, 1, 31), date(2026, 2, 1)]):
                db.session.add(Member(code=str(i), phone=str(i), name="An",
                                      registered=start, months=1))
                db.session.add(Payment(amount=500000, paid_on=start))
            db.session.commit()
            result = dao.monthly_report(2026)
            self.assertEqual(result["active"], 1)
            self.assertEqual(result["registrations"], [1, 1] + [0]*10)
            self.assertEqual(result["revenue"], [500000, 500000] + [0]*10)
            self.assertEqual(dao.monthly_report(2025)["revenue"][11], 500000)
            self.login("admin@example.org")
            self.assertIn("1.000.000 ₫", self.client.get("/admin?section=stats&year=2026").text)

    def test_weekly_limit(self):
        from datetime import date, time
        from models import Member, TrainingRule, Workout
        self.login("admin@example.org")
        token = self.token("/admin")
        for n in [1, 0, 8, "abc"]:
            self.client.post("/admin/rules", data=dict(csrf_token=token, max_days=n))
        with app.app_context():
            self.assertEqual(TrainingRule.weekly_limit(), 1)
            db.session.add(Member(code="A", phone="0901234567", name="An",
                                  registered=date(2026, 1, 1), months=12))
            db.session.commit()

            def book(day, hour, status="Đã xác nhận"):
                db.session.add(Workout(member_code="A", day=date(2026, 1, day),
                                       starts=time(hour), trainer="B", status=status))

            book(5, 8)
            book(5, 9)
            book(6, 10, "Đã hủy")
            book(12, 8)
            db.session.commit()
            book(11, 8)
            with self.assertRaises(ValueError):
                db.session.commit()
            db.session.rollback()
            self.assertEqual(Workout.query.count(), 4)
