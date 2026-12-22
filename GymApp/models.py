from enum import Enum

from flask_login import UserMixin

from GymApp import db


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


# QTV

# Lễ tân

# Thu ngân

# Hội viên

# HLV


# Hội viên
class Member(db.Model):
    __tablename__ = "gym_members"
    code = db.Column(db.String(32), primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    phone = db.Column(db.String(15), unique=True, nullable=False)
    months = db.Column(db.Integer, nullable=False)
    registered = db.Column(db.Date, nullable=False)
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


# Hồ sơ hội viên
class MemberInfo(db.Model):
    __tablename__ = "gym_member_info"
    code = db.Column(db.ForeignKey("gym_members.code"), primary_key=True)
    gender = db.Column(db.String(20))
    birth_year = db.Column(db.Integer)
    user_id = db.Column(db.ForeignKey("gym_users.id"), unique=True)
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


# HLV cá nhân của hội viên
class MemberTrainer(db.Model):
    __tablename__ = "gym_member_trainers"
    member_code = db.Column(db.ForeignKey("gym_members.code"), primary_key=True)
    trainer_id = db.Column(db.ForeignKey("gym_users.id"), nullable=False, index=True)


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
