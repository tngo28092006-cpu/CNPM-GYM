import os
import re
import unittest

os.environ["DATABASE_URL"] = "sqlite://"
from index import app, db, User, generate_password_hash


# Đăng nhập
class LoginTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        with app.app_context():
            db.create_all()
            for i, role in enumerate(["admin", "member"]):
                db.session.add(User(email=role+"@example.org", phone="090000000"+str(i),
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
        self.assertIn('role="alert"', self.login("member@example.org").text)
        self.assertIn('role="alert"', self.login("admin@example.org", "wrong").text)
        self.assertEqual(self.client.get("/admin").status_code, 302)
