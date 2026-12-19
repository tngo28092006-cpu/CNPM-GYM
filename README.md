# NPTGym · CNPM

Giao diện đăng nhập và quản trị theo MockFlow. Cách tách index.py, dao.py, models.py và dùng Flask-Login tham khảo [N1/SaleApp](https://github.com/haunt2204/261_CNPM/tree/573190b250322c7d60b6cc06ff9038644ed9548c/N1/SaleApp). Mật khẩu được băm bằng Werkzeug.

## Chạy bằng Terminal của PyCharm (Windows, Python 3.11+)

Trong môi trường Python của dự án, cài thư viện và tạo khóa phiên một lần cho dự án mới.

```powershell
python -m pip install -r requirements.txt
python -c "import secrets; open('.env','x',encoding='utf8').write('SECRET_KEY='+secrets.token_hex(32)+'\n')"
```

### MySQL

Trong MySQL Workbench chạy `CREATE DATABASE IF NOT EXISTS nptgym CHARACTER SET utf8mb4;`. Thêm vào .env dòng sau, thay tài khoản và mật khẩu bằng thông tin của máy bạn. Mã hóa URL các ký tự đặc biệt trong mật khẩu.

```dotenv
DATABASE_URL=mysql+pymysql://USER:PASSWORD@localhost:3306/nptgym?charset=utf8mb4
```

Nếu bỏ qua DATABASE_URL, ứng dụng dùng SQLite cục bộ trong instance/preview.db để xem thử. Khi đổi CSDL, tạo quản trị viên trong CSDL mới. Không đưa .env lên GitHub.

### Khởi tạo và chạy

```powershell
python -m flask --app index init-admin
python index.py
```

Nhập email, số điện thoại, mật khẩu từ 8 ký tự và xác nhận khi được hỏi. Chỉ chạy init-admin một lần cho mỗi tài khoản. Mở http://127.0.0.1:5000 và đăng nhập bằng email hoặc số điện thoại. Nếu không đặt SECRET_KEY, phiên ghi nhớ hết hiệu lực khi khởi động lại máy chủ.

## Phạm vi

- Xác thực, phân quyền admin và đăng xuất dùng dữ liệu thật trong bảng gym_users.
- Dashboard là ảnh chụp số liệu minh họa ngày 03/12/2026. Bảng chỉ chứa một số bản ghi mẫu. Tìm kiếm, lọc, thêm/sửa/xóa hội viên và bài tập, sửa giá chạy trong bộ nhớ trình duyệt. Tải lại trang sẽ khôi phục mẫu. Các số tổng hợp không tính lại theo bảng.
- Đăng ký, khôi phục mật khẩu và thông báo chỉ có hộp thoại. Lịch, huấn luyện viên, lễ tân và thống kê là bản xem trước.
- Chạy kiểm thử bằng `python -m unittest`.

## Giao diện

![Đăng nhập](docs/login.webp)

![Quản trị viên](docs/admin.webp)
