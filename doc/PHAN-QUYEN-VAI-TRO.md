# Phân quyền vai trò — VJU Calendar

Tài liệu này đóng hạng mục **BL07 / AC-00.7** (Sprint 0). Nó mô tả 5 vai trò sử dụng, quyền của từng vai trò, cách đổi vai trò và Chế độ kiểm thử. Nguồn sự thật trong mã:

- Backend: `webapp/domain/roles.py` (`ROLE_CAPABILITIES`) và `webapp/api/authz.py` (kiểm tra phiên, CSRF, quyền, phạm vi CTĐT).
- Frontend: `frontend/src/constants/roles.js` (`ROLE_DEFINITIONS`). Frontend chỉ ẩn hoặc hiện giao diện; mọi quyền đều được backend kiểm tra lại.

## 1. Bảng vai trò

| Vai trò (mã) | Năng lực backend | Được làm | Không được làm |
|---|---|---|---|
| Giám đốc CT (`gdct`) | `read`, `schedule`, `manage_guests` | Xếp lịch và kéo-thả **trong CTĐT được gán**; quản lý GV thỉnh giảng thuộc CTĐT mình hoặc GV dùng chung; xem toàn trường ở chế độ chỉ đọc | Sửa lịch hoặc GV của CTĐT khác; sửa GV cơ hữu; cấu hình; quản lý tài khoản |
| Điều phối CT (`dpct`) | `read`, `manage_guests` | Quản lý hồ sơ và giờ có thể dạy của GV thỉnh giảng. Nếu tài khoản được gán CTĐT thì chỉ trong CTĐT đó (cộng GV dùng chung) | Xếp lịch; sửa GV cơ hữu |
| Trợ lý khoa (`assistant`) | toàn bộ: `schedule`, `manage_data`, `manage_lecturers`, `manage_availability`, `manage_users`, `manage_config`, ... | Xếp lịch toàn trường; nhập dữ liệu; cập nhật giờ rảnh cơ hữu; gán CTĐT cho GV; cấu hình hệ thống; quản lý tài khoản; bật Chế độ kiểm thử | — |
| Giảng viên cơ hữu (`resident`) | `read`, `declare_own_availability` | Khai giờ rảnh cho **đúng hồ sơ GV gắn với tài khoản** | Sửa thông tin khác; sửa hồ sơ của người khác |
| Xem thôi (`viewer`) | `read` | Tra cứu lịch và nhật ký | Mọi thao tác ghi |

## 2. Phạm vi theo chương trình đào tạo (CTĐT)

Mục này áp dụng cho TC-S2-BS-11, TC-S2-BS-15 và TC-S2-BS-22.

- **CTĐT của một GV** gồm hai nguồn: CTĐT được khai báo tay (trường `programs`, do Trợ lý khoa gán hoặc tự gán khi GĐCT/ĐPCT tạo GV) và CTĐT của các lớp GV đang dạy. GV không thuộc CTĐT nào được coi là **dùng chung**.
- GĐCT/ĐPCT đã gán CTĐT chỉ thấy và sửa GV thỉnh giảng của CTĐT mình cùng GV dùng chung. Gửi trường `programs` từ các vai trò này sẽ bị từ chối với mã 403.
- **Chống ghi đè:** mỗi hồ sơ GV có số `version`. Khi lưu, client gửi kèm `version` đã đọc. Nếu người khác vừa lưu trước, backend trả **409** và client phải tải lại dữ liệu.
- **GĐCT xem toàn trường:** nút "Xem toàn trường (chỉ đọc)" trên trang Thời khoá biểu bỏ khoá CTĐT để xem mọi lớp. Ở chế độ này không kéo-thả và không xếp lịch được; muốn sửa thì bấm "Về CTĐT …".

## 3. Đăng nhập và đổi vai trò

- Mỗi tài khoản gắn đúng **một** vai trò (bảng `users`). Muốn đổi vai trò, người dùng đăng xuất (menu tên vai trò → "Đăng xuất") rồi đăng nhập tài khoản khác. Trợ lý khoa có thể đổi vai trò của tài khoản trong mục **Hệ thống → Tài khoản**.
- Ràng buộc dữ liệu tài khoản:
  - `gdct` bắt buộc có CTĐT.
  - `dpct` có thể gán CTĐT (không bắt buộc).
  - `resident` bắt buộc có mã GV.
  - Các vai trò còn lại không dùng hai trường này.

## 4. Chế độ kiểm thử (BL10 / AC-00.10)

- Hai nút tự sinh giờ rảnh ("Tự động khai giờ rảnh" trong ngăn kéo GV và "Khai toàn bộ giờ rảnh") **mặc định bị ẩn**.
- Trợ lý khoa bật hoặc tắt chế độ bằng nút bình thí nghiệm "Chế độ kiểm thử" trên thanh trên cùng. Trạng thái được lưu ở `localStorage` (khoá `vju.testerMode`).
- Khi đăng nhập bằng vai trò không có quyền cập nhật giờ rảnh cơ hữu, chế độ tự tắt và nút công tắc không hiện.
- Backend vẫn yêu cầu quyền `manage_availability` cho API sinh toàn bộ giờ rảnh.

## 5. Kiểm thử liên quan

| Ca kiểm thử | Tệp |
|---|---|
| Bảng quyền | `test/backend/test_roles.py`, `test/frontend/roles.test.js` |
| Đăng nhập, CSRF, phạm vi GĐCT | `test/backend/test_auth.py` |
| Phạm vi CTĐT, ĐPCT gán CTĐT, 409 | `test/backend/test_program_scope.py` |
| Lọc GV theo CTĐT, GĐCT xem toàn trường | `test/frontend/program-scope.test.jsx` |
| Chế độ kiểm thử (TC-18..TC-20), viền đỏ nút (TC-02) | `test/frontend/tester-mode.test.jsx` |
