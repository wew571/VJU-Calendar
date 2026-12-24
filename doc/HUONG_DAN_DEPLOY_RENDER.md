# 🚀 Hướng Dẫn Deploy VJU-Calendar Lên Render.com & Docker (Bản Tích Hợp Sprint 4)

Tài liệu này hướng dẫn chi tiết cách đóng gói **VJU-Calendar** bằng Docker multi-stage và triển khai lên **Render.com** qua HTTPS trên nhánh tích hợp của kho mã nguồn **`wew571/VJU-Calendar`**, đồng thời cấu hình cơ sở dữ liệu bền vững (`DATABASE_URL`) để khắc phục triệt để hạn chế mất dữ liệu khi container Render Free khởi động lại (`QA-S3-02`).

---

## 🏗️ 1. Kiến Trúc Triển Khai

1. **Multi-stage Docker (`Dockerfile`):**
   - **Giai đoạn 1 (Node 20):** Tự động cài thư viện và đóng gói bản production React (`npm run build` → `frontend/dist`).
   - **Giai đoạn 2 (Python 3.11-slim + Gunicorn):** Cài thư viện backend (`Flask`, `OR-Tools`, `SQLAlchemy`, `PyMySQL`, `gunicorn`) và phục vụ đồng thời API `/api/*` lẫn giao diện tĩnh `frontend/dist` trên một cổng duy nhất qua lệnh:
     `gunicorn --bind 0.0.0.0:${PORT:-5055} --workers 1 --threads 4 --timeout 180 app:app`
   - Chạy `--workers 1 --threads 4` để giữ đồng bộ `STATE` đang giải trong bộ nhớ, trong khi toàn bộ dữ liệu bền vững (7 bảng TKB + `users` + `system_metadata`) được ghi vào CSDL qua SQLAlchemy.
2. **Database-first bền vững (`DATABASE_URL`):**
   - Khi chạy cục bộ không đặt `DATABASE_URL`: hệ thống tự dùng SQLite tại `webapp/vju_calendar.sqlite3` (hoặc theo `VJU_DATABASE_PATH`).
   - Khi triển khai trên **Render.com**: kết nối trực tiếp tới CSDL quản lý (MySQL 8.0 / TiDB / Aiven / Cloud SQL) qua biến môi trường `DATABASE_URL` (`mysql+pymysql://...`) hoặc Render Persistent Disk. Nhờ đó tài khoản người dùng (`users`), dữ liệu học phần/lịch học (7 bảng ERD), mốc hoàn tác và cấu hình tham số động (`system_metadata`) **không bị mất khi container sleep hoặc redeploy**.

---

## 🔐 2. Biến Môi Trường Bắt Buộc Khi Triển Khai HTTPS

Không bao giờ hardcode mật khẩu hoặc secret key trong mã nguồn hay `docker-compose.yml` (`QA-GIT-01`). Cấu hình toàn bộ qua Environment Variables trên Render Dashboard (hoặc tệp `.env` cục bộ bị Git bỏ qua):

| Biến môi trường | Bắt buộc | Ví dụ / Quy tắc | Ý nghĩa |
|---|---|---|---|
| `VJU_SECRET_KEY` | **Có** | Chuỗi ngẫu nhiên ≥ 32 ký tự | Khóa ký cookie phiên Flask (`HttpOnly`, `SameSite=Lax`). |
| `VJU_COOKIE_SECURE` | **Có (HTTPS)** | `true` | Chỉ gửi cookie phiên qua kết nối HTTPS. |
| `DATABASE_URL` | **Khuyến nghị** | `mysql+pymysql://user:pass@host:3306/vju_calendar?charset=utf8mb4` | Kết nối CSDL bền vững dùng chung 9 bảng (7 bảng TKB + `users` + `system_metadata`). |
| `VJU_BOOTSTRAP_ADMIN_USER` | Tùy chọn | `admin` | Tự tạo tài khoản `assistant` đầu tiên khi CSDL trống. |
| `VJU_BOOTSTRAP_ADMIN_PASSWORD` | Tùy chọn | Mật khẩu ≥ 12 ký tự | Mật khẩu cho tài khoản bootstrap đầu tiên (lưu dạng băm). |
| `VJU_JSON_BACKUP` | Tùy chọn | `false` (mặc định) | Chỉ đặt `true` nếu cần xuất thêm file JSON dự phòng cạnh CSDL. |

