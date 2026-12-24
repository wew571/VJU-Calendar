# Kế hoạch tiếp quản và ổn định VJU-Calendar

**Ngày lập** 24/12/2026 · **Người thực hiện** 1 lập trình viên · **Trạng thái** M1–M6 hoàn tất cục bộ ngày 24/12/2026
**Mốc khảo sát** `main` tại `d6fcf44` cùng thay đổi cục bộ chưa commit. Khi bắt đầu cần ghi lại phiên bản thực tế.

> **Mục tiêu đầu tiên** là bảo đảm người dùng nhập đúng file, lưu đúng dữ liệu và có thể khôi phục khi xảy ra lỗi. Sau đó mới tách phương án của từng người và hoàn thiện quy trình bàn giao. Nếu chỉ có một tuần, hãy làm đến M1 và ghi rõ giới hạn dùng chung.

## 1. Bảng kế hoạch cho một người

Mỗi ngày công tương đương 6 giờ tập trung, đã tính thời gian viết test và tự rà soát. Ước lượng ban đầu giả định môi trường chạy được như lần khảo sát. Các dòng thực hiện tuần tự. Đánh dấu xong khi có bằng chứng nghiệm thu, không tính phần trăm theo số dòng code.

| Xong | Mã | Công việc và đầu ra | Phụ thuộc | Ngày công | Mốc |
|---|---|---|---|---:|---|
| [x] | T01 | Tái lập bản đang chạy, sao lưu và phục hồi thử | — | 1 | M1 |
| [x] | T02 | Lưu lịch, nhập file và hoàn tác an toàn khi DB lỗi | T01 | 2–3 | M1 |
| [x] | T03 | Tách lượt nhập Excel và danh sách giảng viên | T02 | 1–2 | M1 |
| [x] | T04 | Đồng bộ kéo thả, lưu, xuất và thông báo lỗi | T03 | 1 | M1 |
| [x] | T05 | Kiểm tra đầu vào theo phạm vi và điều hướng sửa lỗi | T04 | 2–3 | M2 |
| [x] | T06 | So sánh trước/sau cho cả hai cách xếp | T05 | 1–2 | M2 |
| [x] | T07 | Thêm phiên bản dữ liệu và lưu phương án riêng | T06 | 2–3 | M3 |
| [x] | T08 | Loại bỏ ảnh hưởng chéo giữa các phiên xếp lịch | T07 | 3–5 | M3 |
| [x] | T09 | Mở lại, so sánh, khôi phục và áp dụng phương án | T08 | 2–3 | M3 |
| [x] | T10 | Chạy thử xuyên suốt, diễn tập nâng cấp và quay lui | T09 | 2–3 | M4 |
| [x] | T11 | Thí điểm gửi duyệt, trả lại và công bố nếu được chấp thuận | M4 + quyết định nghiệp vụ | 3–5 | M5 tùy chọn |
| [x] | T12 | Tối ưu thời gian chờ nếu số đo cho thấy cần thiết | M4 + số đo | 2–4 | M5 tùy chọn |

