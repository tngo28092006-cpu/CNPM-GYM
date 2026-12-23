"""Chạy một lần khi nâng cấp CSDL cũ. Dừng ứng dụng trước khi chuyển."""
import json
from datetime import datetime

import click
from sqlalchemy import create_engine, inspect, text

from GymApp import ROOT, create_app, db


def merge_members(engine):
    tables = set(inspect(engine).get_table_names())
    sources = {
        "gym_member_info": ("code", "gender", "birth_year", "user_id"),
        "gym_member_trainers": ("member_code", "trainer_id"),
    }
    old = tables.intersection(sources)
    if not old:
        return

    with engine.begin() as conn:
        # Sao lưu trước khi thay đổi cấu trúc. instance/ không đưa lên Git.
        snapshot = {}
        for table in ["gym_members", *sorted(old)]:
            if table in old and {c["name"] for c in inspect(conn).get_columns(table)} != set(sources[table]):
                raise click.ClickException(f"Cấu trúc {table} khác dự kiến, dừng gộp.")
            snapshot[table] = [dict(row) for row in conn.execute(text(f"SELECT * FROM {table}")).mappings()]
        path = ROOT / "instance" / f"members-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
        path.parent.mkdir(exist_ok=True)
        with path.open("x", encoding="utf-8") as f:
            json.dump(snapshot, f, default=str, ensure_ascii=False)
        click.echo(f"Đã sao lưu tại {path}")

        members = {row["code"]: row for row in snapshot["gym_members"]}
        updates = {}
        for table in old:
            key, *fields = sources[table]
            for row in snapshot[table]:
                code = row[key]
                if code not in members:
                    raise click.ClickException(f"Không tìm thấy hội viên {code}.")
                for field in fields:
                    if members[code].get(field) not in (None, row[field]):
                        raise click.ClickException(f"Dữ liệu {field} không khớp ở {code}.")
                    updates.setdefault(code, {})[field] = row[field]

        # MySQL tự commit ALTER TABLE. Có thể chạy lại nếu bị gián đoạn.
        cols = {c["name"] for c in inspect(conn).get_columns("gym_members")}
        definitions = {"gender": "VARCHAR(20)", "birth_year": "INTEGER",
                       "user_id": "INTEGER", "trainer_id": "INTEGER"}
        for field, kind in definitions.items():
            if field in cols:
                continue
            if field.endswith("_id"):
                if engine.dialect.name == "mysql":
                    kind += f", ADD FOREIGN KEY ({field}) REFERENCES gym_users(id)"
                else:
                    kind += " REFERENCES gym_users(id)"
            conn.execute(text(f"ALTER TABLE gym_members ADD COLUMN {field} {kind}"))

        indexes = inspect(conn).get_indexes("gym_members") + inspect(conn).get_unique_constraints("gym_members")
        if not any(i["column_names"] == ["user_id"] and i.get("unique", True) for i in indexes):
            conn.execute(text("CREATE UNIQUE INDEX uq_member_user ON gym_members(user_id)"))
        if not any(i["column_names"] == ["trainer_id"] for i in indexes):
            conn.execute(text("CREATE INDEX ix_gym_members_trainer_id ON gym_members(trainer_id)"))

        for code, values in updates.items():
            fields = ", ".join(f"{key} = :{key}" for key in values)
            conn.execute(text(f"UPDATE gym_members SET {fields} WHERE code = :code"), dict(values, code=code))

        result = {row["code"]: dict(row) for row in conn.execute(text("SELECT * FROM gym_members")).mappings()}
        if result != {code: {**dict.fromkeys(definitions), **row, **updates.get(code, {})}
                      for code, row in members.items()}:
            raise click.ClickException("Kiểm tra dữ liệu thất bại. Giữ lại hai bảng cũ.")

    with engine.begin() as conn:
        for table in old:
            conn.execute(text(f"DROP TABLE {table}"))
    click.echo(f"Đã gộp và kiểm tra {len(members)} hội viên.")


# Chỉ nâng cấp CSDL cũ trên máy cá nhân
@click.command()
def upgrade():
    with create_app().app_context():
        click.echo(f"CSDL: {db.engine.name} · {db.engine.url.database}")
        url = db.engine.url
        if not {"gym_member_info", "gym_member_trainers"}.intersection(inspect(db.engine).get_table_names()):
            click.echo("Không cần gộp bảng.")
            return
        if db.engine.name == "sqlite":
            merge_members(db.engine)
            return
        if url.drivername != "mysql+pymysql" or url.host not in ("localhost", "127.0.0.1"):
            raise click.ClickException("Chỉ hỗ trợ MySQL cục bộ.")
        click.echo(f"Gộp hồ sơ hội viên trong {url.database} tại {url.host}.")
        password = click.prompt("Mật khẩu root MySQL", hide_input=True, show_default=False, default="")
        engine = create_engine(url.set(username="root", password=password))
        try:
            merge_members(engine)
        finally:
            engine.dispose()


if __name__ == "__main__":
    upgrade()
