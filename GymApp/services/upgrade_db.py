"""Nâng cấp CSDL đã dùng trước đây. Dừng Flask trước khi chạy."""
import json
from datetime import datetime

import click
from sqlalchemy import create_engine, inspect, text

from GymApp import ROOT, create_app, db


def columns(schema, table):
    return {c["name"] for c in schema.get_columns(table)}


def needs_upgrade(engine):
    schema = inspect(engine)
    tables = set(schema.get_table_names())
    return (
        "gym_workout_details" in tables
        or ("gym_workouts" in tables and
            ("starts" in columns(schema, "gym_workouts") or
             "trainer_id" not in columns(schema, "gym_workouts")))
        or ("gym_invoices" in tables and
            "upgrade_from_id" not in columns(schema, "gym_invoices"))
    )


def add_reference(conn, table, field, target):
    if conn.dialect.name == "mysql":
        definition = f"INTEGER, ADD FOREIGN KEY ({field}) REFERENCES {target}(id)"
    else:
        definition = f"INTEGER REFERENCES {target}(id)"
    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {field} {definition}"))
    indexes = inspect(conn).get_indexes(table)
    if not any(i["column_names"] == [field] for i in indexes):
        conn.execute(text(f"CREATE INDEX ix_{table}_{field} ON {table}({field})"))


def upgrade_schema(engine):
    if not needs_upgrade(engine):
        return False

    with engine.begin() as conn:
        schema = inspect(conn)
        tables = set(schema.get_table_names())
        # Sao lưu cục bộ trước khi bỏ cột giờ và bảng chi tiết cũ.
        snapshot = {table: [dict(row) for row in conn.execute(text(f"SELECT * FROM {table}")).mappings()]
                    for table in ("gym_workouts", "gym_workout_details", "gym_workout_exercises", "gym_invoices")
                    if table in tables}
        path = ROOT / "instance" / f"upgrade-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
        path.parent.mkdir(exist_ok=True)
        with path.open("x", encoding="utf-8") as f:
            json.dump(snapshot, f, default=str, ensure_ascii=False)
        click.echo(f"Đã sao lưu tại {path}")

        if "gym_workouts" in tables:
            workouts = {row["id"]: row for row in snapshot["gym_workouts"]}
            details = {row["workout_id"]: row["trainer_id"]
                       for row in snapshot.get("gym_workout_details", [])}
            for key, trainer_id in details.items():
                if key not in workouts or workouts[key].get("trainer_id") not in (None, trainer_id):
                    raise click.ClickException(f"Dữ liệu HLV buổi tập {key} không khớp.")

            if "trainer_id" not in columns(schema, "gym_workouts"):
                add_reference(conn, "gym_workouts", "trainer_id", "gym_users")
            for key, trainer_id in details.items():
                conn.execute(text("UPDATE gym_workouts SET trainer_id=:trainer WHERE id=:id"),
                             dict(trainer=trainer_id, id=key))

            result = {row["id"]: dict(row) for row in
                      conn.execute(text("SELECT * FROM gym_workouts")).mappings()}
            expected = {key: {**dict(trainer_id=None), **row,
                              **({"trainer_id": details[key]} if key in details else {})}
                        for key, row in workouts.items()}
            if result != expected:
                raise click.ClickException("Kiểm tra lịch tập thất bại. Giữ lại cấu trúc cũ.")

            # Chỉ xóa sau khi kiểm tra đã chuyển đầy đủ HLV.
            if "gym_workout_details" in tables:
                conn.execute(text("DROP TABLE gym_workout_details"))
            if "starts" in columns(inspect(conn), "gym_workouts"):
                conn.execute(text("ALTER TABLE gym_workouts DROP COLUMN starts"))

        if "gym_invoices" in tables and "upgrade_from_id" not in columns(inspect(conn), "gym_invoices"):
            add_reference(conn, "gym_invoices", "upgrade_from_id", "gym_invoices")
    return True


@click.command()
def upgrade():
    with create_app().app_context():
        url = db.engine.url
        click.echo(f"CSDL: {url.get_backend_name()} · {url.database}")
        if not needs_upgrade(db.engine):
            click.echo("CSDL đã dùng cấu trúc mới.")
            return
        if db.engine.name == "sqlite":
            upgrade_schema(db.engine)
        else:
            if url.drivername != "mysql+pymysql" or url.host not in ("localhost", "127.0.0.1"):
                raise click.ClickException("Chỉ hỗ trợ nâng cấp MySQL cục bộ.")
            password = click.prompt("Mật khẩu root MySQL", hide_input=True, show_default=False, default="")
            engine = create_engine(url.set(username="root", password=password))
            try:
                upgrade_schema(engine)
            finally:
                engine.dispose()
        click.echo("Đã nâng cấp CSDL, giữ nguyên hội viên, hóa đơn và bài tập.")


if __name__ == "__main__":
    upgrade()
