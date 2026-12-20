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

    # QTV
    def test_management(self):
        from admin_actions import init_catalog, ROLES
        from models import Employee, Exercise, Notice, Plan
        with app.app_context():
            init_catalog()
        self.login("admin@example.org")
        token = self.token("/admin")

        def submit(section, **values):
            return self.client.post("/admin/manage/" + section, data=dict(csrf_token=token, **values))

        for section, role in ROLES.items():
            info = dict(code="NV_01", name="Minh", email="minh@example.org", phone="0981123456")
            self.assertEqual(submit(section, action="create", **info).status_code, 400)
            result = submit(section, action="create", password="new-secret", confirm="new-secret",
                            role="admin", **info)
            self.assertEqual(result.status_code, 200)
            self.assertIn(info["email"], self.client.get("/admin?section=" + section).text)
            with app.app_context():
                self.assertEqual(Employee.query.one().user.role, role)
            info["name"] = "Minh Anh"
            self.assertEqual(submit(section, action="update", **info).status_code, 200)
            self.assertEqual(submit("cashiers" if section == "staff" else "staff",
                                    action="delete", code="NV_01").status_code, 400)
            self.assertEqual(submit(section, action="delete", code="NV_01").status_code, 200)
            with app.app_context():
                self.assertFalse(User.query.filter_by(email=info["email"]).first())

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
            self.assertGreater(Notice.query.filter_by(seen=False).count(), 0)
        self.assertEqual(submit("moves", action="delete", code="BT_021").status_code, 200)
        self.assertEqual(submit("notices").status_code, 200)
        with app.app_context():
            self.assertEqual(Notice.query.filter_by(seen=False).count(), 0)

    def test_member_account(self):
        from models import MemberInfo
        self.login("admin@example.org")
        data = dict(csrf_token=self.token("/admin"), code="HV_777", action="create", name="An",
                    phone="0988234567", email="an@example.org", months=3, registered="01/01/2025",
                    gender="Nam", birth_year=2000, password="member123", confirm="member123")
        self.assertEqual(self.client.post("/admin/members", data=data).status_code, 200)
        self.assertIn("an@example.org", self.client.get("/admin?section=members").text)
        with app.app_context():
            self.assertEqual(MemberInfo.query.one().user.role, UserRole.MEMBER)
        data.update(action="update", email="admin@example.org")
        self.assertEqual(self.client.post("/admin/members", data=data).status_code, 409)
        data.update(action="delete")
        self.assertEqual(self.client.post("/admin/members", data=data).status_code, 200)
        with app.app_context():
            self.assertFalse(User.query.filter_by(email="an@example.org").first())
            self.assertTrue(User.query.filter_by(email="admin@example.org").first())

    def test_profile(self):
        self.login("admin@example.org")
        data = dict(csrf_token=self.token("/admin"), email="new@example.org", phone="0912345678",
                    current="bad", password="changed123", confirm="changed123")
        self.assertEqual(self.client.post("/admin/manage/profile", data=data).status_code, 400)
        data.update(current="example123")
        self.assertEqual(self.client.post("/admin/manage/profile", data=data).status_code, 200)
        self.client.post("/logout", data=dict(csrf_token=data["csrf_token"]))
        self.assertEqual(self.login("new@example.org", "changed123").location, "/admin")
