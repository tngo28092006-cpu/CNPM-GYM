from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

from tests.test_auth import AppTestCase
from index import app
from GymApp import db
from GymApp.models import (Member, Payment, TrainingRule, User,
                           UserRole, Workout, WorkoutExercise, init_catalog)


class TrainingTest(AppTestCase):
    def setUp(self):
        super().setUp()
        now = datetime(2026, 12, 21, 9, tzinfo=timezone(timedelta(hours=7)))
        clock = patch("GymApp.dao.now_vn", return_value=now)
        clock.start()
        self.addCleanup(clock.stop)
        with app.app_context():
            init_catalog()
            trainer = User.query.filter_by(role=UserRole.TRAINER).one()
            account = User.query.filter_by(role=UserRole.MEMBER).one()
            other = User(email="other@example.org", phone="0900888800", role=UserRole.TRAINER,
                         password_hash=trainer.password_hash)
            db.session.add(other)
            for code in ["A", "B", "C"]:
                db.session.add(Member(code=code, name="Học viên " + code, phone="0900111" + str(ord(code)),
                                      registered=date(2026, 12, 1), months=1))
            db.session.flush()
            db.session.get(Member, "A").user = account
            self.trainer = trainer.id
            self.other = other.id
            self.member = account.id
            db.session.get(Member, "B").trainer_id = self.trainer
            db.session.get(Member, "C").trainer_id = self.other
            db.session.commit()
        self.login("member@example.org")
        self.choose(self.trainer)
        self.switch("trainer")

    def choose(self, trainer_id):
        return self.client.post("/member/trainer", data=dict(trainer_id=trainer_id,
                                csrf_token=self.token("/member")), follow_redirects=True)

    def switch(self, name):
        self.client.post("/logout", data=dict(csrf_token=self.token(self.client.get("/").location)))
        self.login(name + "@example.org")

    def book(self, **changes):
        data = dict(member_code="A", day="2026-12-21",
                    exercise_code=["BT_001", "BT_002"], sets=["3", "4"], reps=["12", "8"],
                    csrf_token=self.token("/trainer"))
        data.update(changes)
        return self.client.post("/trainer", data=data)

    def test_schedule(self):
        page = self.client.get("/trainer").text
        self.assertNotIn('type="time"', page)
        self.assertIn("Học viên A", page)
        self.assertNotIn("Học viên C", page)
        self.assertEqual(self.book(member_code="C").status_code, 400)
        self.assertEqual(self.book(csrf_token="").status_code, 400)
        self.assertEqual(self.book().status_code, 302)
        self.assertIn("Squat", self.client.get("/trainer").text)
        self.switch("member")
        page = self.client.get("/member").text
        self.assertIn("21/12/2026", page)
        self.assertNotIn("00:00", page)
        self.assertNotIn("Giờ tập", page)
        self.assertIn("3 × 12", page)
        self.assertIn("4 × 8", page)
        self.assertEqual(self.client.post("/trainer", data=dict(csrf_token=self.token("/member"))).status_code, 403)
        for invalid in (self.member, -1, "", "abc", 10**30):
            self.assertIn("hợp lệ", self.choose(invalid).text)
        with app.app_context():
            self.assertEqual(db.session.get(Member, "A").trainer_id, self.trainer)
            self.assertEqual(Payment.query.count(), 0)

    def test_optional_trainer(self):
        self.assertEqual(self.book().status_code, 302)
        self.switch("member")
        result = self.choose(0)
        self.assertEqual(result.status_code, 200)
        self.assertIn("Đã lưu lựa chọn tự tập.", result.text)
        self.assertIn('value="0" selected>Không chọn huấn luyện viên', result.text)
        self.assertIn("3 × 12", result.text)
        with app.app_context():
            self.assertIsNone(db.session.get(Member, "A").trainer_id)
            self.assertEqual(Workout.query.count(), 1)
        self.switch("trainer")
        self.assertEqual(self.book(day="2026-12-22").status_code, 400)
        self.switch("member")
        self.assertEqual(self.choose(self.other).status_code, 200)
        with app.app_context():
            self.assertEqual(db.session.get(Member, "A").trainer_id, self.other)

    def test_trainer_display_names(self):
        with app.app_context():
            db.session.get(User, self.trainer).email = "hlvthang@nptgym.com"
            db.session.get(User, self.other).email = "hlvphuc@nptgym.com"
            db.session.commit()
        self.assertEqual(self.book().status_code, 302)
        self.switch("member")
        page = self.client.get("/member").text
        self.assertIn("HLV_Thắng", page)
        self.assertIn("HLV_Phúc", page)
        self.assertNotIn("hlvthang@nptgym.com", page)
        self.assertNotIn("hlvphuc@nptgym.com", page)
        self.assertEqual(self.choose(self.other).status_code, 200)
        with app.app_context():
            self.assertEqual(db.session.get(Member, "A").trainer_id, self.other)
            self.assertEqual(Workout.query.one().trainer, "HLV_Thắng")

    def test_old_schedule(self):
        with app.app_context():
            db.session.add(Workout(member_code="A", day=date(2026, 12, 22),
                                   trainer="An", status="Đã lên lịch", trainer_id=self.trainer))
            db.session.commit()
        self.assertEqual(self.book().status_code, 302)
        page = self.client.get("/trainer").text
        self.assertIn("22/12/2026", page)
        self.assertNotIn("10:00", page)
        self.assertNotIn("00:00", page)

    def test_same_day(self):
        self.assertEqual(self.book().status_code, 302)
        self.assertIn("đã được lưu", self.book().text)
        self.assertEqual(self.book(member_code="B").status_code, 302)
        self.assertEqual(self.book(reps=["8", "10"]).status_code, 302)
        self.switch("member")
        self.choose(self.other)
        self.switch("trainer")
        self.assertEqual(self.book().status_code, 400)
        self.switch("other")
        self.assertNotIn("3 × 12", self.client.get("/trainer").text)
        self.assertEqual(self.book(day="2026-12-22").status_code, 302)
        self.assertEqual(self.book(member_code="C").status_code, 302)

    def test_validation(self):
        cases = [dict(day="2026-12-20"), dict(day=""), dict(day="2026-02-30"), dict(day="2027-01-01"),
                 dict(sets=["1"]), dict(reps=["0", "1"]), dict(sets=["-2", "1"]),
                 dict(exercise_code=["BT_001", "BT_006"]), dict(exercise_code=["BT_001", "invalid"]),
                 dict(sets=["1", "2.5"]), dict(sets=["1", "9999999999"])]
        for values in cases:
            with self.subTest(values=values):
                self.assertEqual(self.book(**values).status_code, 400)
        with app.app_context():
            self.assertEqual(Workout.query.count(), 0)
            db.session.get(Member, "A").months = 0
            db.session.commit()
        self.assertIn("còn hạn", self.book().text)

    def test_limit_and_cancellation(self):
        with app.app_context():
            db.session.get(TrainingRule, 1).max_days = 1
            db.session.commit()
        self.assertEqual(self.book().status_code, 302)
        self.assertIn("tối đa 1 ngày", self.book(day="2026-12-22").text)
        with app.app_context():
            self.assertEqual(Workout.query.count(), 1)
            self.assertEqual(WorkoutExercise.query.count(), 2)
            workout_id = Workout.query.one().id
        self.switch("other")
        response = self.client.post(f"/trainer/workouts/{workout_id}/cancel",
                                    data=dict(csrf_token=self.token("/trainer")), follow_redirects=True)
        self.assertIn("Không tìm thấy lịch tập", response.text)
        self.switch("trainer")
        response = self.client.post(f"/trainer/workouts/{workout_id}/cancel",
                                    data=dict(csrf_token=self.token("/trainer")), follow_redirects=True)
        self.assertIn("Đã hủy lịch tập", response.text)
        self.assertEqual(self.book().status_code, 302)
        self.assertEqual(self.book(day="2026-12-28").status_code, 302)
        self.switch("admin")
        result = self.client.post("/admin/manage/moves", data=dict(action="delete", code="BT_001",
                                  csrf_token=self.token("/admin")))
        self.assertIn("Ngừng sử dụng", result.json["error"])
