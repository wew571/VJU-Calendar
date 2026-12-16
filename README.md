# 📅 VJU-Calendar — Hệ Thống Hỗ Trợ Xếp Thời Khóa Biểu Tự Động

> **Chào mừng bạn đến với dự án VJU-Calendar!**  
> Tài liệu này được biên soạn dành cho các thành viên mới trong đội ngũ phát triển, thầy cô giáo vụ và người dùng muốn tìm hiểu, vận hành hoặc tiếp tục hoàn thiện hệ thống xếp thời khóa biểu của Trường Đại học Việt Nhật (VJU).

---

## 🎯 1. Mục Tiêu Của Dự Án

Việc xếp thời khóa biểu thủ công cho hàng trăm lớp học phần mỗi kỳ luôn là một bài toán rất phức tạp và tốn nhiều thời gian. Người phụ trách cần cân đối nhiều điều kiện:
- **Giảng viên thỉnh giảng** chỉ rảnh vào một số khung giờ cố định.
- **Giảng viên cơ hữu** cần phân bổ lịch dạy hợp lý.
- **Sinh viên cùng một lớp/ngành** không thể học 2 môn cùng một lúc.
- **Phòng học** có giới hạn về số lượng, sức chứa và phân bố ở các cơ sở khác nhau.

**VJU-Calendar** ra đời nhằm:
1. **Tự động hóa tính toán:** Ứng dụng "bộ não" giải toán thông minh để tìm ra phương án xếp lịch tối ưu chỉ trong vài giây đến vài phút.
2. **Hỗ trợ điều phối linh hoạt (Bán tự động):** Cho phép người có nhiệm vụ xếp lịch dễ dàng kéo-thả, chỉnh sửa thủ công và hệ thống sẽ tự động cảnh báo nếu phát sinh trùng lịch.
3. **Tiết kiệm thời gian & Hạn chế sai sót:** Nhập dữ liệu trực tiếp từ file Excel kế hoạch giảng dạy và xuất ra bảng thời khóa biểu hoàn chỉnh, sẵn sàng sử dụng.

---

## 🏗️ 2. Cấu Trúc Hệ Thống (Dễ hiểu)

Hệ thống được chia thành 2 phần chính hoạt động phối hợp với nhau:

```mermaid
graph LR
    User([👤 Người dùng / Giáo vụ])
    
    subgraph Frontend ["🖥️ Giao diện Web (Frontend)"]
        UI[Trang web hiển thị lịch, kéo thả, bảng biểu]
    end
    
    subgraph Backend ["⚙️ Bộ xử lý & Thuật toán (Backend)"]
        API[Máy chủ tiếp nhận yêu cầu Flask]
        Core[Bộ não tính toán & Xếp lịch tự động CP-SAT]
        Excel[Xử lý đọc / xuất file Excel]
    end
    
    User <-->|Thao tác trực quan| UI
    UI <-->|Gửi & Nhận dữ liệu| API
    API <--> Core
    API <--> Excel
```

1. **Giao diện Web (Frontend - Thư mục `frontend/`):**
   - Là nơi người dùng thao tác trực tiếp: xem lưới lịch theo tuần, xem danh sách lớp, chọn giờ rảnh cho giảng viên, bấm nút tự động xếp lịch và kéo-thả để chỉnh sửa.
   - Giao diện được thiết kế hiện đại, mang tông màu đỏ đặc trưng của thương hiệu VJU.

2. **Bộ xử lý trung tâm (Backend - Thư mục `webapp/`):**
   - Nhận dữ liệu từ file Excel và lưu trữ trạng thái phiên làm việc.
   - Chứa **bộ não tính toán (Thuật toán CP-SAT)** để tự động giải quyết các ràng buộc phức tạp (không để trùng phòng, trùng giảng viên, trùng giờ sinh viên).
   - Xuất kết quả cuối cùng ra file Excel chuẩn định dạng.

---

## 🛠️ 3. Công Nghệ Sử Dụng

Dự án ưu tiên các công nghệ hiện đại, ổn định và dễ bảo trì:

