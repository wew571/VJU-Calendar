# Biên bản M4 · VJU Calendar · 24/12/2026

**Phạm vi nghiệm thu** — bản ứng viên cục bộ, một tiến trình Flask đa luồng. Chưa chạy trên DB đích hay cấp quyền truy cập cho người dùng thật. [Kế hoạch T10](KE-HOACH-TIEP-QUAN-VJU-CALENDAR.md#7-m4--nghiệm-thu-và-triển-khai-thử).

## Bản chạy và cách lặp lại

- Nhánh `codex/vju-m4-acceptance`, gốc M3 `01a54a1`, mã ứng dụng và cấu hình kiểm thử `89622df`. Dùng bản xuất Git sạch, hai JSON từ file mẫu, Python 3.12.10, Node 24.18.0, Edge 159.0.4402.72. Build Vite tạo `index-CaTQVXnS.js` và `index-CgOo0rYg.css`.
- SQLite biệt lập và MySQL 8.0.44 tạm trên loopback, driver mysql-connector-python. Tài khoản vẫn ở SQLite. Tắt bản sao JSON, dùng khóa phiên mới. Sáu hồ sơ Edge độc lập gồm hai trợ lý và bốn vai trò khác. Mỗi hồ sơ đăng nhập qua giao diện. Dùng HTTP kèm cookie và CSRF của từng hồ sơ để kiểm tra dữ liệu, lỗi và quyền. Luồng kéo thả và tải lưới có thao tác trên giao diện.
- Dùng đúng file FATE HK1 2026–2027 bản 2 và mẫu giả lập 3 buổi thuộc hai chương trình. Chỉ ghi số đếm và kết quả đối chiếu. Các bản DB, file Excel và log thô nằm ngoài Git.
- Chạy lại [T01](KE-HOACH-TIEP-QUAN-VJU-CALENDAR.md#3-cách-bắt-đầu-và-kiểm-tra-từng-đầu-việc) trong phiên PowerShell riêng. Cần Playwright Python, Edge và mysql-connector-python cho ca MySQL. Sau khi build frontend, chạy [bộ nghiệm thu](../test/acceptance/m4.py) từ gốc repo. Tham số cổng chỉ dùng với MySQL tạm riêng, chỉ lắng nghe loopback và có tài khoản root thử không mật khẩu. Mỗi lần chạy sinh DB mới và in vị trí để kiểm tra. Giữ các bản sao ở vùng hạn chế truy cập.

```powershell
$file = "FATE.TKB.HK1 2026-2027-2.xlsx"
py test/acceptance/m4.py $file
py test/acceptance/m4.py $file --mysql-port 39418
py test/acceptance/m4.py $file --chromium-path "C:\Program Files\CocCoc\Browser\Application\browser.exe"
```

## T01 và các lỗi đã sửa

| Kiểm tra | Kết quả |
|---|---|
| Backend | 213/213 trước sửa, 216/216 sau sửa trong 84,28 giây |
| Frontend | Lúc đầu 181/188 khi chạy song song backend, 177/188 khi chạy riêng. Tất cả lỗi là timeout 5 giây. Giới hạn Vitest ở 4 worker jsdom, giữ nguyên timeout, lệnh mặc định qua 188/188 trong 61,53 giây |
| Build | Qua trong 1,09 giây theo Vite. JS 654,73 kB, còn cảnh báo vượt 500 kB |
| Ghi lỗi | E05 cố ý gây một RuntimeError ở lệnh ghi bảng schedules. Mỗi lần trả 500 PERSIST_FAILED như dự kiến. Không thấy lỗi JavaScript chưa xử lý. Các lần khởi động kiểm tra bằng tiến trình riêng có cảnh báo khóa phiên tạm thời |
| Mốc và chốt | [Ba test hồi quy](../test/backend/test_m4_recovery.py) thất bại trước sửa và qua sau sửa. Khởi tạo dữ liệu trống phải thay cả mốc cũ. Ghi SQL lấy chốt từ `chot`. Migration v2 chỉ bật cờ khóa khi có chốt thật, ID lịch cùng thứ và tiết khớp, không chỉnh dòng lệch giờ |

## E01–E08 · Kết quả đạt trên cả hai DB

Bảng dưới ghi hai lượt Edge. Thời gian từng đoạn theo đồng hồ thực, tính bằng giây. E02 gồm tạo và đăng nhập thêm bốn hồ sơ. E06 có điểm dừng chủ động trong solver để kiểm tra thứ tự hai lượt ghi. Đây là số đo một lần chạy, chưa phải đánh giá tải.

| Ca | SQLite | MySQL | Bằng chứng |
|---|---:|---:|---|
| E01 | 5,96 | 10,90 | Tải workbook lỗi của từng lượt. Gộp 290 vào 3 thành 293. Thay thế còn 290. Đọc lại khớp mã lớp, GV, thứ, tiết và nguồn mới |
| E02 | 5,82 | 6,66 | ĐPCT cập nhật giờ thỉnh giảng đúng chương trình, GV cơ hữu cập nhật hồ sơ mình. Cả hai bị chặn 403 khi sửa GV ngoài quyền |
| E03 | 0,17 | 0,18 | GĐCT đổi chương trình bị chặn 403, đổi khóa giữa hai bước bị chặn 400. Chạy đúng phạm vi xếp được hai buổi, buổi ngoài phạm vi vẫn chưa xếp |
| E04 FATE | 0,65 | 0,77 | 128/290 buổi có giờ, 162 buổi chờ đều có lý do. API chặn ghi lịch thiếu bằng 409 |
| E04 mẫu đủ | 0,11 | 0,13 | Ba buổi có giờ và áp dụng được |
| E05 | 5,33 | 4,73 | Kéo thẻ trong Lưới buổi, xác nhận ghim, kiểm tra lịch chính thức chỉ đổi sau lưu. Chốt rồi thử kéo bằng API bị chặn 409. Gây lỗi DB khi hoàn tác, đọc lại trong tiến trình mới thấy chốt và mốc đúng, thử lại thành công |
| E06 | 0,29 | 0,33 | B đổi giờ GV trong lúc A giải. Kết quả đang chạy và lần lưu nháp cũ đều trả 409 STALE_REVISION. Giờ của B được giữ |
| E07 | 0,10 | 0,13 | Người xem tải được FATE chính thức. API đọc nháp, khởi tạo lại và chạy tự động cùng trả 403 |
| E08 | 1,48 | 1,23 | Edge tải lưới lọc một CTĐT, đúng 2 mã lớp, GV, thứ, tiết và độ dài. Không có mã lớp thứ ba. Khởi tạo trống, hoàn tác vẫn trống, nhập FATE chính thức khớp 3/3 buổi theo mã, GV, thứ và tiết đầu/cuối |

**Trình duyệt thứ hai.** Cốc Cốc 156.0.8078.102 trên SQLite qua E01–E08 với sáu hồ sơ mới. Lần lượt E01 5,84 giây, E02 8,40 giây, E03 0,17 giây, E04 0,84 giây cho FATE và 0,10 giây cho mẫu đủ, E05 4,20 giây, E06 0,26 giây, E07 0,10 giây và E08 1,00 giây. Kết quả 128 buổi có giờ, 162 chờ và 3/3 buổi nhập lại khớp Edge. Cả hai trình duyệt cùng dùng Chromium. Chưa kiểm tra Firefox.

**Giới hạn E08.** Lưới là file trình bày để đọc. Chỉ dùng workbook FATE để nhập lại. FATE không lưu tài khoản, quyền, ID nội bộ, lịch sử phương án, ghim, mốc hoàn tác, chi tiết chốt hay các khung giờ rảnh. Mẫu đối chiếu dùng một GV mỗi buổi. Chưa xác nhận mọi biến thể ô ghép hoặc nhiều GV của các học kỳ khác.

## E09 · Nâng cấp, phục hồi và quay lui

Các số dưới đây đo một lần sao chép hoặc nạp lại DB cục bộ, chưa tính thời gian đối chiếu, khởi động dịch vụ và chuyển kết nối.

- **SQLite.** Mở nguồn bằng `mode=ro`, dùng `sqlite3.Connection.backup` tạo `m4before.db` trong 10,35 ms. Trên bản thử, chạy backend trước M3 `c0069b1`, rồi chạy bản mới hai lần. Trước nâng cấp có 9 bảng gồm 2 tài khoản, 9 điều phối viên, 154 học phần, 2 phòng, 171 GV, 364 bản ghi giờ rảnh, 293 buổi, 250 lịch và 4 khóa metadata. Có 0 nhóm học chung trong mẫu này. So DDL và toàn bộ dòng. Chỉ 250 cờ `is_locked` từ 0 thành 1 khớp raw_state. Giữ nguyên `extra`, `co_huu`, `raw_state`, `moc_hoan_tac`. Thêm schedule_head một dòng và schedule_plans trống. Lần chạy thứ hai giữ nguyên dữ liệu.
- Sao lưu v2 `v2post.db` trong 16,63 ms. Phục hồi sang `v2restored.db` trong 19,45 ms, kiểm tra 11 bảng, integrity_check và foreign_key_check. Mở bản sao bằng backend cũ, kiểm tra số buổi và mốc, không thử cho bản cũ ghi trên schema mới. Phục hồi riêng bản trước nâng cấp trong 28,31 ms, mở bằng backend cũ và đối chiếu trùng cả 9 bảng.
- **MySQL.** Tạo mẫu 3 buổi bằng `c0069b1`, dùng mysqldump với `--single-transaction --set-gtid-purged=OFF --no-tablespaces`, nạp vào schema mới trong 511,89 ms. Đối chiếu 8 bảng. Nâng cấp hai lần, đúng 2 cờ khóa được sửa, schemaVersion 2. Với DB sau E08 đã có 5 phương án, phục hồi sang schema trống khác trong 866,17 ms, đối chiếu toàn bộ dòng của 10 bảng, gồm cả 4 metadata. Sao lưu và phục hồi SQLite đi kèm trong 6,34 ms, so toàn bộ dump. Khởi động lại trên cặp DB phục hồi, xác nhận 6 tài khoản, 3 buổi và mốc, kiểm tra lại 10 bảng.
- Bản thử và file sao lưu của đợt này nằm dưới `%LOCALAPPDATA%\VJU-M4-01a54a1`. Chỉ dùng nội bộ. Không sử dụng DB thử làm nguồn triển khai.

## Hướng dẫn vận hành

1. Dừng ghi. Ghi lại commit của cả hai phần, loại DB thực tế, datasetId và revision. Sao lưu đồng thời lịch và tài khoản. Kiểm tra có thể đọc bản sao, không đưa vào Git.
2. Tạo DB mới để phục hồi. Kiểm tra mọi bảng và metadata như E09. Chạy backend mới trên bản sao, xác nhận schemaVersion 2, không có cờ khóa lệch với giờ chính thức. Nếu thấy sai khác ngoài dự kiến, dừng và giữ nguyên nguồn.
3. Phát hành frontend và backend cùng phiên bản, một instance và một worker. Đặt khóa phiên bền vững, kiểm tra kết nối đúng DB để phát hiện fallback SQLite. Thử E01–E09 trên môi trường đích biệt lập trước khi mở ghi. Chặn triển khai nếu có sai quyền, lẫn nháp, sai giờ, sai khóa hoặc chưa phục hồi thành công.
4. Khi quay lui, dừng ghi và chụp cả phần phát sinh. Quay về cặp ứng dụng cũ cùng DB tương ứng đã phục hồi riêng. Đối chiếu thay đổi mới và xử lý chênh lệch trước khi chuyển kết nối. Giữ nguyên bảng phương án mới để đối soát. Chạy lại E01, E05 và xác nhận lịch chính thức trước khi mở ghi.
