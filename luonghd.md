# Luồng hoạt động xếp thời khóa biểu (Bản tích hợp Sprint 4)

```text
[0] Đăng nhập bằng tài khoản VJU (username hoặc email @vju.ac.vn / @st.vju.ac.vn)
        ↓
[1] Trợ lý khoa: Chuẩn bị dữ liệu học phần (nhập Excel 2 bước Gộp thêm/Thay thế),
    quản trị tài khoản & chỉnh bảng cấu hình tham số động 6 nhóm (#/system)
        ↓
[2] GĐCT / ĐPCT / Trợ lý khoa: Quản lý giảng viên thỉnh giảng và cập nhật giờ có thể dạy
        ↓
[3] Giảng viên cơ hữu (tự khai) hoặc Trợ lý khoa (nhập thay / "Khai toàn bộ giờ rảnh")
        ↓
[4] Xếp lịch 2 giai đoạn CP-SAT: GĐCT theo CTĐT phụ trách hoặc Trợ lý khoa toàn trường
        ↓
[5] Kiểm tra kết quả, kéo-thả chỉnh sửa, lưu vào CSDL hợp nhất (Database-first) & xuất Excel
```

## 0. Đăng nhập và phân quyền tài khoản VJU

Người dùng đăng nhập qua `LoginScreen` (`POST /api/auth/login`) bằng `username` hoặc email VJU (`@vju.ac.vn` / `@st.vju.ac.vn`). Máy chủ tự xác định đúng 1 trong 5 vai trò (`gdct`, `dpct`, `assistant`, `resident`, `viewer`) và phạm vi (`program` cho GĐCT, `teacherId` cho GV cơ hữu), đồng thời kiểm soát chặt quyền truy cập và `X-CSRF-Token` trên mọi API backend (`webapp/api/authz.py`).

## 1. Chuẩn bị dữ liệu học phần, tài khoản và cấu hình động

- **Trợ lý khoa (`assistant`)** có quyền nhập Excel hai bước (xem trước phát hiện lỗi → chọn **Gộp thêm** hoặc **Thay thế**), nhập/sửa học phần, lớp học phần và nhóm học chung tại màn **Dữ liệu học phần** (`#/manual`).
- Tại mục **Quản trị & cấu hình** (`#/system`), Trợ lý khoa quản lý danh sách tài khoản VJU (**Tài khoản & phân quyền**, `/api/users`) và chỉnh nóng **6 nhóm tham số động** (`calendar`, `rooms`, `teacherDayLimits`, `campuses`, `solver`, `availabilityGenerator` qua `/api/config`).

## 2. Chuẩn bị giảng viên thỉnh giảng

**GĐCT, ĐPCT hoặc Trợ lý khoa** có thể mời giảng viên thỉnh giảng, nhập/cập nhật hồ sơ và khai báo giờ có thể dạy (hoặc bấm **Tự động khai giờ rảnh** cho từng giảng viên khi Trợ lý khoa bật **Chế độ kiểm thử**). GĐCT/ĐPCT đã gán CTĐT chỉ thấy và sửa giảng viên thỉnh giảng của CTĐT mình cùng giảng viên dùng chung.

## 3. Khai báo giờ rảnh giảng viên cơ hữu

- **Giảng viên cơ hữu (`resident`)** đăng nhập vào đúng hồ sơ `teacherId` được gán cho tài khoản để tự khai giờ rảnh Thứ 2–Thứ 6 (hệ thống chặn sửa hồ sơ người khác và chặn Thứ 7 bằng HTTP `403`/`400`).
- **Trợ lý khoa (`assistant`)** có thể cập nhật thay từng giảng viên hoặc dùng nút **Khai toàn bộ giờ rảnh** (có hộp thoại xác nhận, giữ nguyên giờ đang dạy và lịch đã chốt) dựa trên tham số `availabilityGenerator` đang cấu hình.

## 4. Xếp lịch hai giai đoạn (CP-SAT)

- **GĐCT** xếp lịch trong phạm vi CTĐT được gán (`program`); yêu cầu xếp ngoài CTĐT bị backend từ chối (`403`).
- **Trợ lý khoa** xếp lịch trên phạm vi toàn bộ dữ liệu đang nạp.
- **ĐPCT** và **Xem thôi** không có quyền xếp lịch (`403`).
- Giai đoạn 1 xếp giảng viên thỉnh giảng trước; Giai đoạn 2 ghép giảng viên cơ hữu vào các ô trống còn lại mà không phá vỡ cam kết Giai đoạn 1.

## 5. Rà soát, lưu CSDL hợp nhất và xuất báo cáo

Người có quyền kiểm tra kết quả trên lưới tuần, bản đồ mật độ (`DensityNavigator`), hộp thư vấn đề (`ProblemInbox`), kéo-thả chỉnh sửa, ghim/chốt lớp rồi lưu trực tiếp vào **CSDL hợp nhất Database-first** (7 bảng nghiệp vụ TKB + `users` + `system_metadata` trên SQLite hoặc MySQL 8.0), hoàn tác về mốc gần nhất (`moc_hoan_tac`) và xuất Excel chuẩn FATE hoặc lưới TKB.

## Giới hạn ngoài phạm vi còn giữ nguyên

- Tài khoản VJU được xác thực trên CSDL nội bộ của hệ thống (chưa nối trực tiếp cổng OAuth/SSO hoặc máy chủ SMTP gửi email tự động của nhà trường).
- Hệ thống kiểm soát phòng theo pool sức chứa (`LT`/`LAB`), chưa gán mã phòng vật lý cụ thể; mục **Bản đã lưu** (`#/saved`) vẫn là màn chờ.