| Thành phần | Công nghệ chính | Vai trò trong hệ thống |
|---|---|---|
| **Giao diện** | **React + Vite** | Giúp trang web phản hồi tức thì, mượt mà và trực quan. |
| **Kiểu dáng & Màu sắc** | **Tailwind CSS + shadcn/ui** | Tạo nên giao diện đẹp mắt, nhất quán theo phong cách nhận diện VJU. |
| **Máy chủ API** | **Python (Flask)** | Tiếp nhận các thao tác từ giao diện và điều phối các tác vụ. |
| **Cơ sở dữ liệu (Database-first)** | **SQLAlchemy + SQLite / MySQL 8.0** | Lưu hợp nhất 7 bảng nghiệp vụ TKB (`coordinators`, `lecturers`, `lecturer_availabilities`, `courses`, `classes`, `rooms`, `schedules`), bảng tài khoản VJU (`users`), mốc hoàn tác và cấu hình động (`system_metadata`). |
| **Bộ não giải toán** | **Google OR-Tools (CP-SAT)** | Thuật toán giải bài toán tối ưu hóa, tự động xếp lịch theo các quy tắc nghiệp vụ. |
| **Xử lý bảng tính** | **Pandas / OpenPyXL** | Đọc dữ liệu từ file Excel đầu vào và xuất file Excel kết quả. |

---

## 🔄 4. Quy Trình Hoạt Động Của Hệ Thống

Quy trình xếp lịch cơ bản trên hệ thống diễn ra qua 5 bước (sau khi đăng nhập bằng tài khoản VJU):

```
[Bước 0: Đăng nhập VJU] ──> Đăng nhập bằng username hoặc email @vju.ac.vn / @st.vju.ac.vn; hệ thống tự gắn đúng vai trò & phạm vi.
          │
          ▼
[Bước 1: Nạp dữ liệu & cấu hình] ──> Trợ lý khoa (assistant) nạp file Excel 2 bước (Gộp thêm / Thay thế), quản trị tài khoản và chỉnh 6 nhóm tham số động (#/system).
          │
          ▼
[Bước 2: Chuẩn bị giờ thỉnh giảng] ──> GĐCT / ĐPCT / Trợ lý khoa cập nhật hồ sơ và giờ có thể dạy của giảng viên thỉnh giảng (hoặc tự sinh đề xuất).
          │
          ▼
[Bước 3: Khai giờ cơ hữu] ──> Giảng viên cơ hữu tự khai giờ rảnh cá nhân; Trợ lý khoa có thể cập nhật thay hoặc dùng nút "Khai toàn bộ giờ rảnh".
          │
          ▼
[Bước 4: Xếp lịch & lưu DB] ──> GĐCT xếp CTĐT phụ trách; Trợ lý khoa xếp toàn trường. Mọi thay đổi và mốc hoàn tác lưu trực tiếp vào CSDL hợp nhất.
```

ĐPCT không có quyền xếp lịch. JLE và Phòng Đào tạo điều phối nghiệp vụ nhưng không có vai trò đăng nhập riêng theo yêu cầu hiện tại. Backend xác thực tài khoản lưu trong CSDL (SQLite mặc định hoặc MySQL 8.0 qua `DATABASE_URL`) và kiểm tra quyền + `X-CSRF-Token` theo vai trò cho mọi API.

---

## 📂 5. Bản Đồ Thư Mục Dự Án

