# Kiểm tra xếp lịch P9–P11

Chạy `py -X utf8 test/acceptance/joint_schedule_workbooks.py` với bốn tệp trong Downloads. Có thể truyền đường dẫn thư mục làm đối số đầu tiên. Mỗi kịch bản bắt đầu từ bản sao sau khi nhập, dùng SQLite tạm. Bài kiểm tra đối chiếu lịch đã lưu, giữ giờ khóa, kiểm tra xung đột mới về giảng viên, nhóm sinh viên, phòng và cơ sở. Đây là một lượt kiểm tra từng kịch bản. Số buổi cần đổi có thể khác giữa các lần giải.

## Kết quả

| Tệp | Giờ thật, số lớp mới được xếp giờ | Mô phỏng giữ giờ Excel | Mô phỏng cho đề xuất đổi giờ | Số buổi đổi | Phân công mô phỏng | Dựng lại mô phỏng |
|---|---:|---:|---:|---:|---:|---:|
| test.xlsx | 0/29 | 29/29 | 29/29 | 0 | 8/8 | 216/216 |
| FATE.TKB.HK1 2026-2027.xlsx | 0/16 | 16/16 | 16/16 | 0 | 1/1 | 38/38 |
| FATE.TKB.HK1 2026-2027-2.xlsx | 0/68 | 65/68 | 68/68 | 6 | 15/15 | 217/217 |
| Nga TKB ECE HK2 2026-2027 - ke hoach da co gio.xlsx | 0/1 | 1/1 | 1/1 | 0 | 1/1 | 32/32 |

Mẫu số của ba cột xếp bù là số lớp thiếu giờ thuộc phạm vi xếp. Phân công đếm lớp thiếu giảng viên, kể cả lớp đã có giờ. Dựng lại bỏ giờ của các lớp thuộc phạm vi xếp trên bản sao. Không cộng các cột với nhau.

Khi giữ nguyên giờ trong tệp FATE thứ hai, CSE3013-1, CSE3013-2 và AET2022 vướng lịch cố định. Đề xuất đổi giờ Excel chỉ áp dụng khi xác nhận. Sáu buổi là kết quả quan sát được, chưa có chứng minh là tối thiểu.

Ở chế độ thật, dữ liệu nhập thiếu giờ rảnh đã khai hoặc danh sách giảng viên được duyệt cho lớp trống. Để chạy trên lịch thật, cập nhật danh sách được duyệt, khai các tiết rảnh liên tiếp đủ thời lượng và chọn **Xếp theo giờ GV đã xác nhận**. Thao tác này lưu trực tiếp trên toàn bộ dữ liệu. Bộ lọc chỉ giới hạn nút xếp giờ riêng. Các kiểm thử API dùng dữ liệu tự tạo để kiểm tra cả trường hợp đủ giờ thật, từ chối giờ sinh tự động và phạm vi lớp.

## Tác động của bước tinh chỉnh P11

So sánh ngay trước và sau bước tinh chỉnh của cùng lượt dựng lại. Các số trước không phải kết quả của phiên bản P8.

| Tệp | Tải cao nhất (tiết/GV/tuần) | Tổng ngày dạy của các GV | Tiết trống GV | Tiết trống nhóm SV |
|---|---:|---:|---:|---:|
| test | 40 → 40 | 164 → 160 | 83 → 19 | 55 → 11 |
| FATE | 31 → 31 | 27 → 30 | 16 → 4 | 6 → 1 |
| FATE -2 | 37 → 34 | 161 → 164 | 93 → 10 | 57 → 11 |
| ECE | 32 → 30 | 25 → 27 | 15 → 11 | 10 → 3 |

P11 thử tối đa hai lượt điều chỉnh trong thời gian còn lại. Giữ số lớp đã xếp, không tăng số buổi Excel bị đổi, giữ nhóm đồng giảng và giảng viên đã có. Với lớp chưa phân công, chỉ đổi giữa ứng viên cùng mức ưu tiên. Điểm mềm tính tải bình phương, ngày lên lớp, tiết trống, giờ muộn và cuối tuần. Một số lịch tăng ngày dạy để giảm tiết trống hoặc tải đỉnh. Không có ngưỡng tải cứng.

Tiết trống là số ô chưa học giữa tiết đầu và cuối ngày. Nhóm SV dựa trên chương trình và khóa, bỏ qua lớp trực tuyến và dữ liệu thiếu nhóm. Các lớp song song được tính theo hợp các tiết. Nếu có tuần lẻ/chẵn, cộng ngày và tiết trống trên hai tuần, lấy tải đỉnh theo từng tuần. Bốn tệp lần này chỉ tạo một kiểu tuần. Kiểm thử riêng xác minh tuần xen kẽ và đồng giảng.

P9 ưu tiên giờ đã chốt và số tiết rõ ràng. Khi cần suy từ tổng giờ, dùng mặc định 15 tuần của hệ thống, tương ứng 8 tuần lẻ và 7 tuần chẵn. Mô tả tuần chưa phân loại được vẫn giữ chỗ cả hai tuần và cần rà soát. Lưới khai giờ cho phép khai phần còn trống của ô đã dạy xen kẽ. Chưa có lịch theo từng ngày cụ thể trong học kỳ.
