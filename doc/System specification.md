# ĐẶC TẢ HỆ THỐNG VJU-CALENDAR

**Hệ thống hỗ trợ xếp thời khóa biểu tự động — Trường Đại học Việt Nhật (VJU)**

| Thuộc tính | Giá trị |
|---|---|
| Tên hệ thống | VJU-Calendar |
| Phiên bản tài liệu | 2.5 |
| Ngày cập nhật | 11/12/2026 |
| Bản chất tài liệu | Đặc tả yêu cầu và thiết kế, đồng bộ 100% với bản tích hợp hoàn chỉnh Sprint 4 |

> Các mục `FR` và `NFR` mô tả yêu cầu; mục 7 nêu cách nghiệm thu. Phụ lục A ghi các giới hạn đã xác định qua đối chiếu mã nguồn, không thay thế kết quả nghiệm thu.

## 1. Giới thiệu

### 1.1. Mục đích tài liệu

Mô tả yêu cầu chức năng, yêu cầu phi chức năng, ràng buộc nghiệp vụ và lý do chọn thiết kế của VJU-Calendar. Tài liệu dùng để tiếp nhận dự án, đối chiếu với bản triển khai hiện tại và xác định tiêu chí nghiệm thu.

### 1.2. Phạm vi hệ thống

VJU-Calendar là công cụ phần mềm hỗ trợ Phòng Đào tạo và giáo vụ khoa xây dựng thời khóa biểu (TKB) học kỳ, với các năng lực cần có:

- Tự động xếp lịch bằng bộ giải ràng buộc, theo chiến lược hai giai đoạn: xếp lớp giảng viên thỉnh giảng trước, ghép lớp giảng viên cơ hữu sau.
- Hỗ trợ điều chỉnh bán tự động: kéo-thả, ghim, chốt lịch; cảnh báo xung đột tức thời.
- Trao đổi dữ liệu với file Excel kế hoạch giảng dạy (nhập có kiểm tra, xuất hoàn chỉnh).

Ngoài phạm vi bản hiện tại: kết nối OAuth/SSO hoặc SMTP trực tiếp với hệ thống CNTT của trường, đối chiếu lịch/phòng giữa các khoa trên toàn trường, gán phòng vật lý theo tên, tính số lớp cần mở theo sức chứa từng phòng, quản lý đăng ký môn của sinh viên, xếp lịch thi và tích hợp hệ thống quản lý đào tạo khác.

**Đã tích hợp ở bản v2.5 (Sprint 4):** triển khai web HTTPS qua Docker/Render (mục 6.8), đăng nhập bằng tài khoản VJU (`username` hoặc email `@vju.ac.vn` / `@st.vju.ac.vn`) và kiểm soát truy cập 5 vai trò + quản trị tài khoản/phân quyền trên giao diện web (mục 3.5), bảng cấu hình tham số động 6 nhóm (mục 6.7), tự sinh giờ rảnh đơn lẻ & hàng loạt (`Khai toàn bộ giờ rảnh`), và lưu trữ Database-first hợp nhất 9 bảng SQLAlchemy (SQLite / MySQL 8.0).

### 1.3. Đối tượng đọc tài liệu

| Đối tượng | Điều cần biết |
|---|---|
| Giáo vụ, điều phối viên | Hệ thống sẽ hỗ trợ công việc của họ ra sao, quy trình vận hành thế nào. |
| Nhà phát triển | Sẽ xây dựng những gì, thiết kế ra sao, nghiệm thu theo tiêu chí nào. |
| Người nghiệm thu | Cơ sở đối chiếu giữa yêu cầu và sản phẩm bàn giao. |

### 1.4. Thuật ngữ và định nghĩa

| Thuật ngữ | Định nghĩa |
|---|---|
| Lớp học phần | Một lớp khai giảng của một học phần; đơn vị cơ bản được xếp lịch. |
| Giảng viên thỉnh giảng (GUEST) | Giảng viên mời ngoài, chỉ dạy trong các khung giờ đã khai báo. |
| Giảng viên cơ hữu (RESIDENT) | Giảng viên biên chế, có thể xếp vào mọi ô giờ còn trống hợp lệ. |
| Nhóm sinh viên | Cặp (chương trình đào tạo × khóa); không thể học hai môn cùng lúc. |
| Khối ca | Khoảng tiết liên tục trong ngày; một buổi học phải nằm gọn trong một khối. |
| Học chung | Nhiều mã lớp ghi lại cùng một buổi dạy vật lý, chiếm đúng một suất phòng. |
| Chốt học phần | Khóa giờ của mọi lớp thuộc một học phần, mọi thao tác đổi giờ bị từ chối. |
| Ghim (pin) | Buổi đã sửa tay và lưu; giữ nguyên vị trí qua các lần giải lại. |
| Phạm vi xếp | Giải riêng một chương trình/khóa nhưng vẫn né lịch của phần còn lại. |
| FATE | Khuôn chuẩn file Excel kế hoạch giảng dạy dùng làm đầu vào/đầu ra. |
| CP-SAT | Bộ giải ràng buộc tổ hợp (Google OR-Tools) dự kiến sử dụng. |
| Pool phòng | Tổng số suất phòng lý thuyết/thực hành dùng đồng thời, chưa gán tên phòng. |

### 1.5. Tài liệu nghiệp vụ đầu vào

Hai tài liệu phân tích nghiệp vụ được hoàn thành trước tài liệu này và là căn cứ trực tiếp của đặc tả:

| Tài liệu | Nội dung |
|---|---|
| Phân tích ràng buộc xếp TKB | Toàn bộ quy tắc nghiệp vụ: ràng buộc cứng, ràng buộc mềm, thứ tự ưu tiên. |
| Quy trình nghiệp vụ xếp TKB | Vai trò GĐCT, ĐPCT, Trợ lý khoa và giảng viên cơ hữu; JLE/Phòng Đào tạo điều phối nhưng không có vai trò đăng nhập riêng. |

## 2. Miêu tả tổng thể

### 2.1. Bối cảnh và vấn đề

Mỗi học kỳ, trường phải xếp lịch cho hàng trăm lớp học phần, đồng thời cân đối: giờ rảnh của giảng viên thỉnh giảng, lịch của các nhóm sinh viên, số lượng phòng theo loại tại hai cơ sở (Hòa Lạc, Mỹ Đình) và các thỏa thuận giờ đã chốt với giảng viên ngoài trường. Cách làm thủ công dễ phát sinh trùng lịch, khó kiểm tra chéo giữa các chương trình và tiêu tốn nhiều thời gian công.

### 2.2. Mục tiêu và tiêu chí thành công

**Mục tiêu:** (1) tự động hóa tính toán xếp lịch; (2) giữ quyền quyết định cuối cùng cho con người thông qua chế độ bán tự động; (3) giảm sai sót và thời gian làm việc nhờ trao đổi trực tiếp với file Excel kế hoạch giảng dạy.