```text
VJU-Calendar/
├── config/                       # Cấu hình cục bộ & lược đồ CSDL
│   ├── schema.sql                # Lược đồ 9 bảng hợp nhất (7 bảng TKB + users + system_metadata)
│   ├── backend-example.json      # Mẫu tham số lịch học và solver của Flask
│   ├── frontend-example.json     # Mẫu thiết lập proxy API cho Vite
│   ├── backend.json              # Cấu hình backend thật (tự tạo, Git bỏ qua)
│   └── frontend.json             # Cấu hình frontend thật (tự tạo, Git bỏ qua)
├── frontend/                     # Giao diện React + Vite
│   ├── public/                   # Tài nguyên tĩnh
│   ├── src/
│   │   ├── adapters/             # Chuyển đổi và phân tích dữ liệu từ API
│   │   ├── components/           # Thành phần giao diện dùng chung
│   │   ├── constants/            # Hằng số, điều hướng & ma trận vai trò
│   │   ├── context/              # Trạng thái dùng chung của React
│   │   ├── hooks/                # React hooks
│   │   ├── lib/                  # Tiện ích frontend
│   │   ├── presentation/         # Màn đăng nhập, TKB, dữ liệu, quản trị hệ thống (#/system)
│   │   ├── services/             # Gọi API backend kèm X-CSRF-Token
│   │   ├── App.jsx               # Component gốc
│   │   └── main.jsx              # Điểm khởi tạo React
│   ├── package.json              # Dependencies và script npm
│   └── vite.config.js            # Đọc proxy từ config/frontend.json
├── webapp/                       # Backend Python Flask
│   ├── api/                      # Các endpoint HTTP (auth, authz, users, config_api, solve, ...)
│   ├── domain/                   # Quy tắc nghiệp vụ (roles, system_config, hoan_tac, pham_vi, ...)
│   ├── app.py                    # Điểm khởi động Flask + nạp cấu hình từ DB
│   ├── app_config.py             # Đọc, kiểm tra và áp dụng nóng cấu hình 6 nhóm tham số
│   ├── database.py               # Lớp CSDL SQLAlchemy hợp nhất (SQLite / MySQL 8.0)
│   ├── manage_users.py           # CLI quản trị tài khoản VJU (create/list/disable-user)
│   ├── scheduler_core.py         # Mô hình xếp lịch CP-SAT 2 giai đoạn
│   ├── state.py                  # Trạng thái phiên làm việc
│   ├── snapshot.py               # Lưu/nạp Database-first + tự động migrate từ JSON cũ
│   ├── fate_import.py            # Đọc và chuẩn hóa Excel
│   ├── fate_export.py            # Xuất dữ liệu Excel chuẩn FATE
│   ├── fate_export_luoi.py       # Xuất lưới thời khóa biểu
│   ├── fate_audit.py             # Kiểm tra dữ liệu Excel
│   ├── fate_lecturers.py         # Đọc danh sách giảng viên
│   ├── kiem_tra_pham_vi.py       # Kiểm tra xếp lịch theo phạm vi
│   ├── kiem_tra_chuyen_di.py     # Kiểm tra tối ưu di chuyển
│   ├── kiem_tra_nhom_sinh_vien.py # Kiểm tra trùng lịch sinh viên
│   └── requirements.txt          # Dependencies Python (Flask, OR-Tools, SQLAlchemy, PyMySQL)
├── doc/                          # Tài liệu dự án
│   ├── System specification.md   # Đặc tả hệ thống v2.5 (bản tích hợp hoàn chỉnh)
│   ├── PHAN-TICH-RANG-BUOC.md
│   ├── QUY-TRINH-NGHIEP-VU-XEP-TKB.md
│   ├── HUONG_DAN_SU_DUNG.docx
│   ├── HUONG_DAN_DEPLOY_RENDER.md # Hướng dẫn đóng gói Docker & triển khai HTTPS Render
│   ├── GIAI-THICH-CAU-HINH-BACKEND.md # Giải thích 6 nhóm tham số cấu hình động
│   └── run.md                    # Hướng dẫn chạy và kiểm thử chuyên sâu
├── Dockerfile                    # Đóng gói multi-stage React + Flask/Gunicorn
├── docker-compose.yml            # Môi trường phát triển & MySQL 8.0 (dùng biến môi trường)
├── render.yaml                   # Render Blueprint triển khai web HTTPS
├── main.py                       # Khởi chạy cả backend và frontend
├── .gitignore                    # Danh sách file Git bỏ qua
└── README.md                     # Tài liệu tổng quan
```

---

## 🚀 6. Hướng Dẫn Khởi Chạy (Dành Cho Người Mới)

