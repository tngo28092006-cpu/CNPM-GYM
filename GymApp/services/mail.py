import os
import smtplib
import ssl
from email.message import EmailMessage

from flask import current_app


# Xác nhận đăng ký hội viên
def send_registration(address, message):
    host = os.getenv("SMTP_HOST")
    user = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD")
    if not (host and user and password):
        current_app.logger.warning("Chưa cấu hình SMTP để gửi email đăng ký.")
        return False

    try:
        mail = EmailMessage()
        mail["Subject"] = "NPTGym – Xác nhận đăng ký hội viên"
        mail["From"] = user
        mail["To"] = address
        mail.set_content(message)
        port = int(os.getenv("SMTP_PORT", "587"))
        context = ssl.create_default_context()
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, timeout=5, context=context)
        else:
            server = smtplib.SMTP(host, port, timeout=5)
        with server:
            if port != 465:
                server.starttls(context=context)
            server.login(user, password)
            server.send_message(mail, from_addr=user, to_addrs=[address])
        return True
    except (OSError, ValueError, OverflowError):
        # Đã lưu tài khoản, lỗi gửi thư không được làm hội viên đăng ký lại.
        current_app.logger.warning("Không gửi được email xác nhận đăng ký hội viên.")
        return False
