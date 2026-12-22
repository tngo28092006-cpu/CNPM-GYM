from datetime import date, datetime

from GymApp import dao, db
from GymApp.models import (Employee, Exercise, Member, MemberTrainer, User, UserRole,
                           Workout, WorkoutDetail, WorkoutExercise)


# Chọn HLV cá nhân
def trainers():
    return (db.session.query(User.id, db.func.coalesce(Employee.name, User.email).label("name"))
            .outerjoin(Employee, Employee.user_id == User.id)
            .filter(User.role == UserRole.TRAINER).order_by(User.id).all())


def select_trainer(code, trainer_id):
    if not trainer_id or not 1 <= trainer_id <= 2147483647:
        raise ValueError("Vui lòng chọn huấn luyện viên hợp lệ.")
    if not User.query.filter_by(id=trainer_id, role=UserRole.TRAINER).first():
        raise ValueError("Vui lòng chọn huấn luyện viên hợp lệ.")
    db.session.merge(MemberTrainer(member_code=code, trainer_id=trainer_id))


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
    # Khóa HLV và hội viên trong lúc kiểm tra để tránh hai lượt lưu cùng giờ.
    User.query.filter_by(id=trainer.id).with_for_update().one()
    member = (Member.query.join(MemberTrainer)
              .filter(Member.code == code, MemberTrainer.trainer_id == trainer.id)
              .with_for_update().first())
    if not member:
        raise ValueError("Chỉ được lập lịch cho hội viên đã chọn bạn.")

    try:
        day = date.fromisoformat(form.get("day", ""))
        starts = datetime.strptime(form.get("starts", ""), "%H:%M").time()
        ends = datetime.strptime(form.get("ends", ""), "%H:%M").time()
    except ValueError:
        raise ValueError("Kiểm tra lại ngày và giờ tập.") from None

    now = dao.now_vn()
    if day < now.date() or (day == now.date() and starts <= now.time()):
        raise ValueError("Giờ bắt đầu phải ở tương lai.")
    if ends <= starts:
        raise ValueError("Giờ kết thúc phải sau giờ bắt đầu trong cùng ngày.")
    if not member.registered <= day < dao.membership_end(member):
        raise ValueError("Hội viên không có gói tập còn hạn vào ngày đã chọn.")

    # Hai buổi liên tiếp được phép dùng chung mốc kết thúc và bắt đầu.
    busy = (Workout.query.outerjoin(WorkoutDetail)
            .filter(Workout.day == day, Workout.status != "Đã hủy",
                    db.or_(Workout.member_code == member.code, WorkoutDetail.trainer_id == trainer.id),
                    Workout.starts < ends,
                    db.or_(WorkoutDetail.ends > starts,
                           db.and_(WorkoutDetail.ends.is_(None), Workout.starts >= starts)))
            .with_for_update().first())
    if busy:
        raise ValueError("Trùng lịch của hội viên hoặc huấn luyện viên. Vui lòng chọn giờ khác.")

    employee = Employee.query.filter_by(user_id=trainer.id).first()
    name = employee.name if employee else trainer.email.split("@")[0]
    workout = Workout(member_code=member.code, trainer=name[:80], day=day, starts=starts,
                      status="Đã lên lịch", items=workout_items(form),
                      detail=WorkoutDetail(trainer_id=trainer.id, ends=ends))
    db.session.add(workout)


# Lịch của từng tài khoản
def schedule(user, member_code=None):
    rows = (db.session.query(Workout, Member.name).join(Member)
            .options(db.joinedload(Workout.detail), db.selectinload(Workout.items)))
    if user.role == UserRole.TRAINER:
        rows = rows.join(WorkoutDetail).filter(WorkoutDetail.trainer_id == user.id)
    else:
        rows = rows.filter(Workout.member_code == member_code)
    return rows.order_by(Workout.day < dao.today_vn(), Workout.day, Workout.starts).all()
