import json
from datetime import date, timedelta

from GymApp import ROOT, dao, db, utils
from GymApp.models import Member, User, UserRole, Workout, WorkoutExercise


# Tên hiển thị của HLV
TRAINER_NAMES = {
    item["email"]: item["name"]
    for item in json.loads((ROOT / "GymApp/data/users.json").read_text(encoding="utf-8"))
    if item["role"] == "trainer" and item.get("name")
}


def trainer_name(email):
    return (TRAINER_NAMES.get(email) or email.split("@")[0])[:80]


# Chọn HLV cá nhân
def trainers():
    rows = (db.session.query(User.id, User.email)
            .filter(User.role == UserRole.TRAINER).order_by(User.id).all())
    return [dict(id=row.id, name=trainer_name(row.email)) for row in rows]


def select_trainer(member, trainer_id):
    if trainer_id == 0:
        trainer_id, name = None, "Chờ phân công"
    else:
        trainer = db.session.get(User, trainer_id) if trainer_id and 1 <= trainer_id <= 2147483647 else None
        if not trainer or trainer.role != UserRole.TRAINER:
            raise ValueError("Vui lòng chọn huấn luyện viên hợp lệ.")
        name = trainer_name(trainer.email)

    # Bàn giao các buổi chưa tập cùng lúc với việc đổi HLV, giữ nguyên lịch sử.
    db.session.refresh(member, with_for_update=True)
    member.trainer_id = trainer_id
    Workout.query.filter(Workout.member_code == member.code, Workout.day >= utils.today_vn(),
                         Workout.status == "Đã lên lịch").update({"trainer_id": trainer_id, "trainer": name})


# Bài tập, số hiệp và số lần mỗi hiệp
def workout_items(form):
    codes = form.getlist("exercise_code")
    sets = form.getlist("sets")
    reps = form.getlist("reps")
    if not codes or len(codes) != len(sets) or len(codes) != len(reps):
        raise ValueError("Nhập đầy đủ bài tập, số hiệp và số lần.")
    if dao.active_exercise_codes(codes) != set(codes):
        raise ValueError("Bài tập không tồn tại hoặc đã ngừng sử dụng.")
    items = []
    for code, count, repeat in zip(codes, sets, reps):
        if not all(n.isdecimal() and len(n) <= 10 and 0 < int(n) <= 2147483647
                   for n in (count, repeat)):
            raise ValueError("Số hiệp và số lần phải là số nguyên dương hợp lệ.")
        items.append((code, int(count), int(repeat)))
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
        raise ValueError("Chỉ được quản lý lịch của hội viên đang phụ trách.")
    return member


# Kiểm tra trước khi lưu toàn bộ các ngày
def validate_schedule(trainer, member, days, items, exclude_id=None):
    today = utils.today_vn()
    end = dao.membership_end(member)
    if any(day < today for day in days):
        raise ValueError("Không thể lập lịch cho ngày đã qua.")
    if any(not member.registered <= day < end for day in days):
        raise ValueError("Hội viên không có gói tập còn hạn vào ngày đã chọn.")

    existing = (Workout.query.filter_by(member_code=member.code, trainer_id=trainer.id)
                .filter(Workout.day.in_(days), Workout.status != "Đã hủy"))
    if exclude_id is not None:
        existing = existing.filter(Workout.id != exclude_id)
    planned = sorted(items)
    for workout in existing.options(db.selectinload(Workout.items)).with_for_update().all():
        existing_items = [(item.exercise_code, item.sets, item.reps) for item in workout.items]
        if sorted(existing_items) == planned:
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
    name = trainer_name(trainer.email)
    for day in days:
        db.session.add(Workout(member_code=member.code, trainer=name, trainer_id=trainer.id,
                               day=day, status="Đã lên lịch", items=new_items(items)))
    return len(days)


# HLV hiện tại quản lý cả các buổi được bàn giao.
def editable_workout(trainer, workout_id):
    return (Workout.query.join(Member)
            .filter(Workout.id == workout_id, Workout.trainer_id == trainer.id,
                    Member.trainer_id == trainer.id, Workout.status == "Đã lên lịch",
                    Workout.day >= utils.today_vn()).first())


def lock_workout(trainer, workout):
    # Khóa hội viên trước rồi kiểm tra lại lịch, kể cả khi vừa đổi HLV.
    member = assigned_member(trainer, workout.member_code)
    workout = (Workout.query.filter_by(id=workout.id, member_code=member.code, trainer_id=trainer.id)
               .populate_existing().with_for_update().first())
    if not workout or workout.day < utils.today_vn() or workout.status != "Đã lên lịch":
        raise ValueError("Không thể thay đổi lịch tập này.")
    return member, workout


def edit_workout(trainer, workout, form):
    member, workout = lock_workout(trainer, workout)
    if form.get("member_code", member.code) != member.code:
        raise ValueError("Không được đổi hội viên của lịch đã lập.")
    if form.getlist("weekdays"):
        raise ValueError("Chỉ chọn một ngày khi sửa lịch tập.")
    days = workout_days(form)
    items = workout_items(form)
    validate_schedule(trainer, member, days, items, exclude_id=workout.id)
    workout.day = days[0]
    workout.items = new_items(items)


def cancel_workout(trainer, workout_id):
    workout = editable_workout(trainer, workout_id)
    if not workout:
        raise ValueError("Không tìm thấy lịch tập có thể hủy.")
    _, workout = lock_workout(trainer, workout)
    workout.status = "Đã hủy"


# Lịch của từng tài khoản
def schedule(user, member_code=None):
    rows = (db.session.query(Workout, Member.name).join(Member)
            .options(db.selectinload(Workout.items)))
    if user.role == UserRole.TRAINER:
        rows = rows.filter(Workout.trainer_id == user.id, Member.trainer_id == user.id)
    else:
        rows = rows.filter(Workout.member_code == member_code)
    return rows.order_by(Workout.day < utils.today_vn(), Workout.day, Workout.id).all()
