# Độ ổn định xếp lịch P6–P8

1200 lượt trên bản sao của 4 file, seed từ 0 đến 99. Mỗi lượt gọi bộ lập lịch một lần, không lấy kết quả tốt nhất của nhiều lượt. Giờ rảnh là dữ liệu mô phỏng. Một lượt đạt khi mọi buổi mục tiêu có cả giờ và giảng viên, đồng thời qua kiểm tra độc lập. Mỗi buổi thiếu cả hai chỉ tính một lần.

Thời gian tính bằng giây, đo từ lúc vào đến lúc ra khỏi plan_joint. P95 là giá trị thứ 95 khi sắp 100 lượt tăng dần. Không tính nhập file, HTTP, kiểm tra sau giải hoặc ghi DB. Có chạy kiểm thử khác cùng máy nên thời gian chỉ có tính tham khảo.

DSATUR có thứ tự cố định. Seed thay đổi CP-SAT khi cần gọi và phần sinh giờ rảnh bổ sung. Tối đa 4 worker CP-SAT, ngân sách tìm lịch 10 giây mỗi lượt. Đây là phép đo lặp trên cùng đầu vào, không phải 100 bộ dữ liệu độc lập.

- Test — test.xlsx
- F52 — FATE.TKB.HK1 2026-2027.xlsx
- F292 — FATE.TKB.HK1 2026-2027-2.xlsx
- ECE — Nga TKB ECE HK2 2026-2027 - ke hoach da co gio.xlsx

## Giữ giờ Excel

| File | Đạt | Đủ cả hai / mục tiêu | Xếp giờ mới | Phân công mới | Dịch | TB | P50 | P95 | Max | Lượt lỗi |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Test | 100/100 | 30/30 | 29 | 8 | 0 | 0.043 | 0.040 | 0.078 | 0.097 | 0 |
| F52 | 100/100 | 16/16 | 16 | 1 | 0 | 0.009 | 0.008 | 0.012 | 0.038 | 0 |
| F292 | 0/100 | 67/70 | 65 | 15 | 0 | 0.912 | 0.925 | 1.153 | 1.261 | 0 |
| ECE | 100/100 | 1/1 | 1 | 1 | 0 | 0.004 | 0.004 | 0.006 | 0.007 | 0 |

F292 · CSE3013-1 · FIXED_CONFLICT · 100 lượt còn chờ.

F292 · CSE3013-2 · FIXED_CONFLICT · 100 lượt còn chờ.

F292 · AET2022 · FIXED_CONFLICT · 100 lượt còn chờ.

## Xếp lại

| File | Đạt | Đủ cả hai / mục tiêu | Xếp giờ mới | Phân công mới | Dịch | TB | P50 | P95 | Max | Lượt lỗi |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Test | 100/100 | 216/216 | 216 | 8 | 0 | 0.128 | 0.113 | 0.193 | 0.251 | 0 |
| F52 | 100/100 | 38/38 | 38 | 1 | 0 | 0.020 | 0.019 | 0.024 | 0.031 | 0 |
| F292 | 100/100 | 217/217 | 217 | 15 | 0 | 0.145 | 0.135 | 0.179 | 0.217 | 0 |
| ECE | 100/100 | 32/32 | 32 | 1 | 0 | 0.016 | 0.015 | 0.021 | 0.048 | 0 |

## Cho phép đổi giờ

| File | Đạt | Đủ cả hai / mục tiêu | Xếp giờ mới | Phân công mới | Dịch | TB | P50 | P95 | Max | Lượt lỗi |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Test | 100/100 | 30/30 | 29 | 8 | 0 | 0.044 | 0.043 | 0.067 | 0.088 | 0 |
| F52 | 100/100 | 16/16 | 16 | 1 | 0 | 0.010 | 0.010 | 0.012 | 0.046 | 0 |
| F292 | 100/100 | 70/70 | 68 | 15 | 6–8 | 3.604 | 2.930 | 7.440 | 9.325 | 0 |
| ECE | 100/100 | 1/1 | 1 | 1 | 0 | 0.010 | 0.010 | 0.013 | 0.015 | 0 |

## Chất lượng khi xếp lại