**Tiêu chí thành công** (đo được khi nghiệm thu):

1. Mỗi giai đoạn giải tuân theo giới hạn thời gian của bộ giải (cấu hình mẫu: 30 giây); phản hồi theo NFR-1.
2. Kết quả giải không chứa xung đột cứng: không trùng giảng viên, không vượt pool phòng, buổi học luôn nằm gọn trong khối ca.
3. Mọi thao tác phá hủy dữ liệu đều có bước xác nhận. Việc hoàn tác được kiểm tra riêng theo phạm vi của FR-C8.
4. File xuất theo khuôn FATE có thể nạp lại; file Excel lưới TKB phục vụ tra cứu, không phải đầu vào nhập liệu.
5. Cảnh báo xung đột hiển thị ngay khi người dùng sửa tay.

### 2.3. Bên liên quan

| Bên liên quan | Mối quan tâm |
|---|---|
| GĐCT | Quản lý giảng viên thỉnh giảng và xếp TKB trong CTĐT phụ trách. |
| ĐPCT | Quản lý giảng viên thỉnh giảng trong CTĐT phụ trách; không mặc định có quyền xếp lịch. |
| Trợ lý khoa | Thao tác toàn trường; quản lý giảng viên thỉnh giảng, cập nhật giờ rảnh cơ hữu và xếp lịch thay GĐCT khi cần. |
| Giảng viên cơ hữu | Tự khai giờ rảnh. |
| JLE / Phòng Đào tạo | Điều phối nghiệp vụ; không có vai trò đăng nhập riêng theo yêu cầu hiện tại. |
| Giảng viên | Không bị xếp trùng giờ, không dạy hai cơ sở trong một ngày, lịch gọn gàng. |
| Sinh viên | Người hưởng lợi cuối; không bị hai môn chùng giờ trong cùng nhóm. |
| Nhà phát triển | Cấu trúc rõ ràng, tách nghiệp vụ khỏi giao tiếp, dễ kiểm thử. |

### 2.4. Giả định và ràng buộc của dự án

- Hệ thống hỗ trợ vận hành cục bộ lẫn triển khai web HTTPS qua Docker/Render. Xác thực tài khoản VJU thực hiện trên bảng `users` trong CSDL nội bộ của hệ thống (băm mật khẩu tối thiểu 12 ký tự, phiên cookie `HttpOnly` + `X-CSRF-Token`); chưa kết nối trực tiếp cổng OAuth/SSO trường.
- Dữ liệu đầu vào chính là file Excel kế hoạch giảng dạy của trường; hệ thống không thể yêu cầu thay đổi cách nhập liệu hiện hành.
- Dữ liệu thực tế đã chứa một số xung đột do con người chốt sẵn; hệ thống phải chấp nhận tồn tại chúng thay vì cấm tuyệt đối.
- Kết quả xếp lịch mang tính tham khảo; quyết định cuối cùng thuộc giáo vụ.

### 2.5. Luồng nghiệp vụ tổng thể

Trình tự sử dụng chính mà hệ thống phải phục vụ:

1. **Đăng nhập & nạp dữ liệu** — người dùng đăng nhập bằng tài khoản VJU; **Trợ lý khoa (`assistant`)** thực hiện nhập Excel 2 bước (Gộp thêm / Thay thế), quản lý học phần/lớp, quản trị tài khoản và chỉnh bảng cấu hình tham số động 6 nhóm (`#/system`).
2. **Chuẩn bị giờ** — GĐCT, ĐPCT hoặc Trợ lý khoa nhập giờ có thể dạy của giảng viên thỉnh giảng; giảng viên cơ hữu tự khai giờ rảnh cho hồ sơ của mình, Trợ lý khoa có thể nhập thay hoặc dùng nút `Khai toàn bộ giờ rảnh`.
3. **Giải Giai đoạn 1** — hệ thống xếp các lớp thỉnh giảng vào khung giờ đã báo.
4. **Giải Giai đoạn 2** — hệ thống ghép các lớp cơ hữu vào chỗ còn trống sau khi đã giải Giai đoạn 1 cho cùng phạm vi.
5. **Tinh chỉnh** — GĐCT xếp trong CTĐT phụ trách; Trợ lý khoa có thể xếp thay trên phạm vi toàn trường.
6. **Lưu và bàn giao** — ghi giờ đã duyệt vào dữ liệu học phần; xuất FATE để bàn giao dữ liệu hoặc xuất lưới TKB để tra cứu.

Phạm vi toàn trường của Trợ lý khoa là phạm vi thao tác trên bộ dữ liệu đang nạp, không đồng nghĩa với việc hệ thống có lịch của mọi khoa.

## 3. Yêu cầu chức năng

Yêu cầu chức năng được mã hóa `FR-x`, nhóm theo năm cụm; diễn đạt dưới dạng "hệ thống phải".

### 3.1. Quản lý dữ liệu học phần

Bảng dữ liệu học phần là nguồn dữ liệu duy nhất của toàn hệ thống, phản chiếu cấu trúc file Excel kế hoạch giảng dạy gốc.

| Mã | Yêu cầu | Mô tả |
|---|---|---|
| FR-A1 | Quản lý giảng viên | GĐCT, ĐPCT và Trợ lý khoa được mời/cập nhật hồ sơ và giờ có thể dạy của giảng viên thỉnh giảng. Giảng viên cơ hữu tự khai giờ rảnh; Trợ lý khoa có thể cập nhật thay. GĐCT/ĐPCT đã gán CTĐT chỉ quản lý GV thỉnh giảng của CTĐT mình và GV dùng chung (xem `doc/PHAN-QUYEN-VAI-TRO.md`). |
| FR-A2 | Quản lý học phần | Thêm/sửa học phần: mã, tên, số tín chỉ. Thực hiện bởi vai trò **Trợ lý khoa (`assistant`)** qua quyền `manage_data`. Tên phải có chữ hoặc số và không chứa `<` `>`; mã chỉ gồm chữ, số, khoảng trắng, `- _ . /`. |
| FR-A3 | Quản lý lớp học phần | Tạo lớp từ giảng viên + học phần; khai Thứ/Tiết cố định hoặc đánh dấu "để hệ thống tự xếp". Thực hiện bởi **Trợ lý khoa (`assistant`)** qua quyền `manage_data`. |
| FR-A4 | Nhập Excel hai bước | Bước xem trước: đọc và chuẩn hoá file nhưng **chưa thay đổi bộ dữ liệu đang làm việc**; liệt kê vấn đề như giờ ghi không nhất quán, dòng trùng hoặc lớp thiếu giảng viên. Có thể tải danh sách lỗi `.xlsx` để sửa file nguồn. Bước nạp: xác nhận **Gộp thêm** vào bộ đang có hoặc **Thay thế** bộ đang có, tự ghi CSDL và tạo mốc hoàn tác. Thực hiện bởi **Trợ lý khoa (`assistant`)**. |
| FR-A5 | Xuất Excel chuẩn | Xuất dữ liệu học phần theo khuôn FATE, cho phép chọn toàn bộ hoặc chỉ các lớp đang hiển thị theo bộ lọc. File FATE dùng để bàn giao dữ liệu và có thể nạp lại. |
| FR-A6 | Xoá giờ hàng loạt | Đặt lại Thứ/Tiết của các lớp đang hiển thị theo bộ lọc hiện tại về "tự xếp". |
| FR-A7 | Bắt đầu học kỳ mới | Xoá toàn bộ dữ liệu về trạng thái trống để nhập liệu cho kỳ mới. |
| FR-A8 | Bỏ qua lớp đơn vị khác | Loại lớp do đơn vị khác điều phối khỏi bài toán xếp lịch; lớp đã có giờ vẫn hiển thị trên lưới và vẫn chiếm chỗ của nhóm sinh viên. |
| FR-A9 | Gom nhóm học chung | Gộp nhiều dòng của cùng một buổi dạy vật lý: cùng giờ, cùng được xếp hoặc cùng không, chiếm một suất phòng; mọi giảng viên trong nhóm bị coi là bận. |

