from werkzeug.security import check_password_hash
from models import User, db


# Đăng nhập
def get_user_by_id(user_id):
    return db.session.get(User, int(user_id))


def auth_user(username, password):
    key = username.strip().lower()
    user = User.query.filter((User.email == key) | (User.phone == key)).first()
    if user and check_password_hash(user.password_hash, password):
        return user

# QTV

# Lễ tân

# Thu ngân

# Hội viên

# HLV
