# Báo cáo thay đổi VJU-Calendar (Bản tích hợp hoàn chỉnh Sprint 4)

## Mục tiêu

Hợp nhất đầy đủ các tính năng từ các nhánh `main`, `deploy-database`, `test2.0`, `test3.0` và hoàn thiện trọn vẹn 4 yêu cầu cốt lõi theo đặc tả nhóm 2: (1) Đăng nhập tài khoản VJU & quản lý phân quyền 5 vai trò trên cả Backend và Web UI; (2) Tự sinh đề xuất giờ rảnh đơn lẻ & hàng loạt; (3) Bảng cấu hình tham số động 6 nhóm; (4) Lưu trữ Database-first thay thế lưu JSON đơn lẻ, sẵn sàng đóng gói Docker/Render HTTPS.

## Thay đổi chính

### 1. Đăng nhập tài khoản VJU & Quản lý phân quyền (GĐCT, ĐPCT, Trợ lý khoa, Giảng viên cơ hữu, Xem thôi)
- Thay thế hoàn toàn màn chọn vai trò mô phỏng bằng màn hình đăng nhập thực tế (`frontend/src/presentation/LoginScreen.jsx`), hỗ trợ đăng nhập bằng `username` hoặc email VJU (`@vju.ac.vn` / `@st.vju.ac.vn`).
- Hợp nhất ma trận quyền 5 vai trò tại backend (`webapp/domain/roles.py`, `webapp/api/auth.py`, `webapp/api/authz.py`) với xác thực phiên cookie `HttpOnly`, kiểm tra `X-CSRF-Token` theo thời gian hằng, kiểm soát phạm vi `program` của GĐCT và `teacherId` của Giảng viên cơ hữu; bổ sung quyền `manage_users` và `manage_config` cho `assistant`.
- Xây dựng API quản trị tài khoản (`webapp/api/users.py`: `GET /api/users`, `POST /api/users`, `PATCH /api/users/<id>`) kèm cơ chế chặn tự khóa / tự hạ quyền tài khoản đang đăng nhập, đi cùng giao diện web **Quản trị & cấu hình → Tài khoản & phân quyền** (`UserManagementPage.jsx`) và CLI `webapp/manage_users.py` (hỗ trợ `--email` và bootstrap env).

### 2. Tự sinh đề xuất giờ rảnh
- Duy trì bộ sinh giờ rảnh theo 3 khung sáng/chiều/tối cho từng giảng viên và khôi phục nút + hộp thoại xác nhận **Khai toàn bộ giờ rảnh** trong `frontend/src/presentation/pages/TeacherAvailabilityPage.jsx` (chỉ mở cho `assistant`), đọc trực tiếp tham số `availabilityGenerator` từ cấu hình động hiện hành và giữ nguyên giờ đang dạy/lịch đã chốt.

### 3. Bảng cấu hình tham số động 6 nhóm
- Tách hàm kiểm định và áp dụng cấu hình tại chỗ trong `webapp/app_config.py`, thêm tầng nghiệp vụ `webapp/domain/system_config.py` và API `webapp/api/config_api.py` (`GET /api/config`, `PUT /api/config`, `POST /api/config/reset`).
- Đồng bộ tức thì các biến toàn cục giữa `state.py`, `fate_import.py`, `scheduler_core.py` khi cập nhật 6 nhóm tham số (`calendar`, `rooms`, `teacherDayLimits`, `campuses`, `solver`, `availabilityGenerator`), lưu bền vững trong bảng `system_metadata` của CSDL và tự nạp khi khởi động (`webapp/app.py`).
- Xây dựng giao diện web **Quản trị & cấu hình → Cấu hình tham số** (`SystemPage.jsx`, `SystemConfigPage.jsx`).

