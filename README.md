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
- Hội viên và Tổng quan dùng chung gym_members. Hồ sơ có thể liên kết với tài khoản gym_users qua gym_member_info. Nhập email và mật khẩu khi cần tạo tài khoản. Khi xóa hội viên, tài khoản liên kết cũng bị xóa. Trạng thái hoạt động tính từ ngày đăng ký đến trước ngày hết hạn theo tháng lịch, theo giờ Việt Nam.
- Lịch hôm nay lấy từ gym_workouts, bỏ qua lịch đã hủy. Xóa hội viên xóa các lịch liên quan và giữ lại khoản thu. Doanh thu tháng và biểu đồ 7 ngày cộng gym_payments theo ngày đã thu. Thêm hội viên chưa phát sinh thanh toán.
- Quản trị viên thêm, sửa và xóa hồ sơ HLV, lễ tân, thu ngân. Vai trò tài khoản do máy chủ xác định theo từng mục. Để trống mật khẩu khi sửa nếu muốn giữ nguyên. Mã nhân viên là duy nhất cho cả ba nhóm.
- Lịch cũ lưu tên HLV, nên tên HLV cần phân biệt. Đổi tên sẽ cập nhật lịch cùng tên. Không xóa được HLV còn lịch liên kết.
- Chỉnh giá 4 gói và quản lý danh mục bài tập trong CSDL. Lần khởi tạo mới có 8 bài tập. Dữ liệu từng chỉnh trong phiên mẫu cũ không được nhập tự động.
- Bấm chuông để xem 50 thông báo gần nhất, bấm Admin để sửa thông tin cá nhân và mật khẩu. Cần mật khẩu hiện tại khi thay đổi thông tin của chính mình.
- Xem lịch theo ngày, xem khoản thu và tổng doanh thu theo tháng. Việc nhập khoản thu, xếp lịch và giao diện riêng của các vai trò khác nằm ngoài trang quản trị. Hiện đăng nhập web chỉ mở cho admin. Đăng ký và khôi phục mật khẩu mới có hộp thoại.
- Chạy kiểm thử bằng `python -m unittest`.

### Cập nhật dự án cũ

Chạy `python -m flask --app index init-db` để tạo bảng còn thiếu. Chạy `python index.py` cũng tự tạo bảng. Các bảng cũ được giữ lại. Không chạy seed-demo trên dữ liệu thật.

Để thử trên CSDL thử nghiệm, chạy `python -m flask --app index seed-demo` một lần. Lệnh ghi 248 hồ sơ mẫu, 12 lịch tập và 7 khoản thu vào CSDL đang cấu hình, từ chối nếu một trong ba bảng đã có dữ liệu. Không dùng trên CSDL thật. Dữ liệu thay đổi theo ngày. Ngay sau khi tạo mẫu, xóa HV_248 rồi mở Tổng quan để kiểm tra tổng giảm còn 247.

## Giao diện NPTGym

![Đăng nhập](docs/login.webp)

![Quản trị viên](docs/admin.webp)

![Chế độ tối](docs/dark.webp)

## Giao diện quản trị với Jinja2

- index.py kiểm tra quyền trước khi gọi admin_views.admin_page(). Hàm này lấy dữ liệu từ dao.py, lọc, chia trang rồi truyền sang templates/admin.html.
- templates/admin/home.html hiển thị thẻ tổng quan và bảng mới nhất. chart.html hiển thị doanh thu. list.html và editor.html hiển thị danh sách và biểu mẫu.
- Ví dụ mở /admin?section=members, nhập mã hoặc tên rồi nhấn Enter để tìm. Các đường dẫn cũ như /admin#members vẫn được chuyển tiếp khi bật JavaScript.
- static/js/admin.js xử lý menu, giao diện sáng tối, bộ lọc và hộp thoại gửi biểu mẫu. static/js/ui.js dùng chung cho các trang.