### 3.2. Chuẩn bị dữ liệu giờ

| Mã | Yêu cầu | Mô tả |
|---|---|---|
| FR-B1 | Nộp khung giờ | Điều phối viên nộp một hoặc nhiều khung giờ khả dụng cho từng lớp thỉnh giảng chưa có giờ cố định. |
| FR-B2 | Khai báo giờ rảnh giảng viên | Tra cứu/khai báo giờ rảnh trong tuần theo từng tiết, đồng bộ với hồ sơ giảng viên. |
| FR-B3 | Tự động khai giờ rảnh | Sinh đề xuất giờ rảnh theo ba khung sáng/chiều/tối với xác suất theo số khung bận cho từng giảng viên hoặc **Khai toàn bộ giờ rảnh** (Trợ lý khoa); luôn xác nhận trước khi thay toàn bộ giờ rảnh cũ; giữ nguyên giờ đang dạy và lịch đã chốt; tuân thủ giới hạn ngày dạy và tham số cấu hình động `availabilityGenerator`. Các nút tự sinh chỉ hiện khi bật **Chế độ kiểm thử**. |
| FR-B4 | Chặn giải khi chưa sẵn sàng | Từ chối chạy giải khi còn lớp thỉnh giảng thiếu giảng viên hoặc chưa có khung giờ; chỉ dẫn người dùng về màn chuẩn bị dữ liệu. |

### 3.3. Xếp và điều chỉnh thời khóa biểu

| Mã | Yêu cầu | Mô tả |
|---|---|---|
| FR-C1 | Giải Giai đoạn 1 | Xếp các lớp thỉnh giảng vào đúng một khung giờ đã báo; kết quả được lưu làm đầu vào bất biến cho Giai đoạn 2. |
| FR-C2 | Giải Giai đoạn 2 | Ghép lớp cơ hữu vào chỗ trống, né kết quả Giai đoạn 1 về giảng viên, pool phòng và nhóm sinh viên theo mục 4. Chỉ chạy khi đã giải Giai đoạn 1 cho đúng phạm vi đang chọn; nếu đổi phạm vi, phải giải lại Giai đoạn 1. |
| FR-C3 | Xếp theo phạm vi | Giải riêng một chương trình/khóa; lớp ngoài phạm vi bị đóng băng và được bảo vệ, không bị hy sinh nhường chỗ. |
| FR-C4 | Sửa tay kéo-thả | Kéo thẻ buổi học sang ô khác trên lưới; hiển thị trạng thái "chưa lưu"; phải xác nhận trước khi ghi; nếu ô đích xung đột, bắt buộc ghi lý do. |
| FR-C5 | Ghim/bỏ ghim | Buổi đã sửa tay và lưu được ghim, giữ nguyên qua mọi lần giải lại cho tới khi bỏ ghim. |
| FR-C6 | Lưu thời khóa biểu | Ghi giờ đang xếp vào dữ liệu học phần kèm trạng thái từng lớp (đã xếp / có vấn đề / chưa có giờ). |
| FR-C7 | Chốt học phần | Chốt/mở chốt giờ của mọi lớp một học phần; khi chốt, mọi thao tác đổi giờ bị từ chối. |
| FR-C8 | Hoàn tác | «Hủy thay đổi» đưa bộ dữ liệu và lịch về **một mốc duy nhất**, tạo sau lần nạp Excel hoặc lần lưu TKB gần nhất. Tạo mốc mới thay mốc cũ; mốc được nạp lại khi khởi động ứng dụng và không phải lịch sử hoàn tác từng thao tác. |

### 3.4. Giám sát, cảnh báo và xuất kết quả

| Mã | Yêu cầu | Mô tả |
|---|---|---|
| FR-D1 | Bộ lọc và hiển thị | Xem theo toàn khoa / chương trình / giảng viên; lọc loại lớp; tìm kiếm; tô màu theo nhiều tiêu chí; hai chế độ xem Lưới (theo tuần) và Bảng (danh sách phẳng). |
| FR-D2 | Hộp thư vấn đề | Cảnh báo trùng giảng viên (kèm buổi bị bỏ lại và người cần liên hệ), nghi trùng lặp dữ liệu, lớp chưa có giờ (gộp theo điều phối viên); vụ đã được chốt hoàn toàn được hạ cấp, thu gọn. |
| FR-D3 | Danh sách chưa xếp được | Liệt kê lớp đã báo giờ nhưng không xếp được; hiển thị từng khung giờ: ô còn trống cho phép xếp ngay, ô đang bận kèm lớp chiếm chỗ. |
| FR-D4 | Bản đồ tuần | Bảng mật độ lớp theo ô (ngày × tiết); bấm ô để nổi bật các buổi tương ứng. |
| FR-D5 | Nhật ký thao tác | Ghi lại các thao tác trong phiên giao diện để tra cứu. Không yêu cầu lưu qua lần tải lại trang; xem Phụ lục A về phạm vi ghi nhận hiện tại. |
| FR-D6 | Xuất kết quả | Để đưa giờ vừa xếp vào file FATE, lưu TKB trước rồi xuất dữ liệu học phần theo FR-A5. Có thể xuất lưới TKB đang hiển thị thành file `.xlsx` riêng; file này không dùng để nạp lại theo FR-A4. |

### 3.5. Đăng nhập và phân quyền theo vai trò

**Đã triển khai ở Sprint 3–4:** Hệ thống xác thực người dùng bằng tài khoản VJU (`username` hoặc email `@vju.ac.vn` / `@st.vju.ac.vn`) trên bảng `users` trong CSDL với mật khẩu băm an toàn (≥ 12 ký tự), phiên cookie `HttpOnly` và kiểm tra `X-CSRF-Token` trên mọi API ghi. Trong tương lai khi có cổng OAuth/SSO từ bộ phận IT của VJU, tầng xác thực có thể chuyển sang SSO mà vẫn giữ nguyên ma trận phân quyền `FR-E2`.