### Yêu cầu chuẩn bị
Trước khi bắt đầu, hãy đảm bảo máy tính của bạn đã cài đặt:
- **Python** (phiên bản 3.10 trở lên)
- **Node.js** (phiên bản 18 trở lên)

---

### Bước 1: Cài đặt thư viện (Chỉ cần làm lần đầu tiên)

Mở cửa sổ dòng lệnh (Terminal / Command Prompt / PowerShell) và chạy:

**1. Cài đặt thư viện Backend (Python):**
```bash
cd webapp
py -m pip install -r requirements.txt
```

**2. Cài đặt thư viện Frontend (Node.js):**
```bash
cd ../frontend
npm install
```

---

### Bước 2: Chuẩn bị hai file cấu hình

Hai file cấu hình thật luôn nằm trong `config/` ở thư mục gốc dự án (không phụ thuộc vào thư mục bạn chạy lệnh), và đều bị Git bỏ qua:

- `config/backend.json`: quy tắc lịch học, số phòng, giới hạn ngày dạy, khối ca và tham số solver của backend.
- `config/frontend.json`: địa chỉ backend mà Vite chuyển tiếp lời gọi API tới.

Trong thư mục `config/` đã có sẵn hai file mẫu để bạn tham khảo và sao chép:

- `config/backend-example.json` → tạo `config/backend.json` dựa theo mẫu này.
- `config/frontend-example.json` → tạo `config/frontend.json` dựa theo mẫu này.

Bạn có thể giữ nguyên các giá trị trong file mẫu để chạy thử, hoặc nhận cấu hình phù hợp từ người cung cấp hệ thống. Không đưa dữ liệu nhạy cảm lên Git.

Nếu chưa có một hoặc cả hai file cấu hình, khi chạy `py main.py`, chương trình sẽ tạo các file còn thiếu dưới dạng trống rồi dừng. Hãy mở hai file mẫu `*-example.json` trong `config/`, điền nội dung tương ứng vào file thật rồi chạy lại. File cần đúng định dạng JSON; chương trình không ghi đè file đã có.

Muốn hiểu ý nghĩa từng mục trong `config/backend.json`, xem giải thích chi tiết tại `doc/GIAI-THICH-CAU-HINH-BACKEND.md`.

Sau khi sửa file `config/frontend.json`, hãy dừng chương trình và chạy lại để áp dụng thay đổi. Riêng **6 nhóm tham số backend** (`calendar`, `rooms`, `teacherDayLimits`, `campuses`, `solver`, `availabilityGenerator`), Trợ lý khoa (`assistant`) có thể chỉnh trực tiếp ngay trên giao diện web (**Quản trị & cấu hình → Cấu hình tham số**, API `/api/config`) và áp dụng nóng lập tức mà không cần khởi động lại máy chủ. Không đưa hai file cấu hình thật lên Git.

---

### Bước 3: Chạy chương trình

Trước khi đăng nhập lần đầu, hãy tạo tài khoản quản trị (`assistant`) trong thư mục `webapp` (hoặc đặt sẵn biến môi trường `VJU_BOOTSTRAP_ADMIN_USER` và `VJU_BOOTSTRAP_ADMIN_PASSWORD` khi triển khai Docker/Render):

```bash
py manage_users.py create-user --username admin --email admin@vju.ac.vn --role assistant
```

Chương trình sẽ hỏi mật khẩu hai lần (tối thiểu 12 ký tự) và không ghi mật khẩu vào lịch sử dòng lệnh.
Tài khoản có thể đăng nhập bằng `username` hoặc email VJU (`@vju.ac.vn` / `@st.vju.ac.vn`).
Các vai trò `gdct` cần thêm `--program MA_CTDT`; vai trò `resident` cần thêm `--teacher-id MA_GIANG_VIEN`.
Sau khi đăng nhập bằng tài khoản `assistant`, bạn có thể tạo, sửa, phân quyền và bật/khóa tài khoản trực tiếp ngay trên giao diện web (**Quản trị & cấu hình → Tài khoản & phân quyền**) hoặc dùng CLI (`list-users`, `disable-user`).