Trước → sau, trung bình 5 seed đầu giống nhau. Đếm trên cả lịch, gồm cả buổi cố định. Mốc trước là P6, cùng bộ đọc Excel và cùng cách sinh giờ rảnh. Chi phí mềm dùng 12 điểm cho buổi cuối tuần, 6 điểm cho buổi muộn, 3 điểm cho ngày dạy của một giảng viên và 1 điểm cho mỗi tiết trống. Buổi muộn có tiết 10 trở đi. Tiết trống nằm giữa tiết dạy đầu và cuối ngày, kể cả khoảng nghỉ trên lưới. Ngày dạy tính riêng từng giảng viên rồi cộng lại.

| File | Buổi muộn | Cuối tuần | Tiết trống | Ngày dạy |
|---|---:|---:|---:|---:|
| Test | 75 → 41 | 2 → 2 | 83 → 18 | 164 → 164 |
| F52 | 13 → 4 | 0 → 0 | 16 → 4 | 27 → 29 |
| F292 | 73 → 41 | 3 → 3 | 93 → 16 | 161 → 164 |
| ECE | 9 → 3 | 0 → 0 | 15 → 9 | 25 → 28 |

## Lựa chọn sửa lịch Excel

So sánh các buổi Excel bị dịch ở lượt có hai phương án hợp lệ. Độ lệch là tổng khoảng cách giữa tiết bắt đầu cũ và mới trên lưới tuần. Chưa có chứng minh tối ưu toàn cục về số buổi bị dịch.

### F292 · 99/100 lượt có thêm lựa chọn

| Ưu tiên | Độ lệch TB | Đổi ngày TB | Buổi muộn TB | Cuối tuần TB |
|---|---:|---:|---:|---:|
| Chất lượng | 209.46 | 5.89 | 4.31 | 2.60 |
| Gần giờ Excel | 144.73 | 4.29 | 4.19 | 1.81 |

## Kiểm tra bổ sung

- Test · 0 lượt gọi CP-SAT, 0 lượt có lần gọi chưa kết luận, 0 lượt có nghiệm chưa chứng minh tối ưu.
- F52 · 0 lượt gọi CP-SAT, 0 lượt có lần gọi chưa kết luận, 0 lượt có nghiệm chưa chứng minh tối ưu.
- F292 · 100 lượt gọi CP-SAT, 0 lượt có lần gọi chưa kết luận, 3 lượt có nghiệm chưa chứng minh tối ưu.
- ECE · 0 lượt gọi CP-SAT, 0 lượt có lần gọi chưa kết luận, 0 lượt có nghiệm chưa chứng minh tối ưu.

Đối chứng một lượt trên dữ liệu vừa nhập, chỉ dùng giờ đã xác nhận và ứng viên được duyệt. Đây là phép thử trực tiếp trên bộ giải chung, tách riêng khỏi ma trận mô phỏng.

- Test · 0/30 buổi mục tiêu hoàn thành.
- F52 · 0/16 buổi mục tiêu hoàn thành.
- F292 · 0/70 buổi mục tiêu hoàn thành.
- ECE · 0/1 buổi mục tiêu hoàn thành.

File runs.csv chứa từng lượt của ma trận chính. seconds là thời gian lập lịch. pipeline gồm cả bước chuẩn bị, sinh giờ rảnh và kiểm tra các phương án trên bản sao. Số biến và ràng buộc là tổng qua các lần gọi CP-SAT trong một lượt. candidateStarts và feasibleStarts đếm các cặp nhóm GV và giờ bắt đầu trước và sau lọc lịch cố định, cộng qua các mô hình được dựng. Không dùng các số này làm số lớp.

## Chạy lại trên Windows

Đặt bốn tệp trong Downloads. Chọn thư mục kết quả mới để tránh ghi đè log. Chạy lệnh đầu tại bản P6, sau đó chạy các lệnh còn lại tại bản P8, cùng thư mục kết quả. Mốc P6 dùng thuật toán trước cải tiến chất lượng và lựa chọn lịch gần giờ Excel.

```powershell
py -X utf8 test/acceptance/schedule_benchmark.py --seeds 0:5 --output work/repeat/baseline.jsonl
py -X utf8 test/acceptance/schedule_benchmark.py --scenario rebuild --output work/repeat/rebuild.jsonl
py -X utf8 test/acceptance/schedule_benchmark.py --scenario fill --output work/repeat/fill.jsonl
py -X utf8 test/acceptance/schedule_benchmark.py --scenario preview --output work/repeat/preview.jsonl
py -X utf8 test/acceptance/schedule_benchmark.py --scenario confirmed --seeds 0:1 --output work/repeat/confirmed.jsonl
py -X utf8 test/acceptance/schedule_report.py work/repeat
```