| Mã | Yêu cầu | Mô tả |
|---|---|---|
| FR-E1 | Đăng nhập và đăng xuất bằng tài khoản VJU | Người dùng đăng nhập qua `LoginScreen` (`POST /api/auth/login`) bằng `username` hoặc email `@vju.ac.vn`/`@st.vju.ac.vn`. Máy chủ tự gắn đúng 1 trong 5 vai trò và phạm vi (`program` cho GĐCT, tuỳ chọn cho ĐPCT; `teacherId` cho GV cơ hữu), bỏ hoàn toàn màn tự chọn vai trò. Tài khoản sai mật khẩu hoặc bị vô hiệu hóa (`is_active = 0`) bị từ chối `401` và thu hồi phiên ngay. |
| FR-E2 | Kiểm soát truy cập theo vai trò và phạm vi | Middleware `webapp/api/authz.py` kiểm tra quyền trên mọi request `/api/*` theo ma trận vai trò (`webapp/domain/roles.py`). GĐCT chỉ xếp lịch cho CTĐT được giao; ĐPCT bị chặn xếp lịch (`403`); Trợ lý khoa quản trị toàn bộ dữ liệu học phần, khai toàn bộ giờ rảnh, xếp lịch toàn trường, quản trị tài khoản và cấu hình động; giảng viên cơ hữu chỉ sửa `availability` cho chính `teacherId` của mình; Xem thôi chỉ tra cứu và xuất báo cáo. |
| FR-E3 | Quản trị tài khoản & phân quyền trong ứng dụng | Vai trò **Trợ lý khoa (`assistant`)** sử dụng màn **Quản trị & cấu hình → Tài khoản & phân quyền** (`/api/users`) và công cụ CLI `webapp/manage_users.py` để tạo mới, cập nhật vai trò/phạm vi, bật/khóa tài khoản VJU; hệ thống chặn tự khóa hoặc tự hạ quyền tài khoản đang đăng nhập. |

Quyền nhập Excel và quản lý dữ liệu học phần (`manage_data`), quản trị tài khoản (`manage_users`) và bảng cấu hình tham số động (`manage_config`) được gán tường minh cho vai trò **Trợ lý khoa (`assistant`)**; các vai trò còn lại bị từ chối với mã HTTP `403`.

## 4. Ràng buộc nghiệp vụ của bài toán xếp lịch

Đây là phần cốt lõi được chuyển tiếp từ tài liệu phân tích nghiệp vụ; bộ giải phải cài đặt đúng các quy tắc sau.

**Phạm vi kiểm tra phòng:** quy trình nghiệp vụ mô tả rằng khoa không đối chiếu trùng phòng với lịch của các khoa khác trong bước xếp TKB. Trong ứng dụng, bộ giải vẫn kiểm giới hạn tổng số suất **lý thuyết (LT)** và **thực hành (LAB)** cho các lớp được tính trong mô hình. Kiểm giới hạn này không có nghĩa là đã chọn được phòng cụ thể hay đã kiểm lịch trên toàn trường. Việc lập phương án mở lớp theo sức chứa và gán phòng cụ thể không thuộc bản hiện tại.

### 4.1. Ràng buộc cứng (bắt buộc)

| STT | Ràng buộc | Nội dung |
|---|---|---|
| 1 | Trùng giảng viên | Một giảng viên (kể cả đồng giảng) chỉ có mặt tại một buổi tại một thời điểm. |
| 2 | Pool phòng | Số lớp lý thuyết/thực hành đồng thời không vượt pool tương ứng (khai báo qua cấu hình). |
| 3 | Khối ca | Buổi học nằm gọn trong khối ca: sáng và chiều–tối, phân theo cơ sở; không vắt qua giờ nghỉ trưa. |
| 4 | Giới hạn ngày dạy | Không tự xếp ai vào Chủ nhật; thỉnh giảng tối đa đến thứ Bảy, cơ hữu đến thứ Sáu; giờ con người đã chốt trong file vẫn được giữ (chỉ cảnh báo). |
| 5 | Học chung | Cả nhóm cùng giờ, cùng được xếp/không được xếp, chiếm một suất phòng. |

### 4.2. Ràng buộc mềm (tối ưu khi có thể)

Do dữ liệu thực tế chứa các xung đột đã chốt, các quy tắc sau là **mức độ ưu tiên** chứ không phải điều kiện bắt buộc:

1. Tránh trùng giờ nhóm sinh viên (ưu tiên rất cao; miễn cho học chung, lớp song hành cùng học phần, lớp trực tuyến).
2. Một giảng viên không dạy hai cơ sở trong cùng ngày.
3. Gom các buổi cùng cơ sở vào ít ngày nhất; ưu tiên giảm chuyến đi Hòa Lạc trước.
4. Dàn đều số buổi trong tuần.

### 4.3. Thứ tự ưu tiên mục tiêu

Khi không thể thỏa mãn đồng thời mọi mục tiêu, bộ giải lựa chọn theo thứ tự: (1) xếp được nhiều buổi nhất; (2) ít trùng nhóm sinh viên nhất; (3) ít giảng viên phải dạy hai cơ sở trong ngày nhất; (4) ít chuyến đi nhất; (5) lịch dàn đều nhất.

## 5. Yêu cầu phi chức năng

| Mã | Yêu cầu | Mô tả |
|---|---|---|
| NFR-1 | Hiệu năng | Mỗi giai đoạn giải dùng giới hạn thời gian cấu hình. Khi hết giờ và đã có nghiệm khả thi, trả về phương án tốt nhất đã tìm được, không khẳng định tối ưu. Nếu chưa có nghiệm khả thi, thông báo rõ thay vì trả về lịch như thể đã giải thành công. Đây là tiêu chí cần kiểm chứng khi nghiệm thu. |
| NFR-2 | Toàn vẹn dữ liệu | Thao tác phá hủy phải xác nhận; thao tác sinh dữ liệu theo kiểu tất-cả-hoặc-không-có-gì (lỗi giữa chừng không làm hỏng dữ liệu cũ). |
| NFR-3 | Bền vững dữ liệu | Toàn bộ dữ liệu học phần, lịch đã lưu, mốc hoàn tác, tài khoản và cấu hình động được lưu trực tiếp trong CSDL (SQLite/MySQL qua SQLAlchemy) và tự khôi phục khi khởi động lại; tải lại trang không mất dữ liệu. |
| NFR-4 | Khả năng cấu hình | Đủ 6 nhóm tham số (`calendar`, `rooms`, `teacherDayLimits`, `campuses`, `solver`, `availabilityGenerator`) cấu hình được ngoài mã nguồn và **chỉnh nóng trực tiếp trên giao diện web** (`#/system`, `/api/config`), kiểm định chặt schema và lưu bền vào bảng `system_metadata`. |
| NFR-5 | Khả năng kiểm thử | Tách nghiệp vụ khỏi giao tiếp để kiểm thử đơn vị; có kịch bản đo trên dữ liệu thật và bộ test tự động 2 phía (`pytest` 134/134, `runtests.py` 97/97, `Vitest` 31/31 file = 158/158). |
| NFR-6 | Môi trường vận hành | Đóng gói multi-stage Docker + Gunicorn phục vụ qua URL HTTPS (`VJU_SECRET_KEY` ≥ 32 ký tự, `VJU_COOKIE_SECURE=true`, `DATABASE_URL` bền vững, không hardcode mật khẩu); chặn mọi API nội bộ (`401`) khi chưa đăng nhập. Kết quả xếp lịch chỉ mang tính tham khảo cho giáo vụ. |
| NFR-7 | Khả năng phục hồi | Hoàn tác về mốc; cảnh báo trước thao tác không thể hoàn tác; nhật ký thao tác. |