**Lưu trữ Database-first:** Toàn bộ dữ liệu học phần, giảng viên, lịch đã lưu, mốc hoàn tác, cấu hình tham số động và tài khoản người dùng đều được lưu hợp nhất trong CSDL (mặc định là `webapp/vju_calendar.sqlite3`, đổi đường dẫn bằng `VJU_DATABASE_PATH`, hoặc kết nối MySQL 8.0 bền vững qua biến môi trường `DATABASE_URL`). Nếu hệ thống phát hiện file `manual_state_snapshot.json` cũ khi CSDL đang trống, hệ thống sẽ tự động chuyển dữ liệu sang CSDL một lần duy nhất; chỉ ghi thêm bản sao JSON nếu đặt `VJU_JSON_BACKUP=true`.

Sau bước 1, cửa sổ dòng lệnh đang ở thư mục `frontend/`. Chạy lệnh sau để trở về thư mục gốc và khởi động cả backend lẫn frontend:

```bash
cd ..
py main.py
```

Chương trình sẽ kiểm tra hai file cấu hình, cài thêm thư viện nếu còn thiếu, tạo lại `frontend/dist` rồi khởi chạy hệ thống. Có thể mở `http://127.0.0.1:5055` để dùng bản giao diện vừa build, hoặc mở đúng địa chỉ frontend do Vite hiển thị trong cửa sổ dòng lệnh (thường là `http://localhost:5173`) để phát triển với hot-reload. Không dùng lại một tiến trình `main.py` cũ sau khi kéo mã mới; hãy dừng và chạy lại để bản build được cập nhật. Khi muốn dừng, nhấn `Ctrl+C`.

---

## ✨ 7. Các Tính Năng Nổi Bật

1. **Lưới Thời Khóa Biểu Trực Quan:** Xem lịch học theo dạng tuần, lọc theo từng Giảng viên, từng Phòng học hoặc từng Chương trình đào tạo.
2. **Kéo - Thả Điều Chỉnh:** Cho phép giáo vụ di chuyển ca học trực tiếp trên lưới lịch.
3. **Cảnh Báo Xung Đột Tức Thì:** Tự động phát hiện và cảnh báo màu đỏ nếu phát sinh trùng giờ giảng viên hoặc trùng phòng.
4. **Xếp Lịch Linh Hoạt Theo Phạm Vi:** Có thể xếp lịch cho toàn trường hoặc xếp riêng cho từng Chương trình đào tạo / Khóa sinh viên.
5. **Hoàn Tác (Undo / Redo):** Dễ dàng quay lại trạng thái trước đó nếu lỡ thao tác nhầm.
6. **Kiểm Tra Lỗi File Excel:** Tự động chỉ ra các dòng dữ liệu bị thiếu hoặc trùng lặp mã lớp ngay khi tải file lên.

---

## 🤝 8. Hỗ Trợ & Đóng Góp

- Nếu gặp sự cố trong quá trình cài đặt hoặc vận hành, bạn có thể kiểm tra thêm tài liệu chi tiết tại:
  - `doc/System specification.md`: Đặc tả hệ thống v2.5 (bản tích hợp hoàn chỉnh Sprint 4).
  - `doc/run.md`: Hướng dẫn kỹ thuật và lệnh kiểm thử sâu (`pytest`, `runtests.py`, `vitest`).
  - `doc/HUONG_DAN_DEPLOY_RENDER.md`: Hướng dẫn đóng gói Docker và triển khai HTTPS lên Render.
  - `doc/QUY-TRINH-NGHIEP-VU-XEP-TKB.md`: Quy trình nghiệp vụ đào tạo chi tiết.
  - `doc/GIAI-THICH-CAU-HINH-BACKEND.md`: Giải thích 6 nhóm tham số cấu hình động.
- Chúc bạn có trải nghiệm làm việc hiệu quả và thuận lợi cùng **VJU-Calendar**! 🎉