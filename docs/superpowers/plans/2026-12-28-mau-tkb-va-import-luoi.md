# Kế hoạch Triển khai: Vòng lặp Xuất/Nhập Lưới `.xlsx` (1B) & Trang "Mẫu thời khóa biểu" (2A)

> [!NOTE]
> Đây là **tài liệu kế hoạch động (Living Plan)**. Bạn có thể sửa trực tiếp bất kỳ mục nào, tích chọn/bỏ chọn các đầu việc `- [ ]`, hoặc ghi thêm yêu cầu mới vào phần **[Mục bổ sung & Ghi chú mở rộng](#6-muc-bo-sung--ghi-chu-mo-rong)** ở cuối file bất cứ lúc nào.

- **Ngày cập nhật:** `2026-12-28`
- **Phương án đã chốt:** `1B` (Import/Export lưới `.luoi.xlsx` bảo toàn 27 cột) + `2A` (Tab *Mẫu thời khóa biểu* soạn thảo kiểu Excel 27 cột) + `GĐ 3` (Khôi phục lưới vừa màn hình 7 ngày không kéo ngang + hiển thị chữ thích ứng trên màn *Thời khoá biểu*) + `GĐ 4` (Nâng cấp gợi ý ô trống thông minh cho lớp đa vấn đề & tự bỏ chốt → dời giờ → chốt lại ngay trên màn *Thời khoá biểu*)
- **File kế hoạch trong repo:** [2026-12-28-mau-tkb-va-import-luoi.md](file:///d:/Code/Hub/VJU-Calendar/docs/superpowers/plans/2026-12-28-mau-tkb-va-import-luoi.md)

> [!IMPORTANT]
> **Quy tắc làm việc (Commit cục bộ):** Sau khi hoàn thành và kiểm thử đạt từng phần/mốc công việc (ví dụ từng mục `1.x`, `2.x`, `3.x`, `4.2`, `4.3`...), **tự động `git commit` ngay trên máy cục bộ** để chốt mốc an toàn. **Chỉ commit local trên máy, KHÔNG `git push` lên GitHub** trừ khi có yêu cầu rõ ràng.

---

## 1. Bảng theo dõi tiến độ tổng quan

| Mã | Hạng mục | Phương án | Trạng thái | Ghi chú |
| :--- | :--- | :---: | :---: | :--- |
| **GĐ 1.1** | Nâng cấp bộ đọc Lưới `.luoi.xlsx` độc lập (tương thích cả file lưới cũ & lưới sửa tay) | `1B` | ✅ Hoàn thành | Đọc linh hoạt tiêu đề, giữ đúng `LAB/LT`, tự suy `CTĐT`, giữ `RESIDENT` khi merge |
| **GĐ 1.2** | Nhúng sheet `"Du lieu goc"` (27 cột) khi bấm `Xuất lưới` & ghép vị trí lưới khi Import lại | `1B` | ✅ Hoàn thành | Bảo toàn 100% metadata + đồng bộ ô bị di chuyển/xóa/thêm trên sheet lưới |
| **GĐ 1.3** | Kiểm thử tự động (pytest) cho toàn bộ luồng Xuất lưới ↔ Nhập lại | `1B` | ✅ Hoàn thành | 7/7 test pass tại `test_grid_import_and_template.py` |
| **GĐ 2.1** | Backend API xuất khuôn mẫu 27 cột `Giảng dạy cho FATE & BJS` (trống hoặc từ dữ liệu soạn) | `2A` | ✅ Hoàn thành | `fate_template.py` + `api/template.py`, 3/3 test pass tại `test_template_builder.py` |
| **GĐ 2.2** | Thêm tab `"Mẫu thời khóa biểu"` lên Sidebar & cấu hình phân quyền các vai trò | `2A` | ✅ Hoàn thành | Mở cho **mọi vai trò** (`assistant`, `gdct`, `dpct`, `resident`, `viewer`) |
| **GĐ 2.3** | Xây dựng trang `TemplateBuilderPage` (bảng soạn thảo trực tiếp 27 cột + paste Excel + lưu nháp) | `2A` | ✅ Hoàn thành | Hỗ trợ tải khuôn trống, xuất `.xlsx`, mở file cũ lên sửa, đẩy thẳng vào *Dữ liệu học phần* |
| **GĐ 2.4** | Kiểm thử tích hợp Backend + Frontend (Vitest + Pytest) & build giao diện | `2A` | ✅ Hoàn thành | Vitest 8/8 test mới pass, `vite build` xanh |
| **GĐ 3.1** | Khôi phục lưới màn `Thời khoá biểu` vừa khít 7 ngày trên màn hình (không phải kéo ngang) + hiện chữ thích ứng theo độ rộng thẻ | `UI Fix` | ✅ Hoàn thành | `detailed={fullscreen}` + `@container lesson-card` trong `styles.css`, 14/14 test pass |
| **GĐ 3.2** | Sửa thẻ "Đơn vị khác điều phối" bị bo tròn `999px` thành hình tròn/viên thuốc cắt chữ | `UI Fix` | ✅ Hoàn thành | Đổi sang `border-radius: 6px` + `border-style: dashed` (`1.5px`), 10/10 test pass |
| **GĐ 3.3** | Chống đè chữ trên thẻ 1–2 tiết, bổ sung kiểm thử Vitest, build & commit local | `UI Fix` | ✅ Hoàn thành | `flex-shrink: 0` + `line-clamp: 1` cho thẻ 1–2 tiết, 187/187 Vitest pass, `vite build` xanh |
| **GĐ 4.1** | Nâng cấp thuật toán `suggestManualSlots`: hợp nhất ràng buộc đa vấn đề, đa dạng ngày/buổi & ưu tiên dồn cơ sở | `Gợi ý TKB` | ✅ Hoàn thành | Hợp nhất đa vấn đề (`KHAC_CO_SO`, `SATURDAY_CONSENT`, `DI_LAI`…), đa dạng ngày/buổi không chồng lấn, 13/13 test pass |
| **GĐ 4.2** | Gộp thành **1 khối gợi ý duy nhất** trên popup thẻ (`x2`/`x3` vấn đề) & gắn nhãn độ sạch trực quan | `Gợi ý TKB` | ✅ Hoàn thành | Gộp 1 khối gợi ý duy nhất trên `LessonCard`, thêm `Xem thêm`, chấm xanh/cùng CS rõ cả dark mode, 30/30 test pass |
| **GĐ 4.3** | Luồng atomic **Tự bỏ chốt → Dời giờ → Khóa chốt lại** ngay trong màn `Thời khoá biểu` (kèm popup xác nhận 1 bước cho lớp chốt tay) | `Gợi ý TKB` | ⏳ Chưa làm | Endpoint `relock-move` (quyền `manage_data`, hỗ trợ `Học chung`), chạy thẳng với chốt từ Excel, hỏi xác nhận 1 bước với chốt tay |

---

## 2. Sơ đồ luồng khép kín sau khi hoàn thành

```mermaid
flowchart LR
    A["Tab: Mẫu thời khóa biểu (27 cột A..AA)"] -->|"Không sửa: Tải khuôn trống"| B["File .xlsx khuôn chuẩn FATE (sửa trên Excel máy cá nhân)"]
    A -->|"Sửa tay trên Web -> Xuất file"| C["File .xlsx đã có dữ liệu môn học"]
    A -->|"Trợ lý khoa: Đưa thẳng vào hệ thống"| D["Dữ liệu học phần (STATE)"]
    B -->|"Nhập từ Excel"| D
    C -->|"Nhập từ Excel"| D
    D -->|"CP-SAT / Kéo thả"| E["Màn hình: Thời khóa biểu"]
    E -->|"Xuất lưới (.luoi.xlsx)"| F["File .luoi.xlsx (Sheet 1: Lưới Tiết×Thứ + Sheet 2: Dữ liệu gốc 27 cột)"]
    F -->|"Nhập từ Excel (kể cả sau khi sửa ô trên lưới)"| D
```

---

## 3. Thiết kế & Các bước chi tiết — Giai đoạn 1 (Phương án 1B): Xuất lưới ↔ Import `.xlsx`

### 3.1. Vấn đề cần giải quyết triệt để
1. **File `.luoi.xlsx` cũ (chỉ có 1 sheet `"Thoi khoa bieu"` như file bạn đã xuất):**
   - Hiện tại `_parse_grid_cell()` trong [fate_import.py](file:///d:/Code/Hub/VJU-Calendar/webapp/fate_import.py#L943-L1002) bỏ qua phần `· LAB` ở dòng đầu (`FTH3006 📌 · LAB`) làm mọi phòng `LAB` bị biến thành `LT`; gán cứng `program = "Chung"`; bỏ qua dấu ghim `📌`; và bắt buộc cột A phải ghi đúng `"Tiết"` / `"Tiết 1..N"`.
2. **File `.luoi.xlsx` xuất mới từ hệ thống:**
   - Cần giữ nguyên 100% hình thức sheet `"Thoi khoa bieu"` để in/gửi như cũ, đồng thời đính kèm sheet `"Du lieu goc"` (chuẩn FATE) để khi nạp ngược lại không bị rơi mất `Khóa`, `CTĐT`, `Số tín chỉ`, `Số SV`, `Cơ quan GV` (phân loại Cơ hữu/Thỉnh giảng), `Email/SĐT`, `Ghi chú`, `Nhóm học chung` và cả các lớp đang chờ xếp giờ.
   - Nếu người dùng mở file `.luoi.xlsx` bằng Excel và **cắt/dán đổi vị trí ô buổi học sang Thứ/Tiết khác trên sheet `"Thoi khoa bieu"`**, khi import lại hệ thống phải nhận đúng Thứ/Tiết mới trên lưới kết hợp với đủ 27 cột thông tin gốc.

### 3.2. Danh sách file tác động (Giai đoạn 1)
- Modify: [frontend/src/adapters/xuatLuoi.js](file:///d:/Code/Hub/VJU-Calendar/frontend/src/adapters/xuatLuoi.js)
- Modify: [webapp/api/export.py](file:///d:/Code/Hub/VJU-Calendar/webapp/api/export.py)
- Modify: [webapp/fate_export_luoi.py](file:///d:/Code/Hub/VJU-Calendar/webapp/fate_export_luoi.py)
- Modify: [webapp/fate_import.py](file:///d:/Code/Hub/VJU-Calendar/webapp/fate_import.py)
- Modify: [webapp/domain/excel_rows.py](file:///d:/Code/Hub/VJU-Calendar/webapp/domain/excel_rows.py) & [webapp/domain/sections.py](file:///d:/Code/Hub/VJU-Calendar/webapp/domain/sections.py)
- Modify: [webapp/domain/merge.py](file:///d:/Code/Hub/VJU-Calendar/webapp/domain/merge.py)
- Test: [test/backend/test_grid_import_and_template.py](file:///d:/Code/Hub/VJU-Calendar/test/backend/test_grid_import_and_template.py)

### 3.3. Checklist công việc Giai đoạn 1

#### Task 1.1: Nâng cấp bộ đọc Lưới độc lập (`_read_grid_workbook` & `_parse_grid_cell`)
- [x] **Nhận diện khung lưới linh hoạt trong [fate_import.py](file:///d:/Code/Hub/VJU-Calendar/webapp/fate_import.py):**
  - Quét 20 dòng × 5 cột đầu tìm hàng tiêu đề ngày có `>= 2` cột khớp Thứ (`Thứ 2..7`, `T2..T7`, `Chủ nhật`/`CN`, `Mon..Sun`) thay vì ép cứng cột 1 phải ghi `"Tiết"`.
  - Xác định cột nhãn tiết ngay bên trái vùng Thứ; nhận cả `"Tiết 1"`, `"T1"`, số nguyên `1..16`, hoặc `"Tiết 1 (07:30-08:20)"`.
- [x] **Bóc đủ thuộc tính từ ô lưới & dòng tiêu đề phụ (hàng 2):**
  - Tách `roomType` (`"LAB"` / `"LT"`) từ sau dấu `·` ở dòng 1 (`FTH3006 📌 · LAB`), truyền xuống `excel_rows.py` / `sections.py` để giữ đúng `room_type = "LAB"` kể cả khi `thCredits` trống.
  - Bóc cờ `daGhim` (`📌`) từ dòng 1.
  - Đọc dòng mô tả bộ lọc ở hàng 2 (ví dụ `"Chương trình: FTH · Khoá: VJU2024"` hoặc `"Giảng viên: Vũ Văn In (GV#88)"`):
    - Điền mặc định `program` / `cohort` nếu bộ lọc chỉ định 1 giá trị cụ thể; nếu ô thiếu dòng tên GV thì lấy tên GV từ hàng 2.
    - Nếu vẫn chưa có `program`, tự suy mã CTĐT chuẩn từ tiền tố `courseCode`/`classCode` (`FTH* → FTH`, `ECE* / BCE* → ECE`, `CSE* → BCSE`, `SAS* → ESAS`, `MJM* → MJM`, `SCT* → ESCT`, `IEA* → BICA`, `JPS* → BJS`; các mã môn chung `VJU*`, `PHI*`, `PEC*`, `HIS*`, `FLF*` giữ `"Chung"`).
- [x] **Kế thừa hồ sơ Giảng viên khi Gộp thêm (`merge`) hoặc có danh sách Cơ hữu:**
  - Khi nạp lưới, nếu tên GV khớp (`khoa_gv`) với GV đã tồn tại trong `STATE["data"]` (chế độ `merge`) hoặc trong danh sách GV cơ hữu trường, giữ nguyên `org`, `type` (`RESIDENT`/`GUEST`), `title`, `email`, `phone` thay vì gán rỗng thành `GUEST`.

#### Task 1.2: Nhúng sheet `"Du lieu goc"` khi Xuất lưới & đồng bộ hai chiều khi Import lại
- [x] **Gửi kèm định danh lớp khi Xuất lưới ([xuatLuoi.js](file:///d:/Code/Hub/VJU-Calendar/frontend/src/adapters/xuatLuoi.js)):**
  - Trong `dungDuLieuXuatLuoi()`, gắn thêm `sectionIds: l.hocChung ? l.hocChung.members.map(m => m.id) : [l.id]` cho từng ô `cell`, và gửi danh sách `waitingSectionIds` của các lớp chưa có giờ nằm trong bộ lọc hiện tại.
- [x] **Ghi Sheet 2 `"Du lieu goc"` trong [export.py](file:///d:/Code/Hub/VJU-Calendar/webapp/api/export.py) & [fate_export_luoi.py](file:///d:/Code/Hub/VJU-Calendar/webapp/fate_export_luoi.py):**
  - Sheet 1 `"Thoi khoa bieu"` giữ nguyên 100% bố cục, màu sắc, gộp ô như hiện tại.
  - Sheet 2 `"Du lieu goc"` xuất toàn bộ các lớp thuộc phạm vi xuất (cả lớp đã lên lưới và lớp chờ xếp) theo đúng khuôn bảng chuẩn FATE (dùng chung `_set_header` / `_class_row` của `fate_export.py`), kèm cột neo tọa độ ô lưới (ví dụ `G5`, `F6`) để đối chiếu chính xác từng buổi (kể cả lớp học chung `×N`).
- [x] **Hợp nhất `"Thoi khoa bieu"` + `"Du lieu goc"` khi Import ([fate_import.py](file:///d:/Code/Hub/VJU-Calendar/webapp/fate_import.py)):**
  - Khi workbook vừa có sheet dạng lưới `"Thoi khoa bieu"` vừa có sheet `"Du lieu goc"`:
    1. Đọc đủ 27/29 cột metadata từ `"Du lieu goc"`.
    2. Đọc tọa độ `(day, periodStart, periodEnd, duration, location)` thực tế trên `"Thoi khoa bieu"`.
    3. Nếu người dùng đã di chuyển/sửa ô trên sheet `"Thoi khoa bieu"` bằng Excel, cập nhật giờ/địa điểm theo vị trí mới trên lưới nhưng giữ nguyên toàn bộ metadata 27 cột; nếu người dùng gõ thêm ô mới trên lưới thì tự thêm lớp mới.

#### Task 1.3: Kiểm thử Giai đoạn 1
- [x] Viết test trong [test_grid_import_and_template.py](file:///d:/Code/Hub/VJU-Calendar/test/backend/test_grid_import_and_template.py):
  - Test nạp file `.luoi.xlsx` cũ (chỉ có 1 sheet `"Thoi khoa bieu"`, như file mẫu của `GV#88 Vũ Văn In`) → giữ đúng `LAB`, suy đúng `CTĐT = FTH`, đọc đủ 10 buổi.
  - Test round-trip `Xuất lưới` → `Import lại` → giữ nguyên 100% `Khóa`, `CTĐT`, `Số TC`, `Số SV`, `Cơ quan GV (RESIDENT)`, `Email`, `Nhóm học chung`, và `Lớp chờ xếp`.
  - Test mở file `.luoi.xlsx` đổi vị trí 1 buổi trên sheet `"Thoi khoa bieu"` sang Thứ/Tiết khác rồi Import lại → nhận giờ mới + giữ đủ 27 cột gốc.

---

## 4. Thiết kế & Các bước chi tiết — Giai đoạn 2 (Phương án 2A): Tab `"Mẫu thời khóa biểu"`

### 4.1. Cấu trúc chuẩn 27 cột (`A..AA`) lấy từ mẫu `Giảng dạy cho FATE & BJS`

Bảng mẫu trên Web và file `.xlsx` xuất ra bám đúng cấu trúc 3 tầng tiêu đề (dòng 5–7) và 27 cột của mẫu thực tế:

| Cột Excel | Nhóm tiêu đề trên | Nhãn cột lá | Trường dữ liệu (`key`) | Kiểu nhập / Hỗ trợ trên Web |
| :---: | :--- | :--- | :--- | :--- |
| `A` | *(Gộp dọc)* | **TT** | `tt` | Tự đánh số thứ tự hoặc ghi chú `**` |
| `B` | *(Gộp dọc)* | **Mã học phần** | `courseCode` | Text (VD: `FTH2002`, `CSE3003`) |
| `C` | *(Gộp dọc)* | **Tên học phần** | `courseName` | Text *(Bắt buộc khi xuất lớp thật)* |
| `D` | *(Gộp dọc)* | **Số tín chỉ** | `credits` | Số + tự tính dòng tổng `SUM` theo khối |
| `E` | *(Gộp dọc)* | **Mã lớp học phần** | `classCode` | Text (VD: `CSE3003-1`) |
| `F` | *(Gộp dọc)* | **Số tiết** | `soTiet` | Số nguyên (`1..15`, dùng khi chưa chốt giờ) |
| `G` | **Phân bổ TC** | **Lý thuyết** | `ltCredits` | Số |
| `H` | **Phân bổ TC** | **Thực hành** | `thCredits` | Số |
| `I` | *(Gộp dọc)* | **Khóa** | `cohort` | Gợi ý nhanh (`VJU2026..VJU2022`, ghép `+`) |
| `J` | *(Gộp dọc)* | **CTĐT** | `program` | Gợi ý nhanh (`BCSE`, `FTH`, `ESAS`, `MJM`, `ECE`, `ESCT`, `BICA`, `BJS`) |
| `K` | *(Gộp dọc)* | **Số SV theo lớp HP dự kiến** | `expectedStudents` | Số nguyên |
| `L` | **Thời gian** | **Thứ** | `thu` | `2..7`, `CN` (hỗ trợ nhiều buổi xuống dòng) |
| `M` | **Thời gian** | **Tiết đầu** | `tietDau` | `1..15` (hỗ trợ nhiều buổi xuống dòng) |
| `N` | **Thời gian** | **Tiết cuối** | `tietCuoi` | `1..15` (hỗ trợ nhiều buổi xuống dòng) |
| `O` | **`<Tên Học kỳ>`** | **Học hàm, học vị** | `teacherTitle` | Gợi ý (`GS.TS.`, `PGS.TS.`, `TS.`, `ThS.`, `Kỹ sư`) |
| `P` | **`<Tên Học kỳ>`** | **Họ và tên** | `teacherName` | Text (hoặc `Phòng Đào tạo điều phối` / để trống) |
| `Q` | **`<Tên Học kỳ>`** | **Cơ quan công tác** | `teacherOrg` | Gợi ý nhanh `Trường Đại học Việt Nhật` |
| `R` | **`<Tên Học kỳ>`** | **Email** | `teacherEmail` | Email |
| `S` | **`<Tên Học kỳ>`** | **Số điện thoại** | `teacherPhone` | Text (`@` format trong Excel để không mất số `0` đầu) |
| `T` | **Số giờ dạy** | **Lý thuyết** | `teachingHoursLt` | Số |
| `U` | **Số giờ dạy** | **Thực hành** | `teachingHoursTh` | Số |
| `V` | *(Gộp dọc)* | **Địa điểm giảng dạy (Hòa Lạc/Mỹ Đình)** | `location` | Dropdown (`Hòa Lạc`, `Mỹ Đình`, `Online`) |
| `W` | *(Gộp dọc)* | **Hình thức giảng dạy** | `teachingMode` | Dropdown (`Trực tiếp`, `Online`, `LMS`, `Kết hợp`) |
| `X` | *(Gộp dọc)* | **Ngôn ngữ giảng dạy** | `language` | Dropdown (`Tiếng Việt`, `Tiếng Anh`, `Tiếng Nhật`) |
| `Y` | *(Gộp dọc)* | **Yêu cầu khác** | `otherRequirements` | Text |
| `Z` | *(Gộp dọc)* | **Ghi chú** | `notes` | Text |
| `AA` | *(Gộp dọc)* | **Giảng viên điều phối học phần** | `coordinatorOverride` | Text |

### 4.2. Danh sách file tác động (Giai đoạn 2)
- Create: `webapp/fate_template.py` — Sinh workbook `.xlsx` chuẩn 27 cột `Giảng dạy cho FATE & BJS` (gồm Quốc hiệu/Tiêu ngữ, tiêu đề học kỳ động, header gộp 3 tầng dòng 5–7, đóng băng `D8`, định dạng cột SĐT dạng Text `@`, Data Validation dropdown cho `Địa điểm`/`Hình thức`/`Ngôn ngữ`, dòng tổng tín chỉ `=SUM(...)` theo cụm, kèm sheet `Thống kê số lớp HP` & `Hướng dẫn`).
- Create: `webapp/api/template.py` & đăng ký trong [webapp/api/__init__.py](file:///d:/Code/Hub/VJU-Calendar/webapp/api/__init__.py) + [webapp/api/authz.py](file:///d:/Code/Hub/VJU-Calendar/webapp/api/authz.py):
  - `GET /api/manual/template/blank.xlsx?semester=...` — Tải ngay khuôn mẫu trống 27 cột (hoặc kèm dòng ví dụ tùy chọn) khi người dùng không sửa gì trên web.
  - `POST /api/manual/template/export` (thuộc `_READ_ONLY_POST_ENDPOINTS` — mọi vai trò đăng nhập đều xuất file của mình được) — Nhận `{ semesterLabel, sheetName, rows }` người dùng đã sửa trên web → trả về file `.xlsx` 27 cột đúng nội dung vừa sửa.
  - `POST /api/manual/template/parse` (read-only) — Cho phép người dùng chọn 1 file `.xlsx` sẵn có trên máy nạp vào bảng *Mẫu thời khóa biểu* để sửa tiếp trên web (không chạm vào `STATE["data"]`).
- Modify: [frontend/src/constants/nav.js](file:///d:/Code/Hub/VJU-Calendar/frontend/src/constants/nav.js), [frontend/src/constants/roles.js](file:///d:/Code/Hub/VJU-Calendar/frontend/src/constants/roles.js), [frontend/src/App.jsx](file:///d:/Code/Hub/VJU-Calendar/frontend/src/App.jsx):
  - Thêm mục điều hướng **`Mẫu thời khóa biểu`** (`key: "template"`).
  - Bật `BLEED_PAGES` & `FULL_HEIGHT_PAGES` cho `"template"` giống `"manual"` để bảng 27 cột tràn viền và đóng băng tiêu đề + 3 cột đầu (`TT`, `Mã HP`, `Tên HP`) mượt mà.
- Create: `frontend/src/presentation/pages/TemplateBuilderPage.jsx` & `frontend/src/presentation/template/TemplateSpreadsheet.jsx`:
  - Thanh công cụ phía trên:
    - Ô sửa **Tên học kỳ** (VD: `HỌC KỲ 1 NĂM HỌC 2026-2027`).
    - Bộ khởi tạo nhanh: **Bảng trống** | **Chèn dữ liệu mẫu tham khảo** | **Lấy từ Dữ liệu học phần đang có** (có tùy chọn *Xóa trắng cột Thời gian để làm kỳ mới*) | **Mở file `.xlsx` từ máy để sửa**.
    - Bộ lọc nhanh theo `Khóa`, `CTĐT`, ô tìm kiếm + thẻ đếm tổng số dòng, số học phần, tổng tín chỉ.
    - Nhóm nút hành động chính:
      1. **`Tải khuôn mẫu trống (.xlsx)`** — dành cho người không sửa gì, tải thẳng khuôn chuẩn về làm trên Excel.
      2. **`Xuất file .xlsx theo bảng đang sửa`** — xuất đúng dữ liệu trên màn hình ra `.xlsx` 27 cột.
      3. **`Đưa vào Dữ liệu học phần`** *(chỉ hiện với Trợ lý khoa)* — sinh file từ bảng đang sửa và mở thẳng bước Xem trước nhập liệu (`replace` hoặc `merge`) để đưa sang xếp TKB luôn.
  - Bảng soạn thảo trực tiếp (`TemplateSpreadsheet.jsx`):
    - Gõ trực tiếp từng ô, phím `Tab` / `Shift+Tab` / `Enter` / mũi tên di chuyển giữa các ô.
    - Hỗ trợ **dán vùng nhiều ô (`Ctrl+V`)** copy trực tiếp từ Excel / Google Sheets.
    - Thao tác dòng: `+ Thêm dòng môn học`, `+ Thêm dòng GV đồng giảng` (để trống Mã HP/Tên HP đúng quy ước đồng giảng của FATE), `Nhân bản lớp` (tự tăng mã `-1` → `-2`), `Xóa dòng`.
    - Tự động lưu nháp vào `localStorage` (theo user đang đăng nhập) để F5 không mất bài đang làm.
- Modify: [frontend/src/services/schedulerService.js](file:///d:/Code/Hub/VJU-Calendar/frontend/src/services/schedulerService.js) — Thêm các hàm gọi API template.

### 4.3. Checklist công việc Giai đoạn 2
- [x] **Task 2.1:** Xây dựng `webapp/fate_template.py` + `webapp/api/template.py` + phân quyền trong `authz.py`; viết pytest đảm bảo file xuất từ `blank.xlsx` và `POST /api/manual/template/export` đọc ngược lại qua `fate_import.read_rows()` khớp 100% cả 26 trường dữ liệu.
- [x] **Task 2.2:** Khai báo tag `"Mẫu thời khóa biểu"` trên Sidebar (`nav.js`, `roles.js`, `App.jsx`) cho mọi vai trò.
- [x] **Task 2.3:** Xây dựng `TemplateBuilderPage.jsx` + `TemplateSpreadsheet.jsx` (soạn thảo 27 cột, paste từ Excel, lưu nháp `localStorage`, tải khuôn trống, xuất `.xlsx` đã sửa, và đẩy thẳng sang `Dữ liệu học phần`).
- [x] **Task 2.4:** Viết Vitest kiểm thử trang `TemplateBuilderPage` (tải khuôn trống khi chưa sửa, sửa ô → xuất `.xlsx`, khôi phục nháp `localStorage`, đẩy sang `Dữ liệu học phần`) và build kiểm tra giao diện thực tế.

---

## 5. Giai đoạn 3 (Cần sửa lại): Giao diện lưới màn `Thời khoá biểu` vừa màn hình (không phải kéo ngang)

### 5.1. Hiện trạng lỗi phát hiện qua 2 ảnh đối chiếu
1. **Lưới bình thường bị tràn ngang, phải kéo sang ngang mới thấy Thứ 5–Chủ nhật (Ảnh sau update):**
   - Hồi trước (`detailed={fullscreen}`): cả 7 cột ngày (`Thứ 2 .. Chủ nhật`) dùng `minmax(..., 1fr)` nên **nằm trọn trên 1 màn hình, không phải kéo ngang** (chỉ thiếu chữ trên thẻ khi thẻ đủ rộng).
   - Sau commit `402962c`, [SchedulePage.jsx](file:///d:/Code/Hub/VJU-Calendar/frontend/src/presentation/pages/SchedulePage.jsx#L892) đổi thành `detailed={fullscreen || view.gridLessons.length <= 40}`, làm kích hoạt chế độ thẻ cố định rộng **`180px`/cột con** (`DETAIL_CARD_W = 180` + `width: max-content` trong [LessonGridBoard.jsx](file:///d:/Code/Hub/VJU-Calendar/frontend/src/presentation/timetable/LessonGridBoard.jsx#L163-L167)) → một ngày 3 lớp chiếm tới `540px`, cả tuần rộng > 2.000px nên trên màn hình chỉ nhìn thấy Thứ 2–Thứ 4, phải kéo ngang rất bất tiện.
2. **Thẻ "Đơn vị khác điều phối" (`Phòng Đào tạo điều phối`, `JLE`...) bị bo tròn `999px` thành hình tròn/viên thuốc khổng lồ:**
   - Nguyên nhân tại [styles.css](file:///d:/Code/Hub/VJU-Calendar/frontend/src/styles.css#L673-L676) & [styles.css](file:///d:/Code/Hub/VJU-Calendar/frontend/src/styles.css#L1598-L1600): `.lesson-bar.don-vi-khac` đặt `border-radius: 999px`, làm thẻ bị méo tròn và cắt chữ đầu (`ịch sử Đảng`, `nh tế chính trị`, `áo dục thể chất`...).
3. **Tên môn dài trên thẻ 1–2 tiết bị đè lên dòng tên giảng viên:**
   - Trên thẻ ngắn 2 tiết, `.lb-course` chưa giới hạn số dòng hợp lý theo chiều cao `data-short="2"` nên dòng môn học chạm/đè dòng tên giảng viên bên dưới.

### 5.2. File tác động (Giai đoạn 3)
- Modify: [frontend/src/presentation/pages/SchedulePage.jsx](file:///d:/Code/Hub/VJU-Calendar/frontend/src/presentation/pages/SchedulePage.jsx)
- Modify: [frontend/src/presentation/timetable/LessonGridBoard.jsx](file:///d:/Code/Hub/VJU-Calendar/frontend/src/presentation/timetable/LessonGridBoard.jsx)
- Modify: [frontend/src/presentation/timetable/LessonCard.jsx](file:///d:/Code/Hub/VJU-Calendar/frontend/src/presentation/timetable/LessonCard.jsx)
- Modify: [frontend/src/styles.css](file:///d:/Code/Hub/VJU-Calendar/frontend/src/styles.css)
- Test: [test/frontend/LessonCard.test.jsx](file:///d:/Code/Hub/VJU-Calendar/test/frontend/LessonCard.test.jsx) & test cho lưới vừa màn hình

### 5.3. Checklist công việc Giai đoạn 3
- [x] **Task 3.1 — Khôi phục lưới 7 ngày vừa khít màn hình (không kéo ngang) + hiện chữ thích ứng trên thẻ:**
  - Ở chế độ bình thường (`!fullscreen`), luôn dùng lưới `1fr` chia đều **trọn 7 ngày (`Thứ 2 .. Chủ nhật`) vừa khít chiều ngang màn hình** (chỉ khi bật `Toàn màn hình` mới bung thẻ rộng `180px` cuộn ngang).
  - Bật hiển thị chữ thích ứng theo độ rộng thực của từng thẻ bằng CSS Container Query (`container-type: inline-size` trên `.lesson-bar`):
    - Thẻ đủ rộng (`>= 115px`): hiện gọn `Mã lớp`, `Tên môn`, `Giảng viên`.
    - Thẻ trung bình (`68px .. 114px`): hiện gọn `Mã lớp` + `Tên môn` (1 dòng gọn).
    - Thẻ hẹp (`< 68px`, khi ngày quá dày nhiều lớp chồng nhau): tự ẩn chữ để giữ thanh màu gọn sạch, rê chuột/bấm vẫn mở popup chi tiết đầy đủ — **không bao giờ đẩy tràn ngang màn hình**.
  - Commit cục bộ sau khi hoàn thành Task 3.1.
- [x] **Task 3.2 — Sửa hình dạng thẻ "Đơn vị khác điều phối" (`don-vi-khac`):**
  - Bỏ `border-radius: 999px` trên `.lesson-bar.don-vi-khac` và `.lesson-bar.detailed.don-vi-khac`; đổi sang bo góc gọn (`border-radius: 6px`) + **viền nét đứt (`border-style: dashed`)** để phân biệt rõ thẻ không kéo-thả được mà không bao giờ cắt chữ.
  - Commit cục bộ sau khi hoàn thành Task 3.2.
- [x] **Task 3.3 — Chống đè chữ trên thẻ 1–2 tiết, kiểm thử Vitest & build:**
  - Giới hạn số dòng `.lb-course` (`-webkit-line-clamp: 1` cho thẻ 1–2 tiết, `2` dòng cho thẻ 3+ tiết) để tên môn và tên giảng viên luôn tách bạch.
  - Chạy Vitest + `npm run build` kiểm chứng và **commit cục bộ**.

---

## 6. Giai đoạn 4: Nâng cấp Gợi ý ô trống thông minh & Tự bỏ chốt → Dời giờ → Khóa chốt lại (trong màn `Thời khoá biểu`)

### 6.1. Mục tiêu & Quy ước đã chốt
- **Phạm vi:** Chỉ áp dụng trong màn **`Thời khoá biểu`** (popup thẻ buổi học và Hộp thư vấn đề — không thay đổi luồng ở màn `Dữ liệu học phần`).
- **Quyền hạn:** Cơ chế tự bỏ chốt → dời giờ → chốt lại chỉ bật cho **Trợ lý khoa (`manage_data`)**; vai trò không có quyền bỏ chốt (như GĐCT) vẫn giữ chặn như cũ.
- **Phân biệt 2 loại chốt khi bấm ô gợi ý:**
  - **Chốt tự động từ `Nhập từ Excel` (`chot.tuFile === true`):** Bấm ô gợi ý → hệ thống tự mở chốt → dời giờ → khóa chốt lại ngay trong 1 thao tác atomic, hiện thông báo hoàn tất.
  - **Chốt tay bởi người dùng (`!chot.tuFile`):** Bấm ô gợi ý → hiện **popup xác nhận 1 bước ngay tại chỗ** (ghi rõ tên lớp, người chốt trước đó, giờ cũ → giờ mới, và danh sách lớp học chung nếu có) → bấm xác nhận mới chạy trọn gói.
- **Xử lý thẻ nhiều vấn đề (`x2`, `x3`…):** Thay vì lặp lại 2–3 khối gợi ý giống hệt nhau trong popup (ví dụ lớp vừa bị `Hai cơ sở trong một ngày` vừa bị `Thứ 7 – cần xác nhận GV`), gộp thành **1 khối gợi ý duy nhất** ưu tiên các ô giải quyết đồng thời nhiều/tất cả vấn đề.

### 6.2. File tác động (Giai đoạn 4)
- Modify: [webapp/api/chot.py](file:///d:/Code/Hub/VJU-Calendar/webapp/api/chot.py), [webapp/domain/chot.py](file:///d:/Code/Hub/VJU-Calendar/webapp/domain/chot.py), [webapp/api/authz.py](file:///d:/Code/Hub/VJU-Calendar/webapp/api/authz.py)
  - Thêm endpoint atomic `POST /api/manual/section/<int:section_id>/relock-move` (`manage_data`): kiểm tra quyền, kiểm tra không phải lớp đơn vị khác điều phối, validate khung giờ & xung đột, gom toàn bộ thành viên đã chốt trong cùng nhóm `Học chung`; nếu có thành viên chốt tay mà chưa có `confirmManualLock: true` thì trả `409` kèm `{ needsManualLockConfirm: true, lockedSections: [...] }`; khi đủ điều kiện thì chạy atomic `dat_moc → bỏ chốt → dời giờ + đồng bộ lưới → chốt lại tại ô mới → save_snapshot()` (rollback nguyên trạng nếu có lỗi).
- Modify: [frontend/src/adapters/problemInbox.js](file:///d:/Code/Hub/VJU-Calendar/frontend/src/adapters/problemInbox.js)
  - Nâng cấp `suggestManualSlots(sectionId, data, placedLessons, limitOrOptions)`:
    - Hỗ trợ nhận danh sách vấn đề của lớp (`problemTypes`) để hợp nhất ràng buộc (tránh Thứ 7 khi có `SATURDAY_CONSENT`, tránh ngày có cơ sở khác khi có `KHAC_CO_SO`, ưu tiên ngày GV đã có tiết ở cùng cơ sở khi có `DI_LAI` hoặc khi xếp hạng phụ).
    - Đa dạng hóa top ô trả về: ưu tiên **khác ngày / khác buổi (Sáng: tiết 1–5, Chiều: tiết 6–13) và không chồng lấn nhau** trước khi lấy thêm ô kề sát cùng ngày.
    - Trả thêm metadata từng ô: `inWindow`, `sameCampus`, `studentFree`, `resolvesAll`, `remainingTypes` (để hiển thị rõ mức độ sạch / số vấn đề được giải quyết).
    - Hỗ trợ lấy danh sách mở rộng (ví dụ tới 8 ô) để UI hiện 3 ô tốt nhất + nút `Xem thêm`.
- Modify: [frontend/src/presentation/timetable/LessonCard.jsx](file:///d:/Code/Hub/VJU-Calendar/frontend/src/presentation/timetable/LessonCard.jsx), [frontend/src/presentation/schedule/ProblemInbox.jsx](file:///d:/Code/Hub/VJU-Calendar/frontend/src/presentation/schedule/ProblemInbox.jsx), [frontend/src/styles.css](file:///d:/Code/Hub/VJU-Calendar/frontend/src/styles.css)
  - Gộp gợi ý của thẻ thành **1 khối duy nhất** phía dưới danh sách cảnh báo trong popup `LessonCard` (hiển thị tiêu đề kiểu *"Gợi ý ô trống sửa nhanh (xử lý cùng lúc N vấn đề):"*), thêm hỗ trợ cho `DI_LAI`, nút `Xem thêm` khi còn ô sạch, và nhãn trực quan (`Đúng giờ GV`, `Cùng cơ sở`, `(trùng SV)`).
  - Đồng bộ hiển thị nhãn độ sạch & nút `Xem thêm` trong `ProblemInbox`.
- Modify: [frontend/src/services/schedulerService.js](file:///d:/Code/Hub/VJU-Calendar/frontend/src/services/schedulerService.js), [frontend/src/context/AppDataContext.jsx](file:///d:/Code/Hub/VJU-Calendar/frontend/src/context/AppDataContext.jsx), [frontend/src/presentation/pages/SchedulePage.jsx](file:///d:/Code/Hub/VJU-Calendar/frontend/src/presentation/pages/SchedulePage.jsx)
  - Khi người dùng (Trợ lý khoa) bấm ô gợi ý của lớp đang bị chốt trong màn `Thời khoá biểu`:
    - Lớp chưa chốt → gọi `doMoveLesson` như cũ.
    - Lớp chốt tự động từ `Nhập từ Excel` (`tuFile: true`) → gọi ngay `doRelockMoveSection(sectionId, slot)` (atomic bỏ chốt → dời → chốt lại).
    - Lớp đã chốt tay → mở **Dialog xác nhận 1 bước ngay tại chỗ** trên `SchedulePage`, khi bấm *"Bỏ chốt, dời giờ & chốt lại"* thì gọi `doRelockMoveSection(sectionId, slot, { confirmManualLock: true })`.
- Test:
  - Create/Modify: `test/backend/test_relock_move.py` (pytest cho luồng atomic `relock-move`: lớp chốt từ Excel, lớp chốt tay đòi `confirmManualLock`, nhóm `Học chung`, rollback khi lỗi, phân quyền GĐCT bị `403`).
  - Modify: [test/frontend/problemInbox.test.js](file:///d:/Code/Hub/VJU-Calendar/test/frontend/problemInbox.test.js), [test/frontend/LessonCard.test.jsx](file:///d:/Code/Hub/VJU-Calendar/test/frontend/LessonCard.test.jsx), [test/frontend/ScheduleMove.test.jsx](file:///d:/Code/Hub/VJU-Calendar/test/frontend/ScheduleMove.test.jsx).

### 6.3. Checklist công việc Giai đoạn 4
- [x] **Task 4.1 — Nâng cấp thuật toán gợi ý ô trống (`suggestManualSlots`):**
  - Hợp nhất ràng buộc cho lớp có nhiều vấn đề (`CLASH`, `SINH_VIEN`, `KHAC_CO_SO`, `SATURDAY_CONSENT`, `DI_LAI`), đa dạng hóa theo ngày/buổi (tránh trùng lặp 3 ô sát nhau trong cùng 1 ngày), cộng điểm ưu tiên dồn cùng cơ sở, trả về metadata trạng thái (`inWindow`, `sameCampus`, `studentFree`, `resolvesAll`).
  - Viết Vitest kiểm thử đầy đủ & **commit local**.
- [x] **Task 4.2 — Gộp 1 khối gợi ý duy nhất trên popup thẻ (`LessonCard`) & nâng cấp hiển thị (`ProblemInbox`):**
  - Xóa tình trạng lặp 2–3 khối nút gợi ý khi 1 thẻ có `x2`/`x3` vấn đề; gắn nhãn độ sạch trực quan (chấm xanh `Đúng giờ GV`, badge `Cùng cơ sở`, `(trùng SV)`) và nút `Xem thêm`.
  - Viết Vitest kiểm thử & **commit local**.
- [ ] **Task 4.3 — Luồng atomic "Tự bỏ chốt → Dời giờ → Khóa chốt lại" + Popup xác nhận 1 bước cho lớp chốt tay:**
  - Backend `POST /api/manual/section/<id>/relock-move` (atomic, hỗ trợ `Học chung`, phân quyền `manage_data`, lưu `dat_moc` & `save_snapshot()`).
  - Frontend tích hợp trên `SchedulePage` (chỉ trong màn `Thời khoá biểu`: chạy thẳng với chốt từ Excel, mở popup xác nhận 1 bước tại chỗ với lớp chốt tay).
  - Chạy đầy đủ Pytest + Vitest + `npm run build` & **commit local**.

---

## 7. Quy tắc & Điểm đã chốt

1. **Quyền truy cập tab `"Mẫu thời khóa biểu"`:** Đã chốt mở cho **tất cả vai trò đã đăng nhập** (`Trợ lý khoa`, `Giám đốc CT`, `Điều phối CT`, `Giảng viên cơ hữu`, `Xem thôi`); riêng nút **"Đưa vào Dữ liệu học phần"** chỉ hiện cho **Trợ lý khoa**.
2. **Cách triển khai:** Làm tuần tự từng giai đoạn trong phiên hiện tại.
3. **Quy tắc Git Commit:** Sau mỗi phần hoàn chỉnh và test pass, tự động **`git commit` cục bộ trên máy** (tuyệt đối không `git push` lên GitHub).

---

## 8. Mục bổ sung & Ghi chú mở rộng

*(Bạn có thể ghi thêm bất kỳ yêu cầu mới, lỗi giao diện, quy tắc cột Excel đặc thù, hoặc tính năng giai đoạn sau vào danh sách dưới đây)*

- [ ] *(Chỗ trống để bạn thêm yêu cầu bổ sung mới...)*