## 6. Thiết kế hệ thống đề xuất

### 6.1. Kiến trúc tổng thể

Kiến trúc client–server hai thành phần, chạy trên một máy:

1. **Giao diện web (SPA)** — hiển thị lưới TKB theo tuần, bảng dữ liệu học phần, các form nhập liệu, hộp thư vấn đề; gọi API qua HTTP.
2. **Máy chủ ứng dụng** — tiếp nhận yêu cầu, quản lý trạng thái phiên làm việc, cài đặt quy tắc nghiệp vụ, gọi bộ giải xếp lịch, đọc/ghi file Excel, lưu dữ liệu.

Lý do chọn kiến trúc này: nghiệp vụ nặng về tính toán (bộ giải) và xử lý file (Excel) chạy ổn định ở phía máy chủ; giao diện cần thao tác trực quan (kéo-thả lưới tuần) nên dùng ứng dụng web hiện đại thay vì bảng tính.

### 6.2. Lựa chọn công nghệ

| Thành phần | Công nghệ đề xuất | Lý do chọn |
|---|---|---|
| Giao diện | React + Vite | Hệ sinh thái component phù hợp lưới TKB phức tạp; Vite cho vòng lặp phát triển nhanh. |
| Kiểu dáng | Tailwind CSS + bộ component | Giao diện nhất quán, làm nhanh theo nhận diện thương hiệu. |
| Máy chủ | Python + Flask | Gọn nhẹ, đủ cho ứng dụng nội bộ một máy. |
| Bộ giải | Google OR-Tools (CP-SAT) | Bộ giải ràng buộc trưởng thành, mô hình hóa trực tiếp các quy tắc cứng/mềm ở mục 4. |
| Bảng tính | openpyxl | Đọc/ghi Excel khuôn chuẩn FATE không phụ thuộc cài đặt Office. |
| Cơ sở dữ liệu (Database-first) | SQLAlchemy + SQLite / MySQL 8.0 | Hợp nhất 7 bảng nghiệp vụ TKB + `users` + `system_metadata` trong một lớp CSDL giao dịch atomic (SQLite mặc định cục bộ; MySQL 8.0 qua `DATABASE_URL` khi triển khai web). |
| Kiểm thử | pytest + Vitest | Kiểm thử đơn vị hai phía, khớp ngăn xếp công nghệ. |

### 6.3. Phân chia mô-đun

| Mô-đun | Trách nhiệm |
|---|---|
| Giao diện — các màn | Đăng nhập VJU (`LoginScreen`); TKB (lưới/bảng); dữ liệu học phần; chuẩn bị dữ liệu & giờ rảnh; quản trị & cấu hình (`#/system`: 6 nhóm tham số & quản lý tài khoản); nhật ký & hướng dẫn. |
| Tầng API | Nhóm endpoint bảo vệ qua `authz.py`: xác thực (`/api/auth/*`), quản trị user (`/api/users`), cấu hình động (`/api/config`), trạng thái/dữ liệu, nhập–xuất Excel, nhập tay, giải, điều chỉnh, chốt, hoàn tác. |
| Tầng nghiệp vụ | Quy tắc thuần không phụ thuộc HTTP: phân quyền (`roles.py`), cấu hình động (`system_config.py`), phạm vi xếp, nhóm sinh viên, học chung, ghim/chốt, hoàn tác, hợp nhất dòng Excel. |
| Bộ giải | Mô hình hóa bài toán thành ràng buộc CP-SAT, hai giai đoạn, đọc trực tiếp cấu hình động hiện hành. |
| Xử lý file | Đọc file Excel kế hoạch giảng dạy, kiểm tra chất lượng dữ liệu, xuất kết quả FATE/lưới. |
| Lưu trữ | Database-first qua `database.py` (9 bảng SQLAlchemy: 7 bảng TKB + `users` + `system_metadata`), hỗ trợ migrate một lần từ JSON snapshot cũ. |

### 6.4. Mô hình dữ liệu khái niệm

| Thực thể | Thuộc tính chính | Quan hệ |
|---|---|---|
| Giảng viên | mã, họ tên, đơn vị, học hàm/vị, email, SĐT, loại, giờ rảnh theo tiết | dạy nhiều lớp |
| Học phần | mã, tên, số tín chỉ | mở nhiều lớp |
| Lớp học phần | mã, học phần, giảng viên, thứ/tiết (hoặc "tự xếp"), chương trình, khóa, hình thức, loại phòng, số sinh viên, trạng thái | thuộc một học phần, một giảng viên chính |
| Khung giờ đã báo | lớp, thứ, tiết đầu, tiết cuối, người nộp | thuộc một lớp |
| Nhóm học chung | danh sách lớp thành viên | gộp nhiều lớp |
| Nhật ký thao tác | thời điểm, loại thao tác, chi tiết | — |

**Bổ sung thực thể đã triển khai trong CSDL hợp nhất (`config/schema.sql` & `webapp/database.py`):**

| Thực thể | Thuộc tính chính | Quan hệ |
|---|---|---|
| Tài khoản VJU (`users`) | `id`, `username` (UNIQUE), `email` (`@vju.ac.vn`/`@st.vju.ac.vn`), `password_hash`, `role`, `program`, `teacher_id`, `is_active`, `created_at` | Gán vai trò (`gdct`, `dpct`, `assistant`, `resident`, `viewer`) và phạm vi (`program` / `teacher_id`) với ràng buộc CHECK ở DB. |
| Dữ liệu siêu hình (`system_metadata`) | `meta_key` (PK), `meta_value` (JSON), `updated_at` | Lưu bền vững mốc hoàn tác (`moc_hoan_tac`) và cấu hình tham số động 6 nhóm (`system_config`). |

### 6.5. Thiết kế giao tiếp giữa các thành phần

Các nhóm API cần cung cấp (chi tiết endpoint cụ thể hóa khi triển khai):

