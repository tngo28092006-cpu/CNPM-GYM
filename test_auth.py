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

    # Tổng quan
    def test_dashboard(self):
        import dao
        self.assertEqual(self.client.get("/admin/data").status_code, 302)
        self.login("admin@example.org")
        token = self.token("/admin")

        def change(action, code, **fields):
            return self.client.post("/admin/members", data=dict(
                csrf_token=token, action=action, code=code, **fields))

        def data():
            return self.client.get("/admin/data").get_json()

        self.assertEqual(data()["members"], [])
        with app.app_context():
            dao.seed_demo()
            with self.assertRaises(ValueError):
                dao.seed_demo()
        before = data()
        self.assertEqual(len(before["members"]), 248)
        self.assertEqual(change("delete", "HV_248").status_code, 200)
        after = data()
        self.assertEqual(len(after["members"]), 247)
        self.assertEqual(len(after["schedule"]), 11)
        self.assertEqual(after["month"], before["month"])
        self.assertEqual(after["week"], before["week"])
        self.assertEqual(change("delete", "HV_248").status_code, 404)
        fields = dict(name="Test", phone="0988888888", months=1, registered=after["today"])
        self.assertEqual(change("create", "HV_249", **fields).status_code, 200)
        self.assertEqual(change("create", "HV_250", **fields).status_code, 409)
        self.assertEqual(sum(r[5] == "Hoạt động" for r in data()["members"]), 196)
        fields["registered"] = "01/01/2000"
        self.assertEqual(change("update", "HV_249", **fields).status_code, 200)
        self.assertEqual(sum(r[5] == "Hoạt động" for r in data()["members"]), 195)

    # Jinja2
    def test_admin_html(self):
        import dao
        self.login("admin@example.org")
        with app.app_context():
            dao.seed_demo()
        home = self.client.get("/admin").text
        self.assertIn("<b>248</b>", home)
        self.assertIn("<b>196</b>", home)
        self.assertIn("Nguyễn An", home)
        listing = self.client.get("/admin?section=members&q=HV_248").text
        self.assertIn("1 kết quả", listing)
        self.assertNotIn("HV_247", listing)
        for section in ("plans", "stats", "moves", "trainers", "staff", "schedule"):
            self.assertEqual(self.client.get("/admin?section=" + section).status_code, 200)