### 4. Lưu trữ Database-first (SQLite / MySQL 8.0) & Đóng gói triển khai
- Hợp nhất bảng `users` (`test3.0`) với 7 bảng ERD nghiệp vụ (`coordinators`, `lecturers`, `lecturer_availabilities`, `courses`, `classes`, `rooms`, `schedules`) và bảng `system_metadata` trong `config/schema.sql` và `webapp/database.py` qua SQLAlchemy (cấu hình `NullPool` cho SQLite để tránh lỗi khóa file trên Windows, hỗ trợ `DATABASE_URL` MySQL 8.0 cho môi trường web).
- Chuyển `webapp/snapshot.py` và `webapp/domain/hoan_tac.py` sang cơ chế Database-first, tự động migrate một lần nếu phát hiện file `manual_state_snapshot.json` cũ; chỉ xuất JSON dự phòng khi bật `VJU_JSON_BACKUP=true`.
- Hợp nhất `Dockerfile`, `render.yaml`, `docker-compose.yml` (loại bỏ hoàn toàn mật khẩu cứng, chuyển sang biến môi trường `${MYSQL_ROOT_PASSWORD}` / `${DB_PASSWORD}`), khôi phục sửa lỗi tìm kiếm chính xác `#id` (gồm `#0`) trong `ManualEntryPage.jsx` & `scheduleView.js`, và đưa vào bộ test `DensityNavigator.test.jsx`.

### 5. Đồng bộ toàn bộ tài liệu kỹ thuật & người dùng
- Đồng bộ `README.md`, `frontend/README.md`, `doc/System specification.md` (v2.5), `doc/GIAI-THICH-CAU-HINH-BACKEND.md`, `doc/QUY-TRINH-NGHIEP-VU-XEP-TKB.md`, `doc/run.md`, `doc/HUONG_DAN_DEPLOY_RENDER.md`, `doc/HUONG_DAN_SU_DUNG.docx`, `baothaydoi.docx`, `luonghd.docx` và `GuidePage.jsx`.

### 6. Đợt dọn backlog sau Sprint 4 (12/12/2026)
- **BL02 / TC-02:** nút `outline`/`secondary` (gồm "Bộ lọc thêm") có viền đỏ VJU ở trạng thái thường và hover (`frontend/src/app.css`, `theme.css`).
- **BL10 / TC-18..20:** **Chế độ kiểm thử** (`frontend/src/lib/tester-mode.js`, công tắc trên `AppTopbar`, chỉ Trợ lý khoa); hai nút tự sinh giờ rảnh ẩn mặc định.
- **BL08 / TC-13:** quy tắc ký tự Mã/Tên học phần trong `webapp/api/manual_course.py` (trả `400`).
- **TC-S2-BS-11/15/22:** GV thỉnh giảng gắn CTĐT (`webapp/domain/teachers.py`, `webapp/api/authz.py`, `manual_teacher.py`), ĐPCT được gán CTĐT (bảng `users` tự nâng cấp ràng buộc), `version` chống ghi đè (`409`), GĐCT **Xem toàn trường (chỉ đọc)** (`SchedulePage.jsx`).
- **BL07 / TC-10:** thêm `doc/PHAN-QUYEN-VAI-TRO.md`.

## Giới hạn ngoài phạm vi còn giữ nguyên

- Chưa tích hợp trực tiếp cổng OAuth/SSO hoặc máy chủ gửi email SMTP của nhà trường.
- Hệ thống quản lý phòng theo pool sức chứa (`LT`/`LAB`), chưa gán mã phòng vật lý cụ thể; mục **Bản đã lưu** (`#/saved`) là màn chờ và `EventLogPage` lưu trong phiên trình duyệt.

## Kết quả kiểm thử tự động

- **Backend `pytest` (`python -m pytest test/backend -q`)**: **134/134 đạt (100%)** — gồm `test_config_and_users_api.py`, `test_course_input_rules.py`, `test_program_scope.py`.
- **Backend API Regression (`python test/runtests.py`)**: **97/97 đạt (100%)**.
- **Frontend `Vitest` (`npm test`)**: **31/31 tệp test — 166/166 phép kiểm thử đạt (100%)** — gồm `SystemAdminPages.test.jsx`, `DensityNavigator.test.jsx`, `tester-mode.test.jsx`, `program-scope.test.jsx`.
- **Frontend production build (`npm run build`)**: **thành công** (exit code `0`).
