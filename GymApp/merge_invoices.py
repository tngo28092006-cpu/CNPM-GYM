"""Chuyển đổi MySQL từ bảng phiếu + thanh toán sang một bảng hóa đơn."""
import os
import re

import click
import pymysql
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

from GymApp import ROOT

COLUMNS = ("id", "member_code", "member_name", "plan_name", "months", "amount",
           "created", "paid_on", "confirmed_by", "valid_until", "pending_code")
OLD_INVOICES = set(COLUMNS) - {"paid_on"} | {"payment_id", "upgrade_from_id"}
OLD_PAYMENTS = {"id", "member_code", "amount", "paid_on"}
STAGE = "gym_invoices_new"
OLD_TABLES = ("gym_invoices_old", "gym_payments_old")


def require(condition, message):
    if not condition:
        raise click.ClickException(message)


# Giữ mã HD cũ (payment_id), cấp lại mã nội bộ cho phiếu chưa thu.
def invoice_rows(invoices, payments, floor=0):
    require(not any(i["upgrade_from_id"] is not None for i in invoices),
            "Vẫn có hóa đơn nâng cấp cũ. Không thể gộp tự động.")
    by_id = {p["id"]: p for p in payments}
    linked = [i["payment_id"] for i in invoices if i["payment_id"] is not None]
    require(len(linked) == len(by_id) and set(linked) == set(by_id),
            "Có giao dịch thiếu hóa đơn hoặc hóa đơn thiếu giao dịch.")
    require(all(i["id"] > 0 for i in invoices) and all(p["id"] > 0 for p in payments),
            "Mã hóa đơn hoặc giao dịch không hợp lệ.")
    next_id = max([floor, *by_id, *(i["id"] for i in invoices)], default=0)
    rows = []
    pending = set()
    for invoice in sorted(invoices, key=lambda i: i["id"]):
        row = dict(invoice)
        payment = by_id.get(invoice["payment_id"])
        if payment is not None:
            require(payment["member_code"] == invoice["member_code"] and
                    payment["amount"] == invoice["amount"] and payment["paid_on"] is not None and
                    invoice["pending_code"] is None,
                    "Thông tin thanh toán không khớp hóa đơn. Không ghi đè dữ liệu.")
            row.update(id=payment["id"], paid_on=payment["paid_on"])
        else:
            code = invoice["member_code"]
            require(code and invoice["pending_code"] == code and code not in pending
                    and invoice["valid_until"] is None,
                    "Phiếu chờ thanh toán không hợp lệ hoặc bị trùng.")
            pending.add(code)
            next_id += 1
            row.update(id=next_id, paid_on=None)
        require(row["amount"] >= 0 and row["months"] > 0, "Số tiền hoặc thời hạn không hợp lệ.")
        rows.append(tuple(row[c] for c in COLUMNS))
    require(next_id < 2147483647, "Không đủ mã hóa đơn tự tăng.")
    return sorted(rows), next_id


def source_rows(cursor):
    cursor.execute("SELECT * FROM gym_invoices ORDER BY id")
    invoices = cursor.fetchall()
    cursor.execute("SELECT * FROM gym_payments ORDER BY id")
    return invoices, cursor.fetchall()


def verify_rows(cursor, table, expected):
    # Tên bảng chỉ được truyền từ các hằng nội bộ bên dưới.
    cursor.execute(f"SELECT {', '.join(COLUMNS)} FROM {table} ORDER BY id")
    actual = [tuple(row[c] for c in COLUMNS) for row in cursor.fetchall()]
    require(actual == expected, "Dữ liệu sau chuyển đổi không khớp từng hóa đơn. Không xóa bảng cũ.")


