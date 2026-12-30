from datetime import datetime, timedelta, timezone


def today_vn():
    return datetime.now(timezone(timedelta(hours=7))).date()


# Mỗi tháng tập có 30 ngày. Ngày hết hạn là ngày đầu tiên không còn được tập.
def expiry(start, months, previous_end=None):
    if previous_end and previous_end > start:
        start = previous_end
    return start + timedelta(days=30 * months)


def money(amount):
    return f"{amount:,} ₫".replace(",", ".")