| Nhóm API | Nghiệp vụ |
|---|---|
| Trạng thái và dữ liệu | Xem tình trạng, lấy bộ dữ liệu hiện có. |
| Nhập/xuất Excel | Xem trước, nạp chính thức, tải file danh sách vấn đề, xuất kết quả. |
| Nhập tay | Giảng viên, học phần, lớp, học chung, bỏ qua lớp, tự động sinh giờ rảnh. |
| Giải | Kích hoạt Giai đoạn 1, Giai đoạn 2, lấy kết quả. |
| Điều chỉnh | Kéo-thả, bỏ ghi đè, lưu TKB, chốt/bỏ chốt. |
| Phục hồi | Hoàn tác, nhật ký. |
| Xác thực, phân quyền & cấu hình động | `/api/auth/login`, `/session`, `/logout`; `/api/users` (GET/POST/PATCH); `/api/config` (GET/PUT) và `/api/config/reset` (POST). |

### 6.6. Thiết kế giao diện người dùng

| Màn | Nội dung chính |
|---|---|
| Đăng nhập (`LoginScreen`) | Đăng nhập bằng `username` hoặc email VJU (`@vju.ac.vn` / `@st.vju.ac.vn`) và mật khẩu; thay thế hoàn toàn màn chọn vai trò mô phỏng. |
| Thời khóa biểu (`#/schedule`) | Màn trung tâm; thanh tiến trình ba bước; lưới tuần kéo-thả toàn màn hình; hộp thư vấn đề; bản đồ mật độ tuần (`DensityNavigator`); xuất FATE/lưới. |
| Dữ liệu học phần (`#/manual`) | Bảng phản chiếu Excel gốc (hỗ trợ tìm kiếm chính xác `#id` gồm `#0`); nhập tay, nhập Excel 2 bước (`Gộp thêm`/`Thay thế`), xoá giờ, bỏ qua lớp, học kỳ mới (chỉ `assistant`). |
| Chuẩn bị dữ liệu (`#/data`) | Nộp khung giờ cho lớp thỉnh giảng; quản lý giảng viên & khai báo giờ rảnh kèm tự động sinh đơn lẻ và nút **Khai toàn bộ giờ rảnh** (cho `assistant`). |
| Quản trị & cấu hình (`#/system`) | Hai màn con cho `assistant`: **Cấu hình tham số** (6 nhóm động) và **Tài khoản & phân quyền** (tạo/sửa/khóa tài khoản VJU). |
| Nhật ký & bản lưu (`#/log`, `#/saved`) | Nhật ký phiên giao diện; mục «Lịch đã lưu» vẫn là màn chờ. |

| Vai trò thực tế | Nghiệp vụ được cấp phép (UI + Backend `authz.py`) |
|---|---|
| GĐCT (`gdct`) | Quản lý giảng viên thỉnh giảng và xếp lịch trong CTĐT được gán (`program`). |
| ĐPCT (`dpct`) | Quản lý hồ sơ và giờ có thể dạy của giảng viên thỉnh giảng; bị chặn xếp lịch (`403`). |
| Trợ lý khoa (`assistant`) | Toàn quyền: dữ liệu học phần/Excel, giảng viên thỉnh giảng, giờ rảnh cơ hữu & `Khai toàn bộ giờ rảnh`, xếp lịch toàn trường, quản trị tài khoản VJU và bảng cấu hình tham số động 6 nhóm. |
| Giảng viên cơ hữu (`resident`) | Khai báo giờ rảnh Thứ 2–Thứ 6 cho đúng hồ sơ `teacherId` gắn với tài khoản. |
| Xem thôi (`viewer`) | Tra cứu TKB, xuất báo cáo và xem nhật ký phiên; mọi API ghi trả `403`. |

Sau khi đăng nhập thành công, ứng dụng tự gắn vai trò và phạm vi từ máy chủ, hiển thị tên người dùng + nút «Đăng xuất» trên thanh tiêu đề, không cho người dùng tự đổi vai trò.

### 6.7. Cơ chế lưu trữ và cấu hình (Database-first — Đã triển khai)

- **CSDL hợp nhất 9 bảng (`config/schema.sql`, `webapp/database.py`):** Dùng SQLAlchemy làm nguồn dữ liệu chính cho cả SQLite mặc định (`webapp/vju_calendar.sqlite3`, đổi bằng `VJU_DATABASE_PATH`) và MySQL 8.0 (`InnoDB`, `utf8mb4` qua biến môi trường `DATABASE_URL`):
  - **7 bảng nghiệp vụ TKB:** `coordinators`, `lecturers`, `lecturer_availabilities`, `courses`, `classes`, `rooms`, `schedules`.
  - **Bảng tài khoản VJU (`users`):** lưu `username`, `email`, mật khẩu băm, `role`, `program`, `teacher_id`, `is_active` kèm ràng buộc `CHECK`.
  - **Bảng siêu dữ liệu (`system_metadata`):** lưu mốc hoàn tác (`moc_hoan_tac`) và **bảng cấu hình tham số động 6 nhóm** (`system_config`).
- **Tự động migrate từ JSON cũ & JSON backup tùy chọn:** Nếu khởi động trên CSDL trống mà có `manual_state_snapshot.json` cũ, `webapp/snapshot.py` tự chuyển dữ liệu sang CSDL một lần duy nhất; chỉ ghi thêm file JSON dự phòng khi đặt `VJU_JSON_BACKUP=true`.
- **Cấu hình động 6 nhóm (`calendar`, `rooms`, `teacherDayLimits`, `campuses`, `solver`, `availabilityGenerator`):** `config/backend.json` đóng vai trò cấu hình khởi điểm; khi cập nhật qua giao diện web (`PUT /api/config`), hệ thống kiểm định schema, áp dụng nóng lập tức vào `state.py`, `fate_import.py`, `scheduler_core.py` và lưu bền vững vào `system_metadata` (tự nạp lại khi khởi động trong `webapp/app.py`).
- **Dữ liệu tạm thời:** bản xem trước Excel, kết quả giải chưa lưu và nhật ký phiên trình duyệt (`EventLogPage`) giữ trong bộ nhớ phiên.

### 6.8. Triển khai web và vận hành (Docker & Render HTTPS — Đã triển khai)

- **Đóng gói sản phẩm:** Multi-stage `Dockerfile` build bản production React (`frontend/dist`) và chạy backend Flask qua `gunicorn --workers 1 --threads 4`, kèm `render.yaml` và `docker-compose.yml` (cổng MySQL `3307:3306`, loại bỏ hoàn toàn mật khẩu cứng sang biến môi trường).
- **Truy cập & bảo mật vận hành:** Phục vụ qua URL HTTPS (`https://vju-calendar-production.onrender.com`), cấu hình `VJU_SECRET_KEY` (≥ 32 ký tự), `VJU_COOKIE_SECURE=true`, `DATABASE_URL` trỏ tới CSDL bền vững và tùy chọn `VJU_BOOTSTRAP_ADMIN_USER` / `VJU_BOOTSTRAP_ADMIN_PASSWORD`. Mọi API nội bộ từ chối (`401`) khi chưa đăng nhập và từ chối (`403`) khi thiếu/sai `X-CSRF-Token` hoặc vượt quyền.