Xem [bảng M6 và nhật ký T13–T18](#m6) để theo dõi các vấn đề phát hiện sau nghiệm thu M5.

| Điểm dừng | Tổng công từ đầu | Có thể bàn giao | Giới hạn còn lại |
|---|---:|---|---|
| M1 | 5–7 ngày | Bản vá lỗi nhập, lưu và kéo thả cho một người điều phối | Bản nháp xếp lịch vẫn dùng chung. Chưa cho nhiều người cùng xếp |
| M2 | 8–12 ngày | Dùng thử với dữ liệu khoa, biết lớp nào cần sửa và vì sao | Chưa có lịch sử phương án riêng |
| M3 | 15–23 ngày | Bản thử nhiều tài khoản trên môi trường kiểm thử | Cần kiểm tra DB đích và diễn tập khôi phục |
| M4 | **17–26 ngày** | Bản ứng viên triển khai có biên bản kiểm thử và hướng dẫn vận hành | Chưa bao gồm quy trình phê duyệt mới |
| M5 | 22–35 ngày nếu làm cả hai mục | Bàn giao và công bố có kiểm soát | Thử cục bộ T11, đo T12 và giữ xử lý đồng bộ |
| M6 | Thêm 7,5–12,5 ngày sau M5 | Liên kết tài khoản đúng bộ dữ liệu, chặn lịch thiếu, đồng bộ khi xuất và ghép công bố độc lập | Vẫn dùng một worker. Cần xác nhận lại tài khoản GV cũ khi nâng cấp |

**Dự trù thực tế cho M4** khoảng 21–32 ngày công khi cộng 20% dự phòng và làm tròn lên, tương đương 5–7 tuần nếu có 5 ngày làm việc mỗi tuần. Sau T03 và T08, thay ước lượng bằng số giờ thực tế. Nếu vượt dự toán, thu hẹp phạm vi bàn giao đến mốc trước, giữ nguyên phần kiểm thử phục hồi dữ liệu.

## 2. Hiện trạng cần giữ làm đối chứng

| Quan sát ở lần rà soát | Rủi ro cần khóa bằng test |
|---|---|
| 176 test backend và 178 test frontend qua trên máy cục bộ | Test cũ vẫn có thể bỏ sót lỗi phối hợp nhiều người. Lưu riêng kết quả của bản gốc và bản có thay đổi cục bộ |
| Khi giả lập lỗi ghi DB, API lưu thường trả HTTP 200 và báo lưu 207 buổi | Người dùng tưởng đã lưu. Mốc hoàn tác có thể đi trước dữ liệu thật |
| A xem trước A.xlsx, B xem trước B.xlsx, A xác nhận nhưng nguồn trả về B.xlsx | Hai file khảo sát cùng nội dung. Test mới phải dùng hai nội dung khác nhau |
| A xếp tự động, B thấy bản nháp của A, xuất file và cập nhật giảng viên đều bị 409 | Bị khóa công việc ngoài phạm vi. Sau khi A hủy, B xuất được |
| File FATE có 290 buổi cần xếp, 207 đã có giờ, 83 chưa có giờ | Phân biệt buổi học với mã lớp duy nhất. Một mã lớp có thể có nhiều buổi |
| Xếp tự động không bật kiểm thử cho 128 buổi có giờ, 162 chờ, trong đó 79 từng có giờ | Không đánh giá chất lượng chỉ bằng số xung đột hoặc trạng thái OPTIMAL |
| 90 chờ vì thiếu GV, 55 thiếu giờ xác nhận, 17 vướng ràng buộc. Xếp từng bước dừng ở 86 buổi thỉnh giảng chưa sẵn sàng | Hai đường xếp kiểm tra phạm vi khác nhau. Không cộng 86 vào 162 |

Các con số này là kết quả quan sát với `FATE.TKB.HK1 2026-2027-2.xlsx` và SQLite tạm. Dùng để phát hiện thay đổi bất thường. Không ép mọi phiên bản solver trả đúng cùng một phương án. Chưa có số đo tải thực tế, kiểm thử Azure hay xác nhận trên MySQL ở lần khảo sát.

### Tài liệu và ranh giới

- Đọc [luồng Sprint 4](../luonghd.md), [nghiệp vụ xếp TKB](QUY-TRINH-NGHIEP-VU-XEP-TKB.md), [phân quyền](PHAN-QUYEN-VAI-TRO.md), [ràng buộc](PHAN-TICH-RANG-BUOC.md) và [góp ý sử dụng](../VJU-Calendar-gop-y.md). Đối chiếu với mã đang chạy trước khi coi một mục là đã triển khai.
- Giữ React/Vite, Flask, OR-Tools CP-SAT, SQLite và MySQL. Giữ cả hai cách xếp, nhập gộp/thay thế, ghim, chốt, lớp học chung và xuất FATE. Chưa thay solver hoặc viết lại giao diện toàn bộ.
- Giữ quyền của 5 vai trò. GĐCT xếp trong CTĐT được giao, trợ lý khoa ghi lịch chính thức. ĐPCT quản lý thỉnh giảng theo phạm vi, GV cơ hữu khai giờ của mình, người xem chỉ đọc. Kiểm tra quyền tại API.
- Chưa đưa SSO, gán mã phòng vật lý, tự động tính số lớp cần mở hoặc quản lý đồng thời nhiều học kỳ vào M1–M4. Gắn mã bộ dữ liệu để tránh áp dụng nhầm phương án giữa các lần thay file.
- M1–M2 dùng một tiến trình backend và một người điều phối xếp lịch. Khóa trong tiến trình không bảo vệ nhiều worker. Chỉ mở rộng khi kiểm chứng được việc đọc lại dữ liệu mới và chống ghi đè ở DB.

## 3. Cách bắt đầu và kiểm tra từng đầu việc

### T01 — Dựng môi trường có thể phục hồi

- [x] Ghi `git rev-parse HEAD`, `git status --short`, `git diff --stat` và danh sách file chưa được theo dõi. Đặc biệt giữ các thay đổi ở Problem Inbox, SchedulePage, lưới lịch và test liên quan. Không reset hoặc đưa tài liệu cá nhân vào commit.
- [x] Đối chiếu phiên bản chạy thực tế với Git, ghi loại DB, số worker, cấu hình và cách khởi động. Không sao chép mật khẩu vào nhật ký.
- [x] Tạo nhánh riêng cho từng mốc, ví dụ `codex/vju-m1-data-safety`. So sánh HEAD sạch bằng bản xuất git archive riêng để không động đến thay đổi cục bộ.
- [x] Sao lưu nhất quán bằng công cụ của DB đang dùng. Phục hồi vào DB riêng, so số buổi, GV, nhóm học chung, giờ chốt, metadata và mốc hoàn tác. Chỉ dùng dữ liệu đã ẩn thông tin cá nhân cho test chia sẻ.
- [x] Chạy bộ test dưới đây. Lưu kết quả và thời gian vào biên bản cục bộ. Kiểm tra đường dẫn DB thực tế trước khi chạy tình huống ghi lỗi.

Chạy từ thư mục gốc bằng PowerShell trong phiên riêng, sau khi đã cài phụ thuộc theo [README](../README.md). Các biến dưới đây chỉ áp dụng cho phiên kiểm thử.

```powershell
$reviewDir = Join-Path $env:TEMP ("vju-review-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $reviewDir
$env:VJU_DATABASE_PATH = Join-Path $reviewDir "review.sqlite3"
$env:SNAPSHOT_PATH = Join-Path $reviewDir "review.json"
$env:DATABASE_URL = ""
$env:DB_HOST = ""
$env:VJU_JSON_BACKUP = "false"
py -m pytest test/backend -q --tb=short
npm --prefix frontend test
npm --prefix frontend run build
git status --short
```

**Điều kiện qua T01** có thể tái lập bản hiện tại và khôi phục trên DB trống. Nếu build hoặc test gốc lỗi, ghi tên ca, log và nguyên nhân trước khi sửa. Không dùng DB thật để thử lỗi ghi.

### Quy tắc làm việc từ T02

Mỗi dòng T02–T12 có một vòng kiểm tra riêng. Các tên file test mới dưới đây là đề xuất tạo khi triển khai. Chỉ chạy sau khi đã viết ca tương ứng.

1. Viết test tái hiện trước khi sửa, kiểm tra test thất bại đúng nguyên nhân.
2. Sửa phạm vi nhỏ nhất đủ để test qua. Chạy lại test liên quan và kiểm tra bằng hai phiên trình duyệt nếu đụng đến trạng thái dùng chung.
3. Đọc lại diff, chạy `git diff --check`, chỉ stage file hoặc từng hunk thuộc đầu việc. Mỗi thay đổi độc lập có một commit để dễ quay lui.
4. Cuối mỗi mốc chạy lại cả hai bộ test và build. Ghi mã commit, môi trường, kết quả, lỗi còn mở và bước phục hồi vào bảng cuối file.

## 4. M1 — Chặn các lỗi gây mất hoặc ghi nhầm dữ liệu

### T02 — Ghi dữ liệu và mốc hoàn tác cùng giao dịch

**Nơi sửa** `webapp/database.py`, `webapp/snapshot.py`, `webapp/domain/hoan_tac.py`, `webapp/api/schedule.py`, `webapp/api/import_excel.py`, `webapp/api/lecturers.py`. Rà toàn bộ nơi gọi bằng `rg -n "save_snapshot|dat_moc" webapp`.

- [x] Tạo `test/backend/test_atomic_writes.py`. Giả lập hàm ghi trả False, ném ngoại lệ và lỗi khi ghi metadata sau khi ghi dữ liệu. Kiểm tra cả lưu thường lẫn lưu tự động.
- [x] Tách hàm ghi nhận cùng kết nối DB cho dữ liệu và mốc. Đã mở rộng `save_snapshot(metadata=...)` và `save_data_to_db` hiện có để dùng chung giao dịch, không thêm một lớp ghi nữa. Khi lỗi, rollback và trả mã `PERSIST_FAILED` kèm HTTP 500, giữ bản nháp để thử lại.
- [x] Giữ bản sao trạng thái trước thao tác dưới khóa API. Khi ghi DB lỗi, phục hồi STATE trước khi trả lỗi và nhả khóa. Các API khác chỉ đọc được thay đổi sau khi nhả khóa. Không xóa lượt nhập khi DB thất bại. Phân biệt lỗi lưu DB với cảnh báo bản sao JSON phụ.
- [x] Áp dụng lần lượt cho lưu lịch, nhập gộp/thay thế, hoàn tác, cập nhật GV, học phần, ghim/chốt và nhóm học chung có ghi DB. Kiểm tra riêng nhập danh sách cơ hữu khi chưa có học phần.
- [x] Kiểm tra mốc khôi phục chứa đủ dữ liệu liên quan, gồm danh sách cơ hữu và phạm vi nếu thao tác thay đổi chúng. Xác nhận sau restart bằng cách đọc từ DB mới mở.

**Đạt khi** mọi ca lỗi giữ nguyên dữ liệu và mốc cũ ở cả RAM và DB, giao diện không báo thành công, thử lại chỉ ghi một lần. Chạy `py -m pytest test/backend/test_atomic_writes.py test/backend/test_database.py -q`.

### T03 — Ràng buộc lượt nhập với đúng người và đúng file

**Nơi sửa** `webapp/api/import_excel.py`, `webapp/api/lecturers.py`, `frontend/src/services/schedulerService.js`, `frontend/src/context/AppDataContext.jsx`, `frontend/src/presentation/manual/ImportExcelDialog.jsx` và `ImportLecturersDialog.jsx` cùng thư mục.

- [x] Tạo `test/backend/test_import_sessions.py` và `test/frontend/ImportSession.test.jsx`. Dùng hai tài khoản, hai tab cùng tài khoản và hai file có mã lớp khác nhau.
- [x] Tạo `webapp/domain/import_sessions.py`. Preview trả `importId`, tên file, loại dữ liệu, hạn dùng và dấu nhận biết phiên bản đầu vào. Gắn người tạo từ phiên đăng nhập. Giới hạn số lượt và dọn lượt hết hạn.
- [x] Commit và tải báo cáo lỗi đều dùng đúng ID. Yêu cầu gửi rõ `mode` cho nhập TKB. Từ chối thiếu ID, sai chủ, sai loại, đã dùng hoặc dữ liệu nền đã đổi. Kiểm tra lại trước khi ghi. Sau T07 dùng chung phiên bản DB.
- [x] Hiển thị tên file, số buổi thêm/sửa và phạm vi bị thay thế trước xác nhận. Gửi lại sau lỗi mạng phải nhận kết quả cũ hoặc cảnh báo đã xử lý, không gộp trùng.
- [x] Cập nhật frontend và backend cùng đợt. Tab cũ thiếu ID phải yêu cầu xem trước lại.

**Đạt khi** A chỉ có thể nhập nội dung A đã xem. Sau khi A thay dữ liệu, B phải xem lại nếu bản nền đã cũ. Kiểm tra cả tải file lỗi, gộp, thay thế và danh sách GV. Chạy `py -m pytest test/backend/test_import_sessions.py -q` và `npm --prefix frontend test -- ImportSession`.

### T04 — Phân biệt thay đổi trên lưới và dữ liệu đã lưu

**Nơi sửa** `frontend/src/presentation/pages/SchedulePage.jsx`, `frontend/src/presentation/schedule/ScheduleToolbar.jsx`, `SaveMoveDialog.jsx`, `MoveReasonDialog.jsx`, `frontend/src/context/AppDataContext.jsx`, `webapp/api/schedule.py`, `frontend/src/presentation/pages/GuidePage.jsx`.

- [x] Mở rộng `test/frontend/ScheduleToolbar.test.jsx` và tạo `test/frontend/ScheduleMove.test.jsx`. Kéo một buổi rồi bấm lưu, xuất, hoàn tác, đổi trang trước khi xác nhận.
- [x] Truyền `pendingMove` vào thanh thao tác. Chặn lưu/xuất/hoàn tác cho đến khi áp dụng hoặc hủy. Sau khi áp dụng ghi rõ “Đã cập nhật bản nháp” và thao tác cần làm để ghi chính thức.
- [x] Phân biệt lỗi 409 cần lý do với lớp đã khóa, bản nháp của người khác hoặc dữ liệu cũ. Chỉ mở hộp nhập lý do khi API trả xung đột có thể giải trình.
- [x] Ghi rõ phạm vi đang xem, đang xếp và sẽ lưu. Hiển thị đúng quyền GĐCT. Bỏ lời hứa có lịch sử phiên bản trong hướng dẫn đến khi T09 hoàn tất.

**Đạt khi** không xuất nhầm vị trí cũ, không mất thao tác khi request thất bại và không yêu cầu nhập lý do cho một lớp bị khóa. Chạy `npm --prefix frontend test -- ScheduleToolbar ScheduleMove`.

## 5. M2 — Giúp người dùng biết cần sửa gì

### T05 — Kiểm tra đầu vào theo CTĐT và khóa học

- [x] Tạo `test/backend/test_schedule_readiness.py` với các ca thiếu GV, giờ rảnh chưa xác nhận, giờ sinh tự động, đã có giờ Excel, lớp chốt, lớp bỏ qua, lớp thuộc nhiều CTĐT và nhóm học chung.
- [x] Tạo `webapp/domain/readiness.py` với `check_readiness(data, scope, mode) -> dict`. Dùng lại quy tắc của `webapp/domain/automatic_schedule.py`, `webapp/scheduler_core.py` và `webapp/domain/pham_vi.py`. Không gắn nhãn thiếu giờ cho buổi được phép giữ giờ cũ.
- [x] Trong `webapp/api/solve.py` thêm `POST /api/schedule/readiness` chỉ đọc. Khai báo quyền và giới hạn CTĐT trong `webapp/api/authz.py`. Trả số buổi, danh sách `sectionId`, mã lý do, mức độ và hành động phù hợp. Không đưa xung đột chỉ biết sau giải vào số liệu kiểm tra trước.
- [x] Kết nối `schedulerService.js`, `SchedulingWorkflowDialog.jsx`, `frontend/src/adapters/problemInbox.js` và `SchedulePage.jsx`. Bấm vào lỗi mở đúng hồ sơ hoặc hướng dẫn liên hệ người có quyền. Khi quay lại giữ nguyên bộ lọc và chạy lại kiểm tra.
- [x] Thêm `test/frontend/ScheduleReadiness.test.jsx`. Xác nhận không sửa được dữ liệu ngoài quyền và không đếm hai lần một buổi có nhiều lỗi.

**Đạt khi** trước khi xếp, người dùng thấy đúng phạm vi, số buổi thiếu thông tin, cách xử lý và lựa chọn xếp thử nếu thuật toán hỗ trợ. Không tự sinh giờ để làm đẹp tỷ lệ.

### T06 — So sánh kết quả theo cùng một mẫu

- [x] Tạo `test/backend/test_schedule_comparison.py`. Cố định một mẫu nhỏ có buổi mất giờ, đổi giờ, đổi GV, giữ nguyên và xếp mới. Kiểm tra cả hai cách giải cùng phạm vi.
- [x] Tạo `webapp/domain/schedule_comparison.py` với `compare_schedule(before, after, scope) -> dict`. So theo ID buổi trong cùng bộ dữ liệu. Tách riêng xung đột ngoài phạm vi, buổi thiếu GV và buổi mất giờ. Kiểm tra `đã xếp + chờ = tổng trong phạm vi`.
- [x] Tích hợp vào `webapp/api/solve.py`, `frontend/src/adapters/scheduleView.js`, `SchedulePage.jsx` và `ProblemInbox.jsx`. Cho phép bấm xem danh sách bị ảnh hưởng. Cảnh báo nổi bật nếu số buổi có lịch giảm.
- [x] Thêm `test/frontend/problemInbox.comparison.test.jsx` riêng để giữ nguyên `problemInbox.test.js` chưa theo dõi của người dùng. Kiểm tra cả tình huống 0 xung đột nhưng còn chờ, dữ liệu trống, bộ lọc không có kết quả và chế độ kiểm thử.
- [x] Chạy lại file FATE. Đối chiếu từng buổi từng có giờ nay bị bỏ khỏi phương án. Ghi lý do thay đổi so với mốc 79. Giữ nguyên chính sách chốt cho đến khi quyết định nghiệp vụ được xác nhận.

**Đạt khi** người dùng phân biệt được “solver đã chạy xong”, “đã xếp đủ” và “được phép ghi chính thức”. Phương án chưa đạt không tự thay dữ liệu đầu vào.

## 6. M3 — Cho phép nhiều người làm việc độc lập

### T07 — Lưu phương án có phiên bản

- [x] Tạo `test/backend/test_schedule_versions.py` kiểm tra DB mới, DB cũ đã có dữ liệu, nâng cấp hai lần, restart, hai người ghi từ cùng phiên bản và thay file làm lặp ID buổi.
- [x] Bổ sung schema qua `webapp/database.py` theo cách thêm mới, có phiên bản migration. Tạo `webapp/domain/schedule_versions.py`. Mỗi bộ dữ liệu có `datasetId` và `revision`. Mỗi phương án có `planId, datasetId, baseRevision, ownerId, scope, status, version, payload, createdAt`.
- [x] Lưu dữ liệu đủ tái hiện phương án, gồm giờ, GV, ghim, chốt, nguồn giờ, tham số và kết quả kiểm tra. Không sao chép tài khoản hoặc thông tin liên hệ không cần thiết vào phương án.
- [x] Mọi thay đổi đầu vào ảnh hưởng đến lịch phải tăng revision trong cùng giao dịch. Ghi có điều kiện theo revision, trả `409 STALE_REVISION` nếu bản nền đã đổi. Thay thế toàn bộ tạo datasetId mới. Gộp dữ liệu tăng revision.
- [x] Kiểm tra cùng một bộ test trên SQLite và MySQL tạm. So lại giá trị khóa số sau khi chuyển đổi JSON và dữ liệu cũ sau nâng cấp.

**Đạt khi** chạy nâng cấp lại không nhân đôi dữ liệu, hai yêu cầu đồng thời chỉ một yêu cầu được ghi trên cùng phiên bản, phương án cũ vẫn mở xem được sau restart.

### T08 — Tách đường xử lý dữ liệu chính thức và bản nháp

Đây là phần rủi ro cao nhất. Chia thành ba commit có thể kiểm tra riêng.

| Thứ tự | Phạm vi | Bằng chứng cần có |
|---|---|---|
| 8a | Tách đầu vào solver và kết quả khỏi STATE dùng chung trong `webapp/api/solve.py`, `webapp/domain/luoi.py`, `webapp/domain/pinning.py`, `webapp/domain/pham_vi.py`, `webapp/domain/teacher_replacement_draft.py` | Giải xong hoặc lỗi giữa chừng đều không đổi dữ liệu chính thức |
| 8b | Chuyển kéo thả, bỏ ghim, hủy, đọc kết quả, lưu và xuất sang đúng planId trong `webapp/api/schedule.py`, `webapp/api/export.py`, `webapp/api/authz.py`, `webapp/app.py` | B không đọc nháp A khi chưa được chia sẻ. B vẫn xuất được lịch chính thức |
| 8c | Tách dữ liệu chính thức và phương án đang chọn trong `frontend/src/context/AppDataContext.jsx`, `schedulerService.js` và `SchedulePage.jsx` | Đổi tài khoản, F5, mở hai tab và đổi phạm vi không làm lẫn phương án |

- [x] Tạo `test/backend/test_plan_isolation.py` và `test/frontend/PlanIsolation.test.jsx`. Chạy lại tình huống hai trợ lý và thêm GĐCT khác CTĐT. Kiểm tra lớp dùng chung không bị sửa ngoài quyền.
- [x] Chạy cả tự động và từng bước với bản sao đầu vào. Giai đoạn 2 phải tham chiếu đúng phương án, phạm vi và phiên bản của giai đoạn 1. Hủy chỉ ảnh hưởng bản đang chọn.
- [x] Giới hạn khóa chung ở đoạn lấy bản sao và cập nhật ngắn sau khi tách hết phần ghi chung. Khi trả kết quả kiểm tra lại revision. Không tháo khóa trước khi test cô lập qua.
- [x] Kiểm tra hai tiến trình cùng DB. Nếu cache vẫn cũ, giữ cấu hình một tiến trình và ghi giới hạn vào hướng dẫn triển khai cho đến khi xử lý xong.

**Đạt khi** A xếp thử, B cập nhật giờ và xuất bản chính thức được. A vẫn xem được kết quả nhưng không ghi đè bản mới của B. B không thể hủy hoặc sửa nháp của A bằng cách đổi ID.

### T09 — Lịch sử, khôi phục và áp dụng

- [x] Tạo `webapp/api/plans.py`, đăng ký trong `webapp/api/__init__.py` và khai báo quyền trong `webapp/api/authz.py`. Đề xuất `GET /api/plans`, `GET /api/plans/<id>`, `POST /api/plans/<id>/clone`, `POST /api/plans/<id>/apply`.
- [x] Thay `SavedSchedulesStubPage.jsx` bằng `frontend/src/presentation/pages/SavedSchedulesPage.jsx`. Cập nhật `HistoryPage.jsx`, `GuidePage.jsx` và dịch vụ API. Hiển thị tên, phạm vi, người tạo, thời gian và phiên bản nền.
- [x] Cho phép khôi phục thành bản nháp mới, giữ nguyên lịch sử. Trước khi áp dụng, kiểm tra lại quyền, revision và xung đột trên toàn bộ dữ liệu. Chỉ ghi các buổi thuộc phạm vi được phép. Bản thử dùng giờ giả không được áp dụng.
- [x] Tạo `test/backend/test_plan_apply.py` và `test/frontend/SavedSchedulesPage.test.jsx`. Thử nhấn hai lần, DB lỗi, bản cũ, lớp dùng chung và lịch chốt thủ công. GĐCT được lưu nháp riêng, quyền ghi lịch chính thức vẫn thuộc trợ lý khoa.

**Đạt khi** sau khởi động lại có thể mở hai phương án, xem chênh lệch, tạo bản sao và áp dụng đúng một lần. Khi chưa có T11, dùng cơ chế chia sẻ chỉ đọc có chỉ định cho trợ lý khoa, kiểm tra quyền phía server và ghi nhật ký người áp dụng.

## 7. M4 — Nghiệm thu và triển khai thử

### T10 — Chạy kịch bản đầu cuối

Đã chạy bằng tài khoản thử, DB biệt lập, sáu hồ sơ Edge và sáu hồ sơ Cốc Cốc. Xem [biên bản và hướng dẫn vận hành](BIEN-BAN-KIEM-THU-VJU.md).

| ID | Thao tác | Điều kiện đạt |
|---|---|---|
| E01 | Trợ lý nhập file, xem lỗi, gộp, thay thế, mở lại | Đúng file, đúng số buổi và đúng nguồn |
| E02 | ĐPCT sửa GV thỉnh giảng. GV cơ hữu tự khai giờ | Đúng CTĐT và đúng hồ sơ. Chặn thay đổi ngoài quyền |
| E03 | GĐCT chạy từng bước, thử đổi CTĐT giữa hai giai đoạn | Yêu cầu xếp lại khi đổi phạm vi. Lịch bên ngoài giữ nguyên |
| E04 | Trợ lý chạy tự động trên FATE và trên mẫu đủ dữ liệu | FATE giải thích được lớp chờ. Mẫu đủ dữ liệu đi đến bước áp dụng |
| E05 | Kéo thả, ghim, chốt, hoàn tác, thử lỗi DB rồi khởi động lại | Không báo thành công giả, không mất mốc, không ghi nhầm giờ |
| E06 | A giải, B sửa giờ, A áp dụng bản cũ | B làm việc bình thường. A được báo cần cập nhật |
| E07 | Người xem tải lịch, thử truy cập bản nháp riêng | Chỉ xem/xuất dữ liệu được phép. Không có thao tác ghi |
| E08 | Xuất lưới theo bộ lọc và xuất FATE, nhập lại vào DB trống | Phạm vi, số buổi, giờ, GV khớp phần định dạng hỗ trợ. Ghi rõ trường không hỗ trợ |
| E09 | Nâng cấp bản sao DB cũ, phục hồi thử và so sánh | Đối chiếu đủ các bảng và metadata. Ghi thời gian phục hồi thực tế |

- [x] Chạy toàn bộ lệnh T01, các ca E01–E09, kiểm tra log lỗi và hai trình duyệt. Chạy trên đúng loại DB dự kiến triển khai.
- [x] Ghi phiên bản frontend/backend, migration, cấu hình worker, bản sao lưu và cách trở về phiên bản trước. Thử trên môi trường kiểm thử trước khi cho người dùng thật truy cập.
- [x] Dừng triển khai nếu có ghi nhầm, mất dữ liệu, sai quyền, hiển thị nháp như lịch chính thức hoặc chưa phục hồi thử thành công. Chưa có DB đích thì ghi rõ chỉ đạt mức thử cục bộ.

### Quay lui khi phát hiện lỗi

| Tình huống | Hành động |
|---|---|
| Lỗi giao diện hoặc API chưa đổi schema | Dừng thao tác bị ảnh hưởng, quay về cặp frontend/backend tương thích đã kiểm tra, chạy lại E01 và E05 |
| Lỗi sau khi thêm bảng phiên bản | Tạm dừng ghi, giữ các bảng mới, chỉ chạy bản cũ nếu đã thử tương thích trên bản sao. Không xóa bảng để quay lui nhanh |
| Có dữ liệu mới sau khi nâng cấp | Sao lưu trạng thái hiện tại, đối chiếu phần phát sinh, phục hồi vào DB riêng và kiểm tra trước khi chuyển kết nối. Không ghi đè trực tiếp bằng bản sao cũ |
| Kết quả solver khác thường | Giữ lịch chính thức, đóng chức năng áp dụng phương án lỗi, lưu bộ đầu vào đã ẩn danh và tái hiện trên môi trường thử |

## 8. M5 — Chỉ làm khi có nhu cầu xác nhận

### T11 — Bàn giao giữa GĐCT và trợ lý khoa

- [x] Người dùng xác nhận ngày 24/12/2026. GĐCT gửi, chỉ trợ lý được chỉ định duyệt hoặc trả lại kèm lý do và có thể công bố sau duyệt. Cấm tự duyệt. Lớp liên CTĐT giữ nguyên cho trợ lý xử lý riêng.
- [x] Mở rộng `webapp/api/plans.py`, `webapp/domain/roles.py`, `webapp/api/authz.py`, `frontend/src/constants/roles.js` và `SavedSchedulesPage.jsx`. Luồng thí điểm là Nháp → Gửi duyệt → Đã duyệt → Công bố. Trả lại tạo vòng sửa có lịch sử.
- [x] Tạo `test/backend/test_plan_workflow.py`. Kiểm tra sai vai trò, dữ liệu đổi sau duyệt và hai người công bố cùng lúc. Người xem luôn thấy bản công bố gần nhất cho đến khi bản mới được xác nhận.

### T12 — Giảm thời gian chờ

- [x] Đo thời gian giải và thời gian phản hồi của người B khi A đang giải trên cùng dữ liệu trước và sau T08. Chạy lặp lại, ghi số mẫu, trung vị và p95.
- [–] Không kích hoạt theo số đo bên dưới. Nếu người dùng vẫn bị chặn lâu, thử tách tác vụ trong `webapp/api/solve.py` và `webapp/domain/solve_jobs.py`. Trả jobId, kiểm tra quyền khi xem tiến độ, hỗ trợ hủy và bỏ kết quả quá hạn. Kết nối `frontend/src/presentation/SolverProgress.jsx`.
- [x] Tạo `test/backend/test_solve_jobs.py` để kiểm tra B đọc khi A đang giải. Nếu triển khai hàng đợi, kiểm tra hủy, timeout, restart và dữ liệu thay đổi giữa lúc chạy. Chỉ giữ giải pháp mới khi giảm thời gian chờ mà không làm sai kết quả hoặc tăng lỗi ghi.

## 9. Các quyết định cần chốt đúng lúc

| Trước khi làm | Câu hỏi | Mặc định tạm thời để tiếp tục |
|---|---|---|
| T05 | Lớp có giờ từ Excel nhưng thiếu GV có giữ chỗ không? | Giữ nguyên dữ liệu nguồn, nêu rõ buổi bị rơi khỏi bản xem trước. Chưa tự tính chiếm phòng hoặc biến thành lịch chốt |
| T06 | Lỗi nào cho phép ghi đè bằng lý do? | Giữ quy tắc hiện tại của từng chế độ, ghi rõ khác biệt. Chưa nới điều kiện áp dụng |
| T07 | Cần lưu bao lâu và bao nhiêu phương án? | Không tự xóa lịch sử. Đo dung lượng trên bộ FATE trước khi đề xuất giới hạn |
| T09 | Ai được mở phương án của người khác? | Riêng tư mặc định, chủ sở hữu chủ động chia sẻ cho trợ lý được chỉ định trong phạm vi cho phép |
| T11 | Có cần duyệt và công bố riêng không? | Đã xác nhận quy trình thí điểm tại T11. Giữ nguyên 5 vai trò |

## 10. Nhật ký thực hiện

Cập nhật một dòng sau mỗi đầu việc. Nếu phải dừng giữa chừng, ghi lệnh tái hiện và bước tiếp theo để hôm sau có thể tiếp tục ngay.

| Ngày | Mã việc | Commit | Bằng chứng kiểm thử | Vướng mắc | Bước tiếp |
|---|---|---|---|---|---|
| 24/12/2026 | Lập kế hoạch | — | Kết quả khảo sát ở mục 2 | Chưa kiểm tra môi trường triển khai | T01 — ghi hiện trạng và phục hồi thử |
| 24/12/2026 | T01 đang chạy | d6fcf44 | Đã phục hồi SQLite sang DB trống, integrity_check OK, dump trùng toàn bộ. 293 buổi, 171 GV, 250 lịch, 4 mục metadata | Bản git archive cần tạo hai JSON từ file mẫu như README | Đối chiếu test sạch và test cục bộ |
| 24/12/2026 | T01 | 6593fc6 | Bản sạch 176 backend, 171/174 frontend rồi 33/33 ở hai file timeout khi chạy lại với 2 worker. Bản cục bộ 176 + 178 qua. Cả hai build được, cảnh báo chunk >500 kB | Chỉ xác minh local. Dockerfile dùng gunicorn 1 worker, 4 luồng. Chưa đối chiếu máy chủ triển khai | T02 |
| 24/12/2026 | T02 | 469ed2c | 8 ca mới thất bại trước sửa. Sau sửa 185/185 backend qua, gồm 9 ca ghi lỗi, thử lại, nạp lại mốc, danh sách GV và JSON | Dùng bản sao phục hồi RAM dưới khóa một tiến trình để giữ các tham chiếu hiện có. Dữ liệu và mốc ghi trong cùng giao dịch SQL. Chưa thử MySQL | T03 |
| 24/12/2026 | T03 | 987a2cd | Thiếu importId tái hiện ở API và UI. Sau sửa 14/14 backend liên quan và 19/19 frontend qua, hai tài khoản, hai lượt cùng chủ, sai loại, hết hạn, thử lại, tải lỗi và gộp | Lưu tối đa 12 lượt trong RAM, hạn 15 phút. Thay đổi dữ liệu hoặc restart yêu cầu xem trước lại. Triển khai UI và API cùng đợt | T04 |
| 24/12/2026 | T04 | aa6b2de | 4 ca UI mới thất bại trước sửa, 12/12 test tập trung qua sau sửa. Kiểm tra khóa thao tác, rời lịch, bản nháp và hai loại 409 | Kiểm tra React bằng jsdom. Tách riêng các đoạn sửa trước M1 ở SchedulePage.jsx | Rà soát và kiểm thử toàn M1 |
| 24/12/2026 | Nghiệm thu M1 | aa6b2de | Bản commit sạch qua 190 backend và 179 frontend. Bản có thay đổi cục bộ qua 190 backend và 183 frontend. Build cả hai thành công | Vite cảnh báo chunk lớn hơn 500 kB. Chưa thử máy chủ thật hoặc MySQL | Dừng tại M1 |

### Biên bản bàn giao M1

- Nhánh cục bộ `codex/vju-m1-data-safety`, gốc `d6fcf44`. Không push. Giữ ngoài commit 8 file đang sửa trước M1 (124 dòng thêm, 33 dòng xóa) và test Problem Inbox chưa theo dõi. Đã kiểm tra riêng mã commit để tránh phụ thuộc vào chúng.
- Kiểm thử bản sạch dùng hai file cấu hình mẫu của repo, SQLite biệt lập, Flask chạy cục bộ và frontend đã build. Hai phiên Edge đăng nhập bằng hai tài khoản trợ lý thử, cùng xem trước file FATE 290 buổi dưới hai tên khác nhau. Phiên A thay thế thành công (200). Phiên B bị chặn (409) và thấy yêu cầu xem trước lại. Tiến trình Python mới đọc đúng nguồn A và đủ 290 buổi ở cả dữ liệu lẫn mốc hoàn tác. Test API riêng dùng hai file có nội dung khác nhau.
- Lần chạy cuối dùng `py -m pytest test/backend -q --tb=short`, `npm --prefix frontend test -- --maxWorkers=4` và `npm --prefix frontend run build`. Thời gian bản đang làm lần lượt 37,64 giây, 33,96 giây và 0,57 giây. Rà soát độc lập diff M1 không phát hiện thêm lỗi nghiêm trọng.
- Bản sao SQLite trước M1 đặt tại `%LOCALAPPDATA%/VJU-M1-d6fcf44/backup.db`, bản phục hồi thử là `restore.db` cùng thư mục. Có dữ liệu nội bộ, không đưa vào Git. Muốn khôi phục, dừng ghi, sao lưu bản hiện tại, phục hồi bản sao sang đường dẫn mới rồi đối chiếu trước khi chuyển kết nối.
- Khi cập nhật cần thay frontend và backend cùng đợt. Các lượt nhập cũ phải xem trước lại. Chạy một worker và phân công một người điều phối xếp lịch. M1 cô lập lượt nhập, bản nháp xếp lịch vẫn dùng chung đến M3. Nếu quay lui, dùng cặp frontend/backend tại `d6fcf44` trên bản sao DB đã kiểm tra. M1 không đổi schema.

### Nhật ký M2

| Ngày | Mã việc | Mốc Git | Bằng chứng và quyết định | Tiếp theo |
|---|---|---|---|---|
| 24/12/2026 | T05 bắt đầu | 7917a17 | Nhánh `codex/vju-m2-readiness`. Đã lưu riêng diff 8 file có sẵn và test Problem Inbox chưa theo dõi. Tách quy tắc tự động khỏi điều kiện bắt buộc ở bước xếp thỉnh giảng. | Kiểm tra trước khi xếp |
| 24/12/2026 | T05 | 39ba5e8 | 3 test API/domain và 20 test UI liên quan qua. Hai cách xếp đều kiểm tra trước. Đếm theo ID buổi, giữ giờ cũ hợp lệ, chặn sai quyền. Đã sửa test kéo thả chờ React hoàn tất hiệu ứng. | T06, sau đó kiểm tra hành trình bằng trình duyệt |
| 24/12/2026 | T06 kiểm chứng FATE | Sau 39ba5e8 | Đã so sánh từng ID và giờ gốc của 79 buổi mất giờ. Tự động báo 145 buổi thiếu đầu vào và 162 buổi chờ sau giải. Không thay dữ liệu học phần. | Kiểm tra bản sạch và trình duyệt |
| 24/12/2026 | T06 | da4cdfd | Test so sánh trước/sau của ba thao tác giải và các test giao diện đã qua. Edge mở đúng lớp, quay lại tự kiểm tra, giữ bộ lọc CT, xem danh sách 79 buổi và chặn lưu. | Nghiệm thu toàn M2 |
| 24/12/2026 | Rà soát M2 | 1f9db73 | 3 ca mới đã tái hiện lỗi rồi qua sau khi sửa. Kiểm tra cả giờ và cơ sở của thành viên học chung do đơn vị khác điều phối, không cộng thành viên này vào số buổi phải xếp. So sánh khi chạy lại dùng bản xem trước đang hiển thị. Buổi vừa được xếp mới vừa thay GV có mặt ở cả hai danh sách. | Chạy lại toàn bộ test và build |
| 24/12/2026 | Nghiệm thu M2 | 1f9db73 | Bản sạch qua 200/200 backend, 186/186 frontend và build. Frontend trong workspace qua 190/190 và build. Kiểm thử Edge với cả hồ sơ lớp và giảng viên. | Dừng tại M2 |

### Đối chiếu FATE ở M2

Thử trên SQLite riêng, không tạo giờ giả. So sánh theo ID buổi trong cùng lần nhập file, trước và sau mỗi lần chạy. Số liệu trong bảng so sánh áp dụng cho phạm vi solver, độc lập với tìm kiếm trên màn hình. Phép so này chỉ giữ theo kết quả đang xem, chưa phải lịch sử phiên bản.

| Kiểm tra | Kết quả |
|---|---|
| Trước khi xếp từng bước | 100 buổi cần kiểm tra, gồm 86 buổi chặn bước thỉnh giảng và 14 cảnh báo cơ hữu |
| Trước khi xếp tự động | 145/290 buổi thiếu đầu vào, gồm 90 thiếu GV và 55 thiếu giờ xác nhận |
| Sau xếp tự động | 207 → 128 buổi có giờ. 128 giữ nguyên, 0 xếp mới, 79 mất giờ. 128 + 162 chờ = 290 |
| 79 buổi mất giờ | 62 thiếu GV và 17 vướng ràng buộc. Chênh lệch so với mốc cũ bằng 0. Mỗi ID mất giờ có đúng giờ gốc và giờ mới trống |
| 83 buổi chưa có giờ từ đầu | 28 thiếu GV và 55 thiếu giờ xác nhận |
| Xung đột | GV 8 → 0, sinh viên 22 → 0, vượt phòng 0 → 0, dạy khác cơ sở trong ngày 1 → 0. Solver trả OPTIMAL nhưng còn 162 chờ nên chưa thể lưu phương án tự động |
| Dữ liệu nguồn | So sánh toàn bộ dữ liệu học phần trước/sau bằng nhau. Giữ chính sách lưu và chốt hiện hành. Không tự nới ràng buộc |

17 buổi mang mã `CONSTRAINTS` chỉ xác định được sau khi giải. Đây là lý do tổng quát của solver, chưa xác định ràng buộc cụ thể cho từng trường hợp. Không cộng 17 vào số thiếu thông tin trước khi chạy.

### Biên bản bàn giao M2

- Mốc gốc `7917a17`. Các commit chức năng nằm trên nhánh cục bộ `codex/vju-m2-readiness`. Chưa push, chưa triển khai máy chủ. Đã kiểm tra lại từng dòng thêm/xóa của 8 file sửa trước M2 và nội dung file test chưa theo dõi. Các phần này được giữ ngoài commit.
- Kiểm tra trên bản tách từ Git với hai cấu hình mẫu và SQLite biệt lập. Lệnh chạy là `py -m pytest test/backend -q --tb=short`, `npm --prefix frontend test -- --maxWorkers=4`, `npm --prefix frontend run build`. Frontend trong workspace chạy với 3 worker. Build còn cảnh báo chunk trên 500 kB.
- Edge trên máy cục bộ đã xác nhận mở “Xếp từng bước”, thấy 86 buổi chặn, chuyển sang “Xếp lịch tự động”, thấy 145 buổi cần kiểm tra, mở hồ sơ, quay lại tự kiểm tra với từ khóa CT, chạy thử, mở đủ 79 dòng mất giờ và nút lưu bị khóa. Bản tự động chỉ để xem khi dùng giờ sinh trong chế độ kiểm thử. Quyền và chính sách lưu từng bước giữ nguyên như M1.
- Giới hạn còn lại là bản nháp dùng chung, chưa tách phiên bản theo tài khoản và chưa xác minh trên MySQL/Azure. M2 không thay schema. Nếu cần quay lui, dùng cả giao diện và backend tại `7917a17` sau khi sao lưu dữ liệu. Không dùng riêng giao diện M2 với API cũ vì thiếu endpoint kiểm tra đầu vào.

## Nhật ký M3 · 24/12/2026

- T07 · Thêm hai bảng và schemaVersion 1. SQLite và MySQL 8.0.44 tạm đều qua 2/2 test nâng cấp lặp lại, mở lại phương án, đổi dataset, giữ khóa số và tranh ghi. Phiên nhập dùng chung phiên bản DB.

- T08a · ContextVar cô lập đồ thị dữ liệu của cả ba đường giải, kể cả khi có ngoại lệ. Qua 6 test cô lập và tự động. Bộ backend sau T07 qua 202/202.

- T08b · Chọn bản qua X-Plan-Id và X-Plan-Version. Đã thử hai trợ lý, GĐCT khác chương trình, nhóm dùng chung, sai phiên bản giai đoạn 2, ghi trong lúc giải và ghi từ tiến trình khác. CAS chặn ghi cũ nhưng cache chưa tự đồng bộ, giữ một worker. Test phạm vi cũ được chuyển sang chạy thật giai đoạn 1 và đã qua khi chạy lại.

- T08c · Chỉ lưu ID và phiên bản trong sessionStorage theo tài khoản. Test PlanIsolation qua, kiểm tra hai kho tab và F5. Đổi phạm vi hoặc về lịch chính thức tách khỏi bản đang chọn. Đang chạy lại toàn bộ test.

- T09 · Đã thay trang tạm, có danh sách, xem chi tiết, so sánh, tạo bản sao, chia sẻ đích danh và áp dụng kèm người ghi. Qua 40 test backend liên quan và 2 test giao diện mới. Sau T08, bộ đầy đủ qua 208 backend và 191 frontend trong workspace. Đang kiểm tra bản dựng sạch và dữ liệu FATE.

- Kiểm chứng T09 · Bổ sung khôi phục giờ tương thích khi nền đã đổi trong cùng dataset. Không ghép ID qua lần thay file. Sửa phản hồi GET đến muộn chọn nhầm bản sau khi tạo bản sao và giữ phạm vi khi kéo thả lần đầu. Edge trên FATE 290 buổi đã qua F5, mở bản sao, so sánh 0 chênh lệch. Payload SQLite 487.068 byte mỗi bản trong lần đo, chưa đặt ngưỡng tự xóa. MySQL tạm qua giải, khởi động lại, áp dụng, từ chối lần hai, khởi động lại và đọc nhật ký.

- Chốt M3 · Nhánh `codex/vju-m3-plans` từ `c0069b1`. Các mốc `fc6b48a`, `e82cf19`, `0cfcd4e`, `5ded9ee`, `3f65ebc`, `d05bf9f`. Không đẩy GitHub.
- Bản sạch `d05bf9f` qua 213/213 backend, 188/188 frontend và build. Vite còn cảnh báo gói JS 654,73 kB. Sau khi đổi test nâng cấp sang bảng system_metadata thật, nhóm phiên bản và cô lập qua 8/8 trên SQLite, nhóm phiên bản qua 2/2 trên MySQL tạm. Đã dừng MySQL tạm. Không chạy trên DB triển khai.
- Giới hạn vận hành · Một instance, một worker. Bản cũ khác dataset chỉ để xem. Trong cùng dataset chỉ khôi phục giờ tương thích với GV, thời lượng và chốt hiện tại. Kiểm tra xung đột trên lưới ghép, không chặn vì lỗi chỉ nằm ngoài phạm vi. M4 còn diễn tập nâng cấp và quay lui trên bản sao DB đích.

## Nhật ký M4 · 24/12/2026

- T10 đang chạy trên nhánh `codex/vju-m4-acceptance`, bản Git sạch `01a54a1`. Cấu hình từ file mẫu, DB thử riêng. Backend 213/213 trong 107,90 giây. Build qua, JS 654,73 kB. Vitest mặc định chạy đồng thời với backend đạt 181/188, cả 7 ca lỗi đều quá 5 giây. Đang kiểm tra lại riêng.

- E05/E08 · Hai test hồi quy đỏ trước sửa, 2/2 xanh sau sửa. Khởi tạo bằng tay nay đặt mốc trống trong cùng giao dịch. SQL lấy cờ khóa từ chot. Vitest mặc định chạy riêng vẫn có 11 timeout nên giới hạn bốn worker jsdom, không tăng timeout.
- E09 · Đã sao lưu DB SQLite hiện có bằng chế độ đọc, thử phục hồi bản sao ở DB riêng. Phát hiện bản cũ có 250 chốt trong raw_state nhưng cột schedules.is_locked toàn 0. Đang kiểm tra nâng cấp trên bản sao, chưa cho phép triển khai thật.

- E01–E08 đã qua với hồ sơ Edge biệt lập trên SQLite và MySQL 8.0.44 tạm. E06 chặn cả kết quả giải và lần áp dụng cũ sau khi B đổi giờ. E05 cố ý gây lỗi ghi, khởi động tiến trình mới kiểm tra mốc. Vitest 188/188 với bốn worker và build qua.
- E09 · Schema v2 chỉ bổ sung cờ chốt thiếu khi ID và giờ cùng khớp. Test nâng cấp đỏ trước sửa, sau sửa 3/3 ca hồi quy qua. Trên bản sao SQLite chỉ 250 cờ thay đổi, 9 bảng cũ giữ nguyên các trường khác và thêm hai bảng phiên bản. Phục hồi bản v2 19,45 ms, bản cũ 28,31 ms, đối chiếu đủ dữ liệu. Không sửa DB gốc.

- T10 · Chốt thử cục bộ bản `89622df`. Backend 216/216, frontend 188/188, build thành công. Chạy lại E01–E08 trên hai DB gồm kéo thả thật trong Edge. MySQL phục hồi bản cũ 511,89 ms, bản có 5 phương án 866,17 ms, DB tài khoản đi kèm 6,34 ms. Đã đối chiếu toàn bộ bảng và mở lại 5 payload. [Biên bản](BIEN-BAN-KIEM-THU-VJU.md) ghi đầy đủ giới hạn, sao lưu và quay lui. Chỉ đạt môi trường thử cục bộ, chưa mở cho người dùng thật.

- Đối chiếu T10 sau rà soát · Chạy bổ sung trình duyệt thứ hai Cốc Cốc 156 trên SQLite, E01–E08 qua. Hai trình duyệt cùng dùng Chromium. MySQL tạm đã dừng, không thay đổi DB thật.

## Nhật ký M5 · 24/12/2026

- T12 · Nhánh `codex/vju-m5-workflow` từ `0e14072`. So `fc6b48a` (trước T08) và M4 trên cùng FATE 290 buổi, SQLite mới, hai tài khoản Flask, một lượt làm nóng rồi 20 lượt đo mỗi bản. B đọc /api/data khi A vào solver tự động. Trước T08 B trả xong trước A 0/20, sau T08 20/20. 128 buổi được xếp, mã kiểm tra ID, giờ và GV giống nhau. Số đo chi tiết bên dưới.
- T11 · Tài liệu nghiệp vụ chưa nêu quy tắc duyệt. Đã chốt quyền với người dùng cho bản thử cục bộ.

### T12 · Thời gian xử lý trên máy thử

Chạy riêng từng bản bằng `py test/acceptance/m5_latency.py <thư-mục-bản-Git-sạch> <file-FATE>` sau khi chép cấu hình mẫu. Dùng perf_counter, bỏ lượt làm nóng. p95 là mẫu thứ 19 sau sắp tăng dần, đơn vị ms. Đo trọn yêu cầu Flask trong tiến trình, chưa tính mạng hay render giao diện.

| Phiên bản | A giải trung vị / p95 | B đọc khi rảnh | B đọc khi A giải | B xong trước A |
|---|---:|---:|---:|---:|
| fc6b48a | 159,03 / 187,81 | 38,88 / 50,34 | 173,16 / 238,46 | 0/20 |
| 0e14072 | 348,35 / 405,62 | 45,45 / 99,08 | 154,35 / 216,61 | 20/20 |

- Cả 40 lượt đều thành công, khớp 128 buổi, giờ và GV. A chậm hơn sau khi thêm lưu nháp và cô lập dữ liệu. B vẫn chịu chi phí khi A đang giải nhưng không phải chờ giải xong. Chưa có bằng chứng cần hàng đợi cho mẫu này. Giữ đường đồng bộ, chưa thêm jobId, hủy hay timeout tác vụ nền. Đo lại với tải thực tế nếu có phản hồi chậm.
- Test giữ solver tại điểm vào và yêu cầu B đọc lịch chính thức thất bại do TimeoutError trước T08, qua trên M4. Test cô lập hiện có kiểm tra B ghi khiến kết quả A hết hiệu lực.

### T11 · Bàn giao có kiểm soát

- Người dùng chọn GĐCT gửi và một trợ lý đích danh duyệt, trả lại hoặc công bố. Cấm tự duyệt, giữ nguyên lớp liên CTĐT. Đã thay quyền áp dụng trực tiếp qua liên kết chia sẻ M3 bằng quyền chỉ đọc.
- Test đầu trả 403 vì chưa có submit. Sau khi bổ sung kiểm tra vai trò, phiên bản, lịch sử trả lại và giao dịch công bố, 4 ca tập trung qua, gồm tranh công bố, DB lỗi và lớp dùng chung. Đang làm giao diện và chạy lại toàn bộ.

- Đã chạy E01–E08 và T11 trên Edge với SQLite và MySQL 8 riêng. GĐCT gửi, trợ lý trả lại, GĐCT sửa rồi gửi lại, trợ lý duyệt và công bố. Kiểm tra người xem mở đúng lịch và xuất Excel. Lỗi DB trong E05 do test chủ động mô phỏng.
- Review phát hiện xuất Excel trả 400 khi bộ nhớ không có dữ liệu làm việc dù bản công bố vẫn còn. Đã tái hiện bằng test và tách điều kiện xuất của người xem khỏi dữ liệu làm việc.
- Sau sửa, 5/5 test luồng duyệt qua. Hai phiên của cùng trợ lý công bố đồng thời nhận 200 và 409, có đúng một sự kiện công bố. Tài khoản khác bị từ chối. Ghi DB thất bại giữ nguyên bản duyệt. Dữ liệu nền đổi khiến phương án cũ bị từ chối.
- Frontend trên bản Git tách khỏi sửa đổi có sẵn qua 189/189 test, build thành công, Vite cảnh báo chunk trên 500 kB. Sau sửa, backend qua 222/222 test trên bản sạch. Chạy lại E01–E08 và T11 trên SQLite và MySQL 8 đều qua. Đã dừng máy chủ MySQL thử nghiệm.
- Phạm vi thí điểm gồm một worker. Công bố cập nhật toàn bộ lịch cho người xem. Trước lần đầu người xem thấy thông báo chưa có lịch. Xem [hướng dẫn triển khai và quay lui](HUONG_DAN_DEPLOY_RENDER.md) trước khi đưa lên môi trường dùng chung.

<a id="m6"></a>

## M6 — Ổn định nghiệp vụ sau nghiệm thu M1–M5

Bắt đầu ngày 24/12/2026 từ `9037423` trên nhánh `codex/vju-m6-stability`. Ước lượng 7,5–12,5 ngày cho một người. Giữ một worker và quyền duyệt đã chốt ở T11. Chạy bằng DB riêng, giữ nguyên thay đổi cá nhân, chỉ commit cục bộ.

| Xong | Mục | Ưu tiên | Ngày | Điều kiện nghiệm thu |
|---|---|---|---|---|
| [x] | T13 · Tài khoản giảng viên | P1 | 2–3 | ID 0 dùng được. Thay bộ dữ liệu không trao quyền cho tài khoản cũ |
| [x] | T14 · Kiểm tra phương án | P1 | 1–2 | Chặn phương án dở dang khi áp dụng, gửi, duyệt và công bố |
| [x] | T15 · Đồng bộ lịch và file | P2 | 1 | Chuyển về lấy đúng lịch mới nhất, xuất từ đúng phiên bản |
| [x] | T16 · Kéo thả | P2 | 0,5 | Phải áp dụng hoặc hủy thay đổi trước khi chuyển về |
| [x] | T17 · Nhiều CTĐT | P2 | 2–4 | Hai phương án độc lập công bố nối tiếp được, xung đột vẫn bị chặn |
| [x] | T18 · Nghiệm thu | P1 | 1–2 | Chạy hồi quy, build, trình duyệt, kiểm tra phục hồi và phạm vi commit |

### Các bước và ca kiểm tra

1. **T13** · Nâng cấp bảng users SQLite có thể chạy lặp lại. Gắn tài khoản với cặp mã bộ dữ liệu và mã GV, kiểm tra loại cơ hữu ở server. Tài khoản cũ không có bằng chứng liên kết hoặc đã thay học kỳ phải được trợ lý xác nhận lại. Kiểm tra cả khai giờ, sinh giờ, cập nhật tài khoản và giao diện chọn mã 0.
2. **T14** · Dùng chung bước kiểm tra lịch sau ghép trong schedule và plans. Kiểm tra buổi chờ, GV tạm, trạng thái giai đoạn và phạm vi. Giữ khả năng lưu nháp. Thử 1/2 buổi sau bước thỉnh giảng, lịch đủ, lớp ngoài phạm vi và kiểm thử giả lập.
3. **T15** · Sửa AppDataContext, api và đường tải Excel. Tải lại dữ liệu khi về lịch chính thức, giữ nháp nếu lỗi, từ chối phản hồi muộn. Đối chiếu phiên bản cả khi người xem tải lịch công bố. Thử A mở nháp, B đổi dữ liệu, A về lịch, kiểm tra lỗi tải và xuất từ tab cũ.
4. **T16** · Kiểm tra nút về lịch trong SchedulePage và mọi đường chuyển khi pendingMove tồn tại. Thử kéo lần thứ hai trên nháp, hủy hoặc xác nhận rồi mới cho chuyển.
5. **T17** · Chỉ ghép khi chứng minh được các lần thay đổi trung gian là công bố độc lập trong cùng bộ dữ liệu. Giữ nguyên lịch ngoài phạm vi, kiểm tra lại lớp chung, khóa, GV, sinh viên và phòng trước khi ghi trong giao dịch. Nếu không đủ bằng chứng, tiếp tục trả 409. Kiểm tra hai CTĐT, sửa dữ liệu nền, trùng tài nguyên và công bố lặp.
6. **T18** · Chạy pytest backend, Vitest frontend, build và E01–E08 cùng T11 trên bản tách riêng. Kiểm tra cả mã nguồn đã chọn commit và workspace hiện tại. Khi quay lui, dừng ghi, khôi phục đồng thời hai DB và cặp frontend/backend tương thích. Không mở lại quyền GV cho đến khi kiểm tra liên kết.

### Nhật ký M6

- T13 · Hai ca mới ban đầu lỗi vì chấp nhận GV thỉnh giảng và thiếu cột liên kết. Sau nâng cấp giao dịch SQLite, 11/11 ca tài khoản, DB và liên kết qua. Dùng khóa ghép datasetId + teacherId, cho phép 0, không suy đoán danh tính giữa học kỳ. Trợ lý mở Quản lý tài khoản, chọn lại GV cơ hữu khi thấy Cần liên kết lại.
- T14 · Ca xếp 1/2 buổi từng cho áp dụng HTTP 200, nay chặn 409 và giữ nháp. 18/18 ca kiểm tra phạm vi, so sánh, duyệt và áp dụng qua. Kiểm tra theo buổi thuộc trách nhiệm thực tế, CTĐT chỉ có thỉnh giảng đã xếp đủ vẫn gửi được. Lớp liên CTĐT giữ nguyên theo T11.
- T15 · Hai test frontend và test xuất từ tab cũ thất bại trước sửa. 7/7 frontend, 7/7 backend liên quan đã qua. Về lịch chính thức chỉ bỏ chọn nháp sau khi tải thành công. File tải qua giao diện gửi phiên bản nền hoặc mã bản công bố, lệch thì trả 409. Hồi quy backend sau T14 qua 226/226.
- T16 · Nút về lịch vẫn bật khi kéo trên nháp trước sửa. Đã chặn nút và đổi phạm vi trong lúc chờ, 10/10 ca ScheduleMove, ScheduleToolbar và OfficialRefresh qua.
- T17 · Trước sửa 3/5 ca backend và 1/3 ca giao diện lỗi. Sau sửa 12/12 backend và 3/3 frontend qua. Nhật ký schedule_publications cùng giao dịch lưu mã chương trình và phiên bản. Chỉ cho duyệt hoặc công bố tiếp khi mọi phiên bản xen giữa đều đến từ CTĐT khác. Chạy lại kiểm tra toàn lịch theo phạm vi, chặn trùng GV, cùng CTĐT, ghi tay, thiếu lịch sử và gửi lặp. Không tự ghép nháp cũ.
T18 · Bổ sung nghiệm thu trình duyệt cho chuyển về lịch, hủy lần kéo thứ hai, tài khoản sau thay học kỳ, chặn lịch dở và hai CTĐT công bố nối tiếp. Lần chạy MySQL đầu qua T15–T16, E05 so với tên GV sau chỉnh sửa thay vì tên ở mốc lưu. Đã sửa kỳ vọng để đối chiếu đầy đủ với mốc lưu trước khi đổi tên. Bổ sung test và thông báo hướng dẫn ghép cơ hữu sau bước thỉnh giảng.
- T18 · Bản Git tách riêng chạy `py -m pytest test/backend -q --tb=short` qua 231/231. Các ca E01–E08, T11, T13–T17 trên Edge với SQLite và MySQL 8 đều thoát mã 0. E05 mô phỏng lỗi ghi, mở lại trong tiến trình khác và hoàn tác đúng mốc. Đã tắt MySQL thử. FATE vẫn xếp 128/290, còn 162 buổi chờ. Review tĩnh toàn nhánh không ghi nhận lỗi nghiêm trọng bổ sung.
- T18 · Build sạch và workspace đều qua, còn cảnh báo chunk trên 500 kB. Chạy song song gặp một timeout 5 giây ở ScheduleMove. Lần tách riêng ca này qua nhưng test nút công bố kiểm tra trước lúc tải xong chi tiết. Đã dùng waitFor để chờ nút bật mà không thay điều kiện giao diện hay tăng timeout.
- T18 · Chạy lại tuần tự `npm --prefix frontend test -- --maxWorkers=3` qua 194/194 trên bản sạch và 198/198 ở workspace. Các file backend và test backend trùng khớp giữa hai bản. Đối chiếu diff còn lại khớp các thay đổi ban đầu. Đã cập nhật hướng dẫn triển khai, chỉ nghiệm thu cục bộ.
