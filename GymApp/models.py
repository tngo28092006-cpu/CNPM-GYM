import json
from enum import Enum

import click
from sqlalchemy import inspect
from werkzeug.security import generate_password_hash

from flask_login import UserMixin

from GymApp import ROOT, create_app, db, init_mysql


# Phân quyền
class UserRole(Enum):
    ADMIN = "admin"
    MEMBER = "member"
    TRAINER = "trainer"
    RECEPTIONIST = "receptionist"
    CASHIER = "cashier"


# Tài khoản
class User(UserMixin, db.Model):
    __tablename__ = "gym_users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(128), unique=True, nullable=False)
    phone = db.Column(db.String(15), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(
        db.Enum(
            UserRole,
            values_callable=lambda roles: [role.value for role in roles],
            validate_strings=True,
            create_constraint=True,
        ),
        nullable=False,
        default=UserRole.MEMBER,
    )


# Hội viên
class Member(db.Model):
    __tablename__ = "gym_members"
    code = db.Column(db.String(32), primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    phone = db.Column(db.String(15), unique=True, nullable=False)
    months = db.Column(db.Integer, nullable=False)
    registered = db.Column(db.Date, nullable=False)
    gender = db.Column(db.String(20))
    birth_year = db.Column(db.Integer)
    user_id = db.Column(db.ForeignKey("gym_users.id"), unique=True)
    trainer_id = db.Column(db.ForeignKey("gym_users.id"), index=True)
    user = db.relationship(User, foreign_keys=[user_id])
    sessions = db.relationship("Workout", cascade="all, delete-orphan")


# Lịch tập
class Workout(db.Model):
    __tablename__ = "gym_workouts"
    id = db.Column(db.Integer, primary_key=True)
    member_code = db.Column(db.ForeignKey("gym_members.code"), nullable=False)
    trainer = db.Column(db.String(80), nullable=False)
    day = db.Column(db.Date, nullable=False, index=True)
    starts = db.Column(db.Time, nullable=False)
    status = db.Column(db.String(32), nullable=False)
    detail = db.relationship("WorkoutDetail", uselist=False, cascade="all, delete-orphan")
    items = db.relationship("WorkoutExercise", order_by="WorkoutExercise.id", cascade="all, delete-orphan")


# Thu ngân
class Payment(db.Model):
    __tablename__ = "gym_payments"
    id = db.Column(db.Integer, primary_key=True)
    paid_on = db.Column(db.Date, nullable=False, index=True)
    amount = db.Column(db.BigInteger, nullable=False)
    member_code = db.Column(db.String(32))


# Nhân viên
class Employee(db.Model):
    __tablename__ = "gym_employees"
    code = db.Column(db.String(32), primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    user_id = db.Column(db.ForeignKey("gym_users.id"), nullable=False, unique=True)
    user = db.relationship(User, lazy="joined")


# Gói tập
class Plan(db.Model):
    __tablename__ = "gym_plans"
    code = db.Column(db.String(10), primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    months = db.Column(db.Integer, unique=True, nullable=False)
    price = db.Column(db.BigInteger, nullable=False)


# Bài tập
class Exercise(db.Model):
    __tablename__ = "gym_exercises"
    code = db.Column(db.String(32), primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    muscle = db.Column(db.String(80), nullable=False)
    equipment = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(32), nullable=False)


# Quy định tập luyện
class TrainingRule(db.Model):
    __tablename__ = "gym_training_rules"
    id = db.Column(db.Integer, primary_key=True)
    max_days = db.Column(db.Integer, nullable=False, default=7)
    __table_args__ = (db.CheckConstraint("max_days BETWEEN 1 AND 7"),)

    @staticmethod
    def weekly_limit():
        rule = db.session.get(TrainingRule, 1)
        return rule.max_days if rule else 7


# Phiếu chờ thanh toán trở thành hóa đơn khi có payment_id
class Invoice(db.Model):
    DEMO = "DEMO"

    @property
    def is_demo(self):
        return self.confirmed_by == self.DEMO

    __tablename__ = "gym_invoices"
    id = db.Column(db.Integer, primary_key=True)
    member_code = db.Column(db.ForeignKey("gym_members.code"), nullable=False, index=True)
    member = db.relationship(Member)
    member_name = db.Column(db.String(80), nullable=False)
    plan_name = db.Column(db.String(80), nullable=False)
    months = db.Column(db.Integer, nullable=False)
    amount = db.Column(db.BigInteger, nullable=False)
    created = db.Column(db.Date, nullable=False)
    payment_id = db.Column(db.ForeignKey("gym_payments.id"), unique=True)
    confirmed_by = db.Column(db.String(128))
    valid_until = db.Column(db.Date)
    # Chỉ một phiếu chờ cho mỗi hội viên, đặt NULL khi đã thu tiền.
    pending_code = db.Column(db.String(32), unique=True)


# Lưu HLV của từng buổi để lịch cũ không đổi khi hội viên chọn HLV khác
class WorkoutDetail(db.Model):
    __tablename__ = "gym_workout_details"
    workout_id = db.Column(db.ForeignKey("gym_workouts.id"), primary_key=True)
    trainer_id = db.Column(db.ForeignKey("gym_users.id"), nullable=False, index=True)
    ends = db.Column(db.Time, nullable=False)


# Bài tập trong buổi
class WorkoutExercise(db.Model):
    __tablename__ = "gym_workout_exercises"
    id = db.Column(db.Integer, primary_key=True)
    workout_id = db.Column(db.ForeignKey("gym_workouts.id"), nullable=False, index=True)
    exercise_code = db.Column(db.ForeignKey("gym_exercises.code"), nullable=False)
    exercise = db.relationship(Exercise, lazy="joined")
    sets = db.Column(db.Integer, nullable=False)
    reps = db.Column(db.Integer, nullable=False)


# Dữ liệu ban đầu
def init_catalog():
    if db.session.get(TrainingRule, 1) is None:
        db.session.add(TrainingRule(id=1, max_days=7))
    if not Plan.query.first() and not Exercise.query.first():
        exercises = [
            ("Squat", "Chân, mông", "Thanh tạ"), ("Bench Press", "Ngực", "Ghế tập, thanh tạ"),
            ("Lunge", "Chân, mông", "Tạ đơn"), ("Lat Pulldown", "Lưng", "Máy kéo cáp"),
            ("Deadlift", "Lưng, chân", "Thanh tạ"), ("Leg Press", "Chân", "Máy đạp chân"),
            ("Dumbbell Row", "Lưng", "Tạ đơn"), ("Push-up", "Ngực, tay sau", "Không cần"),
        ]
        for i, (name, muscle, equipment) in enumerate(exercises, 1):
            db.session.add(Exercise(code=f"BT_{i:03}", name=name, muscle=muscle,
                                    equipment=equipment, status="Ngừng sử dụng" if i == 6 else "Đang sử dụng"))
    for i, (name, months, price) in enumerate([
        ("Cơ bản", 1, 500000), ("Tiêu chuẩn", 3, 1200000),
        ("Nâng cao", 6, 2000000), ("Cả năm", 12, 3500000)
    ], 1):
        if not Plan.query.filter_by(months=months).first():
            db.session.add(Plan(code=f"GT_{i:02}", name=name, months=months, price=price))
    db.session.commit()


# Tài khoản đăng nhập NPTGym
def create_users():
    accounts = json.loads((ROOT / "GymApp/data/users.json").read_text(encoding="utf-8"))
    pending = []
    for item in accounts:
        role = UserRole(item["role"])
        email = item["email"].strip().lower()
        phone = item["phone"]
        user = User.query.filter_by(email=email).first()
        if user and user.role == role:
            click.echo(f"{email} đã tồn tại, giữ nguyên mật khẩu.")
            continue
        if user or User.query.filter_by(phone=phone).first() or Member.query.filter_by(phone=phone).first():
            raise click.ClickException(f"Kiểm tra vai trò hoặc số điện thoại trùng của {email}.")
        pending.append(User(email=email, phone=phone, role=role))

    if not pending:
        return

    password = click.prompt("Mật khẩu chung cho QTV và nhân viên mới (8–128 ký tự)", type=str, hide_input=True,
                            confirmation_prompt="Nhập lại mật khẩu mẫu")
    if not password.strip() or not 8 <= len(password) <= 128:
        raise click.ClickException("Mật khẩu phải có từ 8 đến 128 ký tự.")
    for user in pending:
        user.password_hash = generate_password_hash(password)
        db.session.add(user)
    db.session.commit()
    for user in pending:
        click.echo(f"Đã tạo {user.email} ({user.role.value})")


# Khởi tạo CSDL
def init_db():
    tables = inspect(db.engine).get_table_names()
    if "gym_member_info" in tables or "gym_member_trainers" in tables:
        raise click.ClickException("Dừng Flask và chạy python -m GymApp.services.merge_members trước.")
    db.create_all()
    init_catalog()


# Chạy từ thư mục dự án: python -m GymApp.models
if __name__ == "__main__":
    init_mysql()
    app = create_app()
    with app.app_context():
        click.echo(f"CSDL: {db.engine.name} · {db.engine.url.database}")
        init_db()
        create_users()
        click.echo("Đã khởi tạo bảng và tài khoản.")