---

## 🌐 3. Thiết Lập Triển Khai Trên Render.com

### Cách 1: Sử dụng Render Blueprint (`render.yaml`)
1. Đăng nhập [Render.com](https://render.com) bằng tài khoản GitHub.
2. Tại Dashboard, chọn **New + → Blueprint**, trỏ tới repository **`wew571/VJU-Calendar`**.
3. Render tự nhận diện 2 dịch vụ từ `render.yaml` (`runtime: docker`, vùng `Singapore`): `vju-calendar-sandbox` chạy nhánh tích hợp `sprint4-release`, `vju-calendar-production` chạy nhánh `main` (sau khi merge Pull Request).
4. `VJU_COOKIE_SECURE=true` và `VJU_SECRET_KEY` (Render tự sinh) đã khai báo sẵn trong `render.yaml`. Render sẽ yêu cầu nhập tay các biến `sync: false`: `DATABASE_URL`, `VJU_BOOTSTRAP_ADMIN_USER`, `VJU_BOOTSTRAP_ADMIN_PASSWORD`.
5. Nhấn **Apply** để Render build Docker image và phát hành URL HTTPS (mặc định: `https://vju-calendar-production.onrender.com`, hoặc thay bằng tên service bạn đặt).

### Cách 2: Kiểm thử nội bộ bằng Docker Compose + MySQL 8.0 (`3307:3306`)
File `docker-compose.yml` đã loại bỏ hoàn toàn mật khẩu cứng và dùng cổng host `3307:3306` để tránh xung đột với MySQL cục bộ trên Windows:

```powershell
$env:MYSQL_ROOT_PASSWORD="mat-khau-root-an-toan"
$env:DB_PASSWORD="mat-khau-db-an-toan"
$env:VJU_SECRET_KEY="chuoi-bi-mat-dai-toi-thieu-32-ky-tu-tro-len"
docker compose up --build
```

Sau khi container khởi chạy, mở `http://localhost:5055` để kiểm thử toàn bộ luồng đăng nhập, phân quyền, cấu hình động và lưu trữ MySQL 8.0.

---

## ✅ 4. Checklist Nghiệm Thu Sau Khi Deploy (TC-S4-11 → TC-S4-14)

1. **Chưa đăng nhập:** Mở URL HTTPS → hiển thị màn hình đăng nhập VJU (`LoginScreen`), gọi trực tiếp `GET /api/state` trả `401 Unauthorized`.
2. **Bảo mật cookie & CSRF:** Kiểm tra DevTools → cookie phiên có cờ `HttpOnly` và `Secure`; mọi yêu cầu ghi thiếu `X-CSRF-Token` trả `403 Forbidden`.
3. **Bền vững CSDL:** Đăng nhập bằng `assistant`, cập nhật cấu hình tham số hoặc dữ liệu, khởi động lại dịch vụ trên Render → tải lại trang (F5) vẫn giữ nguyên tài khoản, dữ liệu học phần và cấu hình động.
4. **Kiểm tra đủ 5 vai trò:** `assistant`, `gdct`, `dpct`, `resident`, `viewer` đều vào đúng menu và phạm vi được phân công.

### Phương án xếp lịch từ M3

Giữ **một instance, một worker**. Solver chạy trên bản sao và nhả khóa khi tính. Ghi cạnh tranh bị DB từ chối bằng STALE_REVISION nhưng bộ nhớ tiến trình thứ hai vẫn đọc bản cũ. Nếu có tác nhân khác ghi DB, dừng ghi và khởi động lại backend trước khi tiếp tục. Sao lưu đồng thời DB lịch (gồm schedule_head và schedule_plans) và DB tài khoản SQLite, giữ nguyên ID tài khoản. Triển khai frontend và backend cùng đợt. Không tự xoá lịch sử.

### Thí điểm duyệt và công bố từ M5

- Duy trì một worker. Sao lưu đồng bộ hai DB trước khi nâng cấp. Backend tự tạo bảng `schedule_plan_events` cho nhật ký và lưu bản công bố gần nhất ở khóa `published_schedule` của `system_metadata`. Giữ cả hai khi sao lưu và khôi phục.
- GĐCT mở phương án đã lưu, chọn trợ lý khoa và bấm **Gửi duyệt**. Chỉ trợ lý đó có thể trả lại kèm lý do hoặc duyệt rồi công bố. Khi trả lại, GĐCT sửa và gửi lại. Nếu dữ liệu gốc đã đổi, tạo phương án mới từ dữ liệu hiện hành.
- Trước lần công bố đầu tiên, người xem chưa có lịch. Kiểm tra các lớp liên CTĐT riêng trước khi công bố vì thao tác này đưa toàn bộ lịch chính thức sau khi áp dụng phương án lên màn hình người xem. Thay dữ liệu làm việc vẫn giữ bản công bố cũ cho đến lần công bố tiếp theo.
- Nếu quay về M4, tạm khóa truy cập của người xem trước khi chuyển phiên bản vì M4 đọc lịch làm việc trực tiếp. Khôi phục đồng bộ DB và mã nguồn đã sao lưu, kiểm tra quyền và nội dung lịch trước khi mở lại.

### Nâng cấp M6

1. Dừng ghi và sao lưu DB lịch cùng SQLite tài khoản. Khởi động một worker với cặp mã frontend và backend M6. Backend tự nâng bảng users trong giao dịch, thêm teacher_dataset và cho phép mã GV bằng 0. Kiểm tra quyền ghi của thư mục SQLite trước khi khởi động.
2. Vào **Quản lý tài khoản** bằng tài khoản trợ lý. Với từng dòng **Cần liên kết lại**, đối chiếu hồ sơ rồi chọn đúng giảng viên cơ hữu và lưu. Tài khoản cũ vẫn đăng nhập được nhưng chưa thể khai hoặc sinh giờ khi chưa xác nhận. Lặp lại bước này sau khi khởi tạo hoặc thay bộ dữ liệu, kể cả khi mã GV trùng với học kỳ trước. Không tự gán theo thứ tự hoặc tên.
3. Thử tài khoản GV đã liên kết, kiểm tra giờ vừa khai, tải lại và đối chiếu. Người dùng đang mở tab cũ cần tải lại trang sau nâng cấp hoặc đổi liên kết. Nếu tải file nhận 409, tải lại lịch, kiểm tra bộ lọc rồi xuất lại.
4. Sao lưu cả bảng schedule_publications mới. Mỗi lần công bố ghi một dòng cùng giao dịch với lịch và sự kiện. Chỉ phương án đã gửi hoặc duyệt của CTĐT khác có đủ lịch sử mới được kiểm tra ghép tiếp. Kiểm tra ghép có thể từ chối nếu phát sinh xung đột. Nếu có khoảng trống hoặc chỉnh sửa khác, cần lấy nền mới và duyệt lại.
5. Khi quay lui, dừng ghi, khóa truy cập của GV và người xem, khôi phục đồng thời hai DB trước nâng cấp và phiên bản ứng dụng tương ứng. Tránh chạy M5 trên DB tài khoản M6 vì M5 không kiểm tra liên kết học kỳ. Xác minh quyền từng tài khoản trước khi mở lại.
