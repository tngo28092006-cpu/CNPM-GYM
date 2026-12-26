import json
from datetime import date, timedelta

from GymApp import ROOT, dao, db
from GymApp.models import (Employee, Exercise, Member, User, UserRole,
                           Workout, WorkoutExercise)


# Tên hiển thị của HLV
TRAINER_NAMES = {
    item["email"]: item["name"]
    for item in json.loads((ROOT / "GymApp/data/users.json").read_text(encoding="utf-8"))
    if item["role"] == "trainer" and item.get("name")
}


def trainer_name(email, name=None):
    return name or TRAINER_NAMES.get(email) or email.split("@")[0]


def display_name(trainer):
    employee = Employee.query.filter_by(user_id=trainer.id).first()
    return trainer_name(trainer.email, employee.name if employee else None)


# Chọn HLV cá nhân
def trainers():
    rows = (db.session.query(User.id, User.email, Employee.name)
            .outerjoin(Employee, Employee.user_id == User.id)
            .filter(User.role == UserRole.TRAINER).order_by(User.id).all())
    return [dict(id=row.id, name=trainer_name(row.email, row.name)) for row in rows]


def select_trainer(member, trainer_id):
    if trainer_id == 0:
        member.trainer_id = None
        return
    if not trainer_id or not 1 <= trainer_id <= 2147483647:
        raise ValueError("Vui lòng chọn huấn luyện viên hợp lệ.")
    if not User.query.filter_by(id=trainer_id, role=UserRole.TRAINER).first():
        raise ValueError("Vui lòng chọn huấn luyện viên hợp lệ.")
    member.trainer_id = trainer_id


# Bài tập, số hiệp và số lần mỗi hiệp
def workout_items(form):
    codes = form.getlist("exercise_code")
    sets = form.getlist("sets")
    reps = form.getlist("reps")
    if not codes or len(codes) != len(sets) or len(codes) != len(reps):
        raise ValueError("Nhập đầy đủ bài tập, số hiệp và số lần.")
    items = []
    for code, count, repeat in zip(codes, sets, reps):
        exercise = db.session.get(Exercise, code)
        if not exercise or exercise.status != "Đang sử dụng":
            raise ValueError("Bài tập không tồn tại hoặc đã ngừng sử dụng.")
        if not all(n.isdecimal() and len(n) <= 10 and 0 < int(n) <= 2147483647
                   for n in (count, repeat)):
            raise ValueError("Số hiệp và số lần phải là số nguyên dương hợp lệ.")
        items.append((exercise.code, int(count), int(repeat)))
    return items


# Một ngày hoặc nhiều ngày trong tuần chứa ngày đã chọn
def workout_days(form):
    try:
        day = date.fromisoformat(form.get("day", ""))
        weekdays = form.getlist("weekdays")
        if not weekdays:
            return [day]
        if any(value not in ("0", "1", "2", "3", "4", "5", "6") for value in weekdays):
            raise ValueError
        monday = day - timedelta(days=day.weekday())
        return [monday + timedelta(days=value) for value in sorted({int(n) for n in weekdays})]
    except (ValueError, OverflowError):
        raise ValueError("Ngày tập không hợp lệ.") from None


def assigned_member(trainer, code):
    member = (Member.query.filter_by(code=code, trainer_id=trainer.id)
              .populate_existing().with_for_update().first())
    if not member:
        raise ValueError("Chỉ được lập hoặc sửa lịch cho hội viên đã chọn bạn.")
    return member


# Kiểm tra trước khi lưu toàn bộ các ngày
def validate_schedule(trainer, member, days, items, exclude_id=None):
    today = dao.today_vn()
    end = dao.membership_end(member)
    if any(day < today for day in days):
        raise ValueError("Không thể lập lịch cho ngày đã qua.")
    if any(not member.registered <= day < end for day in days):
        raise ValueError("Hội viên không có gói tập còn hạn vào ngày đã chọn.")

    existing = (Workout.query.filter_by(member_code=member.code, trainer_id=trainer.id)
                .filter(Workout.day.in_(days), Workout.status != "Đã hủy"))
    if exclude_id is not None:
        existing = existing.filter(Workout.id != exclude_id)
    for workout in existing.with_for_update().all():
        existing_items = [(item.exercise_code, item.sets, item.reps) for item in workout.items]
        if sorted(existing_items) == sorted(items):
            raise ValueError("Lịch tập này đã được lưu cho hội viên trong ngày đã chọn.")


def new_items(items):
    return [WorkoutExercise(exercise_code=code, sets=sets, reps=reps)
            for code, sets, reps in items]


# Lập lịch: mỗi ngày là một buổi riêng, chỉ commit một lần tại route.
def create_workout(trainer, form):
    member = assigned_member(trainer, form.get("member_code", "").strip())
    days = workout_days(form)
    items = workout_items(form)
    validate_schedule(trainer, member, days, items)
    name = display_name(trainer)[:80]
    for day in days:
        db.session.add(Workout(member_code=member.code, trainer=name, trainer_id=trainer.id,
                               day=day, status="Đã lên lịch", items=new_items(items)))
    return len(days)


# Chỉ sửa lịch còn hiệu lực, do chính HLV lập cho hội viên đang phụ trách.
def editable_workout(trainer, workout_id):
    return (Workout.query.join(Member, Member.code == Workout.member_code)
            .filter(Workout.id == workout_id, Workout.trainer_id == trainer.id,
                    Member.trainer_id == trainer.id, Workout.status == "Đã lên lịch",
                    Workout.day >= dao.today_vn()).first())


def edit_workout(trainer, workout, form):
    member = assigned_member(trainer, workout.member_code)
    workout = (Workout.query.filter_by(id=workout.id, trainer_id=trainer.id)
               .populate_existing().with_for_update().first())
    if not workout or workout.day < dao.today_vn() or workout.status != "Đã lên lịch":
        raise ValueError("Không tìm thấy lịch tập có thể sửa.")
    if form.get("member_code", member.code) != member.code:
        raise ValueError("Không được đổi hội viên của lịch đã lập.")
    if form.getlist("weekdays"):
        raise ValueError("Chỉ chọn một ngày khi sửa lịch tập.")
    days = workout_days(form)
    items = workout_items(form)
    validate_schedule(trainer, member, days, items, exclude_id=workout.id)
    workout.day = days[0]
    workout.items = new_items(items)


# Hủy lịch chưa qua do chính HLV lập
def cancel_workout(trainer, workout_id):
    workout = Workout.query.filter_by(id=workout_id, trainer_id=trainer.id).with_for_update().first()
    if not workout or workout.status != "Đã lên lịch" or workout.day < dao.today_vn():
        raise ValueError("Không tìm thấy lịch tập có thể hủy.")
    workout.status = "Đã hủy"


# Lịch của từng tài khoản
def schedule(user, member_code=None):
    rows = (db.session.query(Workout, Member.name).join(Member)
            .options(db.selectinload(Workout.items)))
    if user.role == UserRole.TRAINER:
        rows = rows.filter(Workout.trainer_id == user.id)
    else:
        rows = rows.filter(Workout.member_code == member_code)
    return rows.order_by(Workout.day < dao.today_vn(), Workout.day, Workout.id).all()
