import json
from datetime import date, time

from GymApp import ROOT, dao, db
from GymApp.models import (Employee, Exercise, Member, User, UserRole,
                           Workout, WorkoutDetail, WorkoutExercise)


# Tên hiển thị của HLV
TRAINER_NAMES = {
    item["email"]: item["name"]
    for item in json.loads((ROOT / "GymApp/data/users.json").read_text(encoding="utf-8"))
    if item["role"] == "trainer" and item.get("name")
}


def trainer_name(email, name=None):
    return name or TRAINER_NAMES.get(email) or email.split("@")[0]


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
        items.append(WorkoutExercise(exercise_code=exercise.code, sets=int(count), reps=int(repeat)))
    return items


# Lập lịch tập
def create_workout(trainer, form):
    code = form.get("member_code", "").strip()
    member = (Member.query.filter_by(code=code, trainer_id=trainer.id)
              .with_for_update().first())
    if not member:
        raise ValueError("Chỉ được lập lịch cho hội viên đã chọn bạn.")

    try:
        day = date.fromisoformat(form.get("day", ""))
    except ValueError:
        raise ValueError("Ngày tập không hợp lệ.") from None

    if day < dao.today_vn():
        raise ValueError("Không thể lập lịch cho ngày đã qua.")
    if not member.registered <= day < dao.membership_end(member):
        raise ValueError("Hội viên không có gói tập còn hạn vào ngày đã chọn.")

    items = workout_items(form)
    # Chặn lưu lặp cùng nội dung, vẫn cho phép nhiều buổi khác nhau trong ngày.
    existing = (Workout.query.join(WorkoutDetail)
                .filter(Workout.member_code == member.code, Workout.day == day,
                        Workout.status != "Đã hủy", WorkoutDetail.trainer_id == trainer.id,
                        Workout.starts == WorkoutDetail.ends)
                .with_for_update().all())

    def exercises(rows):
        return [(item.exercise_code, item.sets, item.reps) for item in rows]

    if any(exercises(w.items) == exercises(items) for w in existing):
        raise ValueError("Lịch tập này đã được lưu cho hội viên trong ngày đã chọn.")

    employee = Employee.query.filter_by(user_id=trainer.id).first()
    name = trainer_name(trainer.email, employee.name if employee else None)
    # Hai cột giờ trong CSDL cũ bắt buộc có giá trị. Hai giờ bằng nhau biểu thị lịch chỉ có ngày.
    workout = Workout(member_code=member.code, trainer=name[:80], day=day, starts=time.min,
                      status="Đã lên lịch", items=items,
                      detail=WorkoutDetail(trainer_id=trainer.id, ends=time.min))
    db.session.add(workout)


# Lịch của từng tài khoản
def schedule(user, member_code=None):
    rows = (db.session.query(Workout, Member.name).join(Member)
            .options(db.joinedload(Workout.detail), db.selectinload(Workout.items)))
    if user.role == UserRole.TRAINER:
        rows = rows.join(WorkoutDetail).filter(WorkoutDetail.trainer_id == user.id)
    else:
        rows = rows.filter(Workout.member_code == member_code)
    return rows.order_by(Workout.day < dao.today_vn(), Workout.day, Workout.id).all()
