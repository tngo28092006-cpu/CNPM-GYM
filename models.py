from enum import Enum

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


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