## 7. Kế hoạch triển khai và nghiệm thu

### 7.1. Kế hoạch phát triển ban đầu

Lộ trình dưới đây lưu lại thứ tự phát triển dự kiến, không phải danh sách tính năng đã bàn giao. Xem Phụ lục A để biết các giới hạn hiện tại.

| Giai đoạn | Phạm vi | Kết quả bàn giao |
|---|---|---|
| GĐ 0 — Phân tích | Hoàn tất hai tài liệu nghiệp vụ đầu vào (mục 1.5). | Ràng buộc và quy trình được thống nhất. |
| GĐ 1 — Nòng cốt | Quản lý dữ liệu học phần (FR-A1–A5), nộp khung giờ (FR-B1, B4), giải hai giai đoạn (FR-C1–C2), lưới xem TKB (FR-D1). | Có thể nạp file thật và ra lịch tự động. |
| GĐ 2 — Bán tự động | Sửa tay, ghim, lưu TKB, chốt, hoàn tác (FR-C4–C8), hộp thư vấn đề (FR-D2–D3), nhật ký (FR-D5), xuất kết quả (FR-D6). | Vòng lặp nạp → giải → sửa → xuất khép kín. |
| GĐ 3 — Mở rộng | Xếp theo phạm vi, học chung, bỏ qua lớp (FR-A8–A9, FR-C3), bản đồ tuần (FR-D4), xoá giờ hàng loạt (FR-A6), học kỳ mới (FR-A7). | Vận hành được nhiều chương trình song song. |
| GĐ 4 — Trợ năng | Tự động khai giờ rảnh (FR-B3), tinh chỉnh hiệu năng và trải nghiệm. | Giảm thao tác nhập liệu thủ công. |

### 7.2. Tiêu chí nghiệm thu

Các kịch bản dưới đây là tiêu chí cần kiểm tra, không phải kết quả đã đạt. Nếu một chức năng chưa có đường thao tác cho vai trò phù hợp, ghi nhận giới hạn thay vì coi việc có API là đã nghiệm thu giao diện.

1. **Vai trò:** GĐCT xếp trong CTĐT đã chọn; ĐPCT không có thao tác xếp lịch; Xem thôi không sửa được lịch qua giao diện. Giảng viên cơ hữu chỉ khai giờ rảnh cho hồ sơ được chọn trong bản mô phỏng.
2. **Nhập và xuất Excel:** xem trước không đổi dữ liệu đang làm việc. Gộp file bổ sung giữ các lớp cũ và thêm lớp mới hợp lệ; Thay thế dùng bộ dữ liệu mới sau khi người dùng xác nhận. Xuất FATE rồi nạp vào bộ kiểm thử riêng: đối chiếu ít nhất mã lớp, mã học phần và Thứ/Tiết bắt đầu/Tiết kết thúc của các lớp có giờ. Với FATE theo bộ lọc, kiểm thêm không xuất lớp ngoài bộ lọc.
3. **Phạm vi và ràng buộc:** sau khi giải thỉnh giảng cho CTĐT A, chuyển sang CTĐT B rồi yêu cầu ghép cơ hữu; hệ thống phải yêu cầu giải thỉnh giảng lại cho B. Trên dữ liệu thật, lớp ngoài phạm vi không bị xê dịch; nghiệm của bộ giải không vi phạm ràng buộc cứng. Với trùng nhóm sinh viên, so sánh với lịch đầu vào và kiểm tra các trùng mới có thể tránh được, không đòi hỏi mọi xung đột có sẵn phải biến mất.
4. **Giới hạn thời gian:** kiểm tra riêng trường hợp hết giờ đã có nghiệm khả thi và chưa tìm được nghiệm. Trường hợp đầu trả nghiệm đã tìm được mà không báo là tối ưu; trường hợp sau thông báo rõ chưa có nghiệm, không hiển thị phương án như kết quả thành công.
5. **Xác nhận và hoàn tác:** kiểm cảnh báo/xác nhận khi thay thế dữ liệu, xóa giờ hàng loạt và bắt đầu học kỳ mới. Kiểm «Hủy thay đổi» quay đúng về mốc sau lần nạp Excel hoặc lưu TKB gần nhất. Nạp file hoặc lưu TKB lần nữa thay mốc cũ, nên không dùng nút này để quay về bộ dữ liệu trước lần nạp mới. Với xóa giờ hàng loạt và bắt đầu học kỳ mới, không kỳ vọng hệ thống tạo mốc riêng ngay trước thao tác.
6. **F5 và khởi động lại:** F5 khi máy chủ vẫn chạy phải lấy lại được kết quả giải đang làm. Sau khi khởi động lại máy chủ, kiểm dữ liệu học phần đã lưu, lịch dựng lại từ giờ đã lưu và mốc hoàn tác; không yêu cầu tự phục hồi phương án giải chưa lưu.
7. **Kiểm thử tự động:** bộ kiểm thử backend và frontend phải chạy đạt; ghi lại dữ liệu và cấu hình dùng cho các kịch bản nghiệm thu thực tế.

**Nghiệm thu riêng cho phiên bản có đăng nhập (FR-E1, FR-E2):**

- Tài khoản VJU hợp lệ và đã được cấp quyền vào thẳng giao diện đúng vai trò và phạm vi được gán, không qua màn chọn vai trò. Nếu xác thực thất bại hoặc tài khoản hợp lệ nhưng chưa được cấp quyền, không tạo phiên ứng dụng và không cho đọc hoặc sửa dữ liệu nội bộ.
- Yêu cầu trực tiếp tới API nội bộ khi chưa đăng nhập, đã đăng xuất hoặc phiên hết hạn phải bị từ chối.
- Ngay cả khi gọi API trực tiếp, tài khoản Xem thôi không sửa được lịch, GĐCT của CTĐT A không xếp được lịch cho CTĐT B, và giảng viên cơ hữu không sửa được giờ rảnh của hồ sơ khác.

**Nghiệm thu triển khai web (NFR-6):** từ một máy người dùng trong phạm vi mạng đã thống nhất, mở URL HTTPS mà không cần chạy ứng dụng cục bộ. Giao diện tải được; tài khoản VJU đã được cấp quyền đăng nhập và vào đúng màn theo vai trò, không qua màn chọn vai trò; người chưa đăng nhập không đọc được dữ liệu nội bộ.

### 7.3. Chiến lược kiểm thử

- **Đơn vị:** kiểm thử tầng nghiệp vụ và bộ giải bằng dữ liệu nhỏ, có thể lặp lại.
- **Đo bất biến trên dữ liệu thật:** kịch bản chạy độc lập giao diện, đối chiếu nghiệm với ba bất biến (phạm vi, trùng nhóm sinh viên, pool phòng).
- **Giao diện:** kiểm thử component chính; kịch bản thủ công theo luồng nghiệp vụ ở mục 2.5 cho từng vai trò.