def migrate(connection, check_only=False):
    with connection.cursor() as cur:
        cur.execute("SHOW TABLES")
        tables = {next(iter(row.values())) for row in cur.fetchall()}
        if "gym_invoices" in tables and "gym_payments" not in tables:
            cur.execute("SHOW COLUMNS FROM gym_invoices")
            require("paid_on" in {row["Field"] for row in cur.fetchall()}, "CSDL không đúng phiên bản.")
            click.echo("CSDL đã gộp hóa đơn; không thực hiện lại.")
            if set(OLD_TABLES) & tables:
                click.echo("Còn bảng cũ từ lần chuyển đổi trước. Kiểm tra dữ liệu trước khi xóa.")
            return
        require({"gym_invoices", "gym_payments", "gym_members"} <= tables,
                "Không tìm thấy đủ bảng cũ trong CSDL.")
        require(not ({STAGE, *OLD_TABLES} & tables),
                "Có bảng chuyển đổi từ lần trước. Kiểm tra các bảng này trước khi chạy lại.")
        for table, fields in (("gym_invoices", OLD_INVOICES), ("gym_payments", OLD_PAYMENTS)):
            cur.execute(f"SHOW COLUMNS FROM {table}")
            require({row["Field"] for row in cur.fetchall()} == fields,
                    f"Cấu trúc {table} khác phiên bản dự kiến.")
        cur.execute("""SELECT TABLE_NAME, AUTO_INCREMENT, ENGINE FROM information_schema.TABLES
                       WHERE TABLE_SCHEMA = DATABASE()
                         AND TABLE_NAME IN ('gym_invoices','gym_payments','gym_members')""")
        table_info = cur.fetchall()
        require(len(table_info) == 3 and all(row["ENGINE"] == "InnoDB" for row in table_info),
                "Các bảng liên quan phải sử dụng InnoDB.")
        floor = max((int(row["AUTO_INCREMENT"] or 1) - 1 for row in table_info
                     if row["TABLE_NAME"] != "gym_members"), default=0)
        cur.execute("""SELECT COUNT(*) AS n FROM information_schema.KEY_COLUMN_USAGE
                       WHERE REFERENCED_TABLE_SCHEMA = DATABASE()
                         AND REFERENCED_TABLE_NAME IN ('gym_invoices','gym_payments')
                         AND NOT (TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'gym_invoices')""")
        require(cur.fetchone()["n"] == 0, "Có bảng khác tham chiếu hóa đơn/thanh toán; cần kiểm tra thủ công.")
        cur.execute("""SELECT COUNT(*) AS n FROM information_schema.TRIGGERS
                       WHERE TRIGGER_SCHEMA = DATABASE()
                         AND EVENT_OBJECT_TABLE IN ('gym_invoices','gym_payments')""")
        require(cur.fetchone()["n"] == 0, "Có trigger trên bảng cũ; cần kiểm tra thủ công.")
        invoices, payments = source_rows(cur)
        expected, highest = invoice_rows(invoices, payments, floor)
        total = sum(p["amount"] for p in payments)
        click.echo(f"Đạt kiểm tra: {len(invoices)} phiếu/hóa đơn, {len(payments)} đã thu, tổng {total:,} đ.")
        if check_only:
            return
        version = connection.get_server_info()
        found = re.match(r"(\d+)\.(\d+)\.(\d+)", version)
        require(found and "MariaDB" not in version and tuple(map(int, found.groups())) >= (8, 0, 13),
                "Cần MySQL 8.0.13 trở lên để chuyển tên bảng khi đang khóa.")
        click.confirm("Đã tắt tất cả phiên ứng dụng và sẽ không ghi dữ liệu trong lúc chuyển đổi?", abort=True)

        # Chỉ tạo/sửa bảng trung gian, chưa đụng dữ liệu của hai bảng nguồn.
        cur.execute(f"CREATE TABLE {STAGE} LIKE gym_invoices")
        cur.execute(f"""ALTER TABLE {STAGE}
                        DROP COLUMN payment_id, DROP COLUMN upgrade_from_id,
                        ADD COLUMN paid_on DATE NULL,
                        ADD INDEX ix_gym_invoices_paid_on (paid_on),
                        ADD CONSTRAINT fk_gym_invoice_member_v2
                            FOREIGN KEY (member_code) REFERENCES gym_members(code),
                        AUTO_INCREMENT = {highest + 1}""")
        # Khóa để không có giao dịch xen vào giữa sao chép, kiểm tra và đổi tên.
        cur.execute(f"LOCK TABLES gym_invoices WRITE, gym_payments WRITE, {STAGE} WRITE, gym_members READ")
        try:
            current_invoices, current_payments = source_rows(cur)
            require(current_invoices == invoices and current_payments == payments,
                    "Dữ liệu nguồn đã thay đổi. Dừng chuyển đổi; không xóa bảng cũ.")
            if expected:
                placeholders = ", ".join(["%s"] * len(COLUMNS))
                cur.executemany(f"INSERT INTO {STAGE} ({', '.join(COLUMNS)}) VALUES ({placeholders})", expected)
            verify_rows(cur, STAGE, expected)
            # MySQL đổi cả ba tên trong một lệnh, nếu thất bại không đổi tên bảng nào.
            cur.execute(f"""RENAME TABLE gym_invoices TO {OLD_TABLES[0]},
                           gym_payments TO {OLD_TABLES[1]}, {STAGE} TO gym_invoices""")
            verify_rows(cur, "gym_invoices", expected)
        finally:
            cur.execute("UNLOCK TABLES")

        click.echo(f"Đã gộp và đối chiếu từng dòng; giữ {len(payments)} mã HD và tổng tiền {total:,} đ.")
        # Không giữ bảng backup nếu người dùng xác nhận xóa sau khi kiểm tra.
        if click.confirm("Xóa vĩnh viễn hai bảng nguồn cũ (đã sao chép và đối chiếu) để còn 8 bảng?", default=False):
            cur.execute(f"DROP TABLE {OLD_TABLES[0]}")
            cur.execute(f"DROP TABLE {OLD_TABLES[1]}")
            click.echo("Đã xóa hai bảng cũ; không giữ thêm bảng dự phòng.")
        else:
            click.echo("Chưa xóa bảng cũ. Có thể kiểm tra app trước khi dọn chúng.")


@click.command()
@click.option("--check", is_flag=True, help="Chỉ đối chiếu dữ liệu, không sửa CSDL.")
def main(check):
    load_dotenv(ROOT / ".env")
    value = os.getenv("DATABASE_URL")
    require(value, "Thiếu DATABASE_URL trong .env.")
    url = make_url(value)
    require(url.get_backend_name() == "mysql" and url.database, "Cần DATABASE_URL trỏ tới MySQL.")
    click.echo(f"CSDL: {url.database} trên {url.host or '127.0.0.1'}.")
    user = click.prompt("Tài khoản quản trị MySQL", default="root")
    password = click.prompt("Mật khẩu MySQL", hide_input=True, show_default=False, default="")
    try:
        with pymysql.connect(host=url.host or "127.0.0.1", port=url.port or 3306,
                             user=user, password=password, database=url.database,
                             charset="utf8mb4", autocommit=True, connect_timeout=5,
                             cursorclass=pymysql.cursors.DictCursor) as connection:
            migrate(connection, check)
    except pymysql.MySQLError as exc:
        raise click.ClickException(f"MySQL báo lỗi ({exc.args[0]}). Dừng; kiểm tra bảng trong Workbench.") from None


if __name__ == "__main__":
    main()