## 8. Phân tích rủi ro

| Rủi ro | Tác động | Biện pháp giảm thiểu |
|---|---|---|
| Bài toán NP-hard, không tìm nghiệm trong thời hạn | Trễ tiến độ làm việc | Chia nhỏ bài toán thành hai giai đoạn, giới hạn thời gian và phân biệt có nghiệm khả thi với chưa có nghiệm. |
| Dữ liệu Excel gốc không sạch (hai nguồn giờ lệch, dòng trùng) | Lịch sai từ đầu vào | Bước chuẩn hoá bắt buộc, xem trước khi nạp, liệt kê rõ dữ liệu bất thường. |
| Dữ liệu thật có sẵn xung đột đã chốt | Không thể cấm tuyệt đối | Thiết kế ràng buộc mềm theo thứ tự ưu tiên; hạ cấp vấn đề đã chốt. |
| Mất dữ liệu nhập tay do tắt máy | Mất công sức nhập liệu | Snapshot sau mỗi thao tác, tự khôi phục khi khởi động. |
| Người dùng thao tác không thể hoàn tác | Mất dữ liệu không phục hồi | Xác nhận trước thao tác phá hủy và nêu rõ giới hạn của mốc hoàn tác; nhật ký không phải bản sao dữ liệu. |
| Nâng cấp thư viện bộ giải làm thay đổi hành vi | Nghiệm lệch không được phát hiện | Khóa/chặn dưới phiên bản, chạy lại kịch bản đo bất biến sau mỗi nâng cấp. |

## 9. Hạn chế đã biết và hướng phát triển tương lai

Hạn chế được chấp nhận trong thiết kế hiện tại:

1. Kiểm pool LT/LAB trên dữ liệu trong mô hình; chưa đối chiếu lịch/phòng toàn trường, gán phòng cụ thể hoặc tính số lớp cần mở theo sức chứa.
2. Trùng nhóm sinh viên là ràng buộc mềm do dữ liệu thực tế đã có xung đột chốt sẵn.
3. Xác thực tài khoản VJU đang vận hành trên bảng `users` nội bộ của hệ thống (chưa kết nối trực tiếp cổng OAuth/SSO hoặc máy chủ SMTP gửi email tự động của nhà trường).

Các hướng phát triển sau khóa học: tích hợp OAuth/SSO & SMTP chính thức của VJU; gán phòng vật lý cụ thể kèm sức chứa; nâng trùng nhóm sinh viên thành ràng buộc cứng khi dữ liệu đầu vào sạch; lưu và so sánh nhiều phương án xếp lịch (`#/saved`); khóa lạc quan hỗ trợ nhiều điều phối viên sửa đồng thời.

## Phụ lục A. Hiện trạng triển khai (Đối chiếu bản tích hợp Sprint 4 — 11/12/2026, cập nhật đợt dọn backlog 12/12/2026)

| Mã FR/NFR | Trạng thái | Giới hạn và hành vi hiện tại |
|---|---|---|
| FR-A2 đến FR-A7 | Đã triển khai | Đầy đủ nhập/sửa học phần, lớp và nhập Excel 2 bước (Gộp thêm / Thay thế), xuất FATE; phân quyền tường minh cho Trợ lý khoa (`assistant`). |
| FR-B3 | Đã triển khai | Hỗ trợ tự sinh đề xuất giờ rảnh từng giảng viên và **Khai toàn bộ giờ rảnh** (Trợ lý khoa), đồng bộ trực tiếp tham số cấu hình động `availabilityGenerator`. |
| FR-C2 | Đã triển khai | Ghép cơ hữu yêu cầu kết quả giải thỉnh giảng cho cùng phạm vi. |
| FR-C6, FR-C8 | Đã triển khai (1 mốc) | Lưu TKB ghi trực tiếp vào CSDL; hoàn tác quay về một mốc `moc_hoan_tac` lưu trong `system_metadata` (không phải lịch sử nhiều bước). |
| FR-D5 | Có giới hạn | Nhật ký giao diện chỉ lưu trong phiên trình duyệt (reset khi F5), không phải nhật ký kiểm toán máy chủ. |
| FR-D6 | Đã triển khai | Xuất FATE chuẩn (nạp lại được) và xuất lưới `.xlsx` theo bộ lọc đang xem. |
| FR-E1, FR-E2, FR-E3 | Đã triển khai | Đăng nhập username/email VJU, cookie `HttpOnly` + `X-CSRF-Token`, kiểm soát 5 vai trò trên mọi API, CLI `manage_users.py` và giao diện web **Tài khoản & phân quyền** (chưa nối OAuth/SSO trường). |
| NFR-4 (cấu hình động) | Đã triển khai | Quản trị nóng đủ 6 nhóm tham số ngay trên web (`#/system`, `/api/config`), lưu bền vào bảng `system_metadata`. |
| NFR-2, NFR-3, NFR-7 (lưu trữ) | Đã triển khai DB-first | Hợp nhất 9 bảng SQLAlchemy (7 bảng TKB + `users` + `system_metadata`) chạy SQLite/MySQL 8.0, tự migrate từ JSON cũ. |
| NFR-6 (triển khai web) | Đã triển khai | Multi-stage Docker + Gunicorn + `render.yaml` HTTPS với `VJU_SECRET_KEY`, `VJU_COOKIE_SECURE=true`, `DATABASE_URL` bền vững (không hardcode mật khẩu). |
| Không có mã FR riêng | Ngoài phạm vi hiện tại | «Lịch đã lưu» (`#/saved`) vẫn là màn chờ; chưa có gửi email SMTP. |
| FR-A1 (phạm vi CTĐT) | Đã triển khai (12/12/2026) | GV thỉnh giảng gắn CTĐT (trường `programs` + CTĐT của lớp đang dạy; rỗng = dùng chung). GĐCT và ĐPCT đã gán CTĐT chỉ thấy/sửa GV của CTĐT mình và GV dùng chung; mỗi hồ sơ GV có `version`, sửa bằng phiên bản cũ trả `409`. |
| FR-A2 (quy tắc nhập) | Đã triển khai (12/12/2026) | Tên học phần phải có chữ hoặc số, không chứa `<` `>`; mã học phần chỉ gồm chữ, số, khoảng trắng và `- _ . /`; vi phạm trả `400`. |
| FR-B3 (Chế độ kiểm thử) | Đã triển khai (12/12/2026) | Hai nút tự sinh giờ rảnh ẩn mặc định, chỉ hiện khi Trợ lý khoa bật **Chế độ kiểm thử** trên thanh trên cùng (`localStorage` `vju.testerMode`). |
| FR-E2 (GĐCT xem toàn trường) | Đã triển khai (12/12/2026) | GĐCT bật **Xem toàn trường (chỉ đọc)** để xem mọi lớp; chỉ xếp/kéo-thả trong CTĐT được giao. |
