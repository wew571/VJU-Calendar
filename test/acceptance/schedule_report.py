"""Summarize separate benchmark logs without dropping partial runs or failed seeds."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from math import ceil
from pathlib import Path
from statistics import mean, median

from schedule_benchmark import NAMES, FILES

SCENARIOS = {"fill": "Giữ giờ Excel", "rebuild": "Xếp lại", "preview": "Cho phép đổi giờ"}


def read(path):
    return [json.loads(row) for row in path.read_text(encoding="utf8").splitlines() if row.strip()]


def group(rows, count):
    groups = defaultdict(list)
    for x in rows:
        groups[x["file"], x["scenario"]].append(x)
    for name in NAMES:
        for scenario in SCENARIOS:
            if sorted(x["seed"] for x in groups[name, scenario]) != list(range(count)):
                raise ValueError(f"Missing or repeated seed for {name}/{scenario}")
    return groups


def extent(rows, field):
    values = [x[field] for x in rows if field in x]
    if not values:
        return "—"
    return str(min(values)) if min(values) == max(values) else f"{min(values)}–{max(values)}"


def render(folder, count=100):
    rows = [x for scenario in SCENARIOS for x in read(folder / f"{scenario}.jsonl")]
    groups = group(rows, count)
    baseline = group(read(folder / "baseline.jsonl"), 5)
    lines = ["# Độ ổn định xếp lịch P6–P8", "",
             f"{len(rows)} lượt trên bản sao của 4 file, seed từ 0 đến {count - 1}. "
             "Mỗi lượt gọi bộ lập lịch một lần, không lấy kết quả tốt nhất của nhiều lượt. "
             "Giờ rảnh là dữ liệu mô phỏng. Một lượt đạt khi mọi buổi mục tiêu có cả giờ và giảng viên, "
             "đồng thời qua kiểm tra độc lập. Mỗi buổi thiếu cả hai chỉ tính một lần.", "",
             "Thời gian tính bằng giây, đo từ lúc vào đến lúc ra khỏi plan_joint. "
             "P95 là giá trị thứ 95 khi sắp 100 lượt tăng dần. Không tính nhập file, HTTP, kiểm tra sau giải hoặc ghi DB. "
             "Có chạy kiểm thử khác cùng máy nên thời gian chỉ có tính tham khảo.", "",
             "DSATUR có thứ tự cố định. Seed thay đổi CP-SAT khi cần gọi và phần sinh giờ rảnh bổ sung. "
             "Tối đa 4 worker CP-SAT, ngân sách tìm lịch 10 giây mỗi lượt. "
             "Đây là phép đo lặp trên cùng đầu vào, không phải 100 bộ dữ liệu độc lập.", ""]
    for name, filename in zip(NAMES, FILES):
        lines.append(f"- {name} — {filename}")
    for scenario, title in SCENARIOS.items():
        lines += ["", f"## {title}", "",
                  "| File | Đạt | Đủ cả hai / mục tiêu | Xếp giờ mới | Phân công mới | Dịch | TB | P50 | P95 | Max | Lượt lỗi |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for name in NAMES:
            g = groups[name, scenario]
            times = sorted(x["seconds"] for x in g)
            lines.append(f"| {name} | {sum(x['ok'] for x in g)}/{count} | {extent(g,'completed')}/{extent(g,'total')} "
                         f"| {extent(g,'scheduled')} | {extent(g,'assigned')} | {extent(g,'moves')} "
                         f"| {mean(times):.3f} | {median(times):.3f} | {times[ceil(.95*len(g))-1]:.3f} "
                         f"| {max(times):.3f} | {sum(bool(x['errors']) for x in g)} |")
        failures = Counter((r["file"], k, v) for r in rows if r["scenario"] == scenario
                           for k, v in r.get("reasons", {}).items())
        for (name, code, cause), n in failures.items():
            lines += ["", f"{name} · {code} · {cause} · {n} lượt còn chờ."]
    lines += ["", "## Chất lượng khi xếp lại", "",
              "Trước → sau, trung bình 5 seed đầu giống nhau. Đếm trên cả lịch, gồm cả buổi cố định. "
              "Mốc trước là P6, cùng bộ đọc Excel và cùng cách sinh giờ rảnh. "
              "Chi phí mềm dùng 12 điểm cho buổi cuối tuần, 6 điểm cho buổi muộn, "
              "3 điểm cho ngày dạy của một giảng viên và 1 điểm cho mỗi tiết trống. "
              "Buổi muộn có tiết 10 trở đi. Tiết trống nằm giữa tiết dạy đầu và cuối ngày, kể cả khoảng nghỉ trên lưới. "
              "Ngày dạy tính riêng từng giảng viên rồi cộng lại.", "",
              "| File | Buổi muộn | Cuối tuần | Tiết trống | Ngày dạy |", "|---|---:|---:|---:|---:|"]
    for name in NAMES:
        a = baseline[name, "rebuild"]
        b = [x for x in groups[name, "rebuild"] if x["seed"] < 5 and not x["errors"]]
        if b:
            pairs = [f"{mean(x[k] for x in a):g} → {mean(x[k] for x in b):g}"
                     for k in ("late", "weekends", "gaps", "days")]
            lines.append(f"| {name} | " + " | ".join(pairs) + " |")
    lines += ["", "## Lựa chọn sửa lịch Excel", "",
              "So sánh các buổi Excel bị dịch ở lượt có hai phương án hợp lệ. "
              "Độ lệch là tổng khoảng cách giữa tiết bắt đầu cũ và mới trên lưới tuần. "
              "Chưa có chứng minh tối ưu toàn cục về số buổi bị dịch.", ""]
    for name in NAMES:
        options = [r["comparison"] for r in groups[name, "preview"] if r.get("comparison") and not r["errors"]]
        if options:
            lines += [f"### {name} · {len(options)}/{count} lượt có thêm lựa chọn", "",
                      "| Ưu tiên | Độ lệch TB | Đổi ngày TB | Buổi muộn TB | Cuối tuần TB |", "|---|---:|---:|---:|---:|"]
            for key, title in (("primary", "Chất lượng"), ("closer", "Gần giờ Excel")):
                values = [f"{mean(o[key][k] for o in options):.2f}" for k in ("distance","dayChanges","late","weekends")]
                lines.append(f"| {title} | " + " | ".join(values) + " |")
    lines += ["", "## Kiểm tra bổ sung", ""]
    for name in NAMES:
        g = groups[name, "preview"]
        lines.append(f"- {name} · {sum(bool(x.get('cpCalls')) for x in g)} lượt gọi CP-SAT, "
                     f"{sum('UNKNOWN' in x.get('cpStatuses', []) for x in g)} lượt có lần gọi chưa kết luận, "
                     f"{sum('FEASIBLE' in x.get('cpStatuses', []) for x in g)} lượt có nghiệm chưa chứng minh tối ưu.")
    if (folder / "confirmed.jsonl").exists():
        lines += ["", "Đối chứng một lượt trên dữ liệu vừa nhập, chỉ dùng giờ đã xác nhận và ứng viên được duyệt. "
                  "Đây là phép thử trực tiếp trên bộ giải chung, tách riêng khỏi ma trận mô phỏng.", ""]
        for row in read(folder / "confirmed.jsonl"):
            lines.append(f"- {row['file']} · {row.get('completed','—')}/{row.get('total','—')} buổi mục tiêu hoàn thành.")
    lines += ["", "File runs.csv chứa từng lượt của ma trận chính. seconds là thời gian lập lịch. "
              "pipeline gồm cả bước chuẩn bị, sinh giờ rảnh và kiểm tra các phương án trên bản sao. "
              "Số biến và ràng buộc là tổng qua các lần gọi CP-SAT trong một lượt. "
              "candidateStarts và feasibleStarts đếm các cặp nhóm GV và giờ bắt đầu trước và sau lọc lịch cố định, "
              "cộng qua các mô hình được dựng. Không dùng các số này làm số lớp."]
    lines += ["", "## Chạy lại trên Windows", "",
              "Đặt bốn tệp trong Downloads. Chọn thư mục kết quả mới để tránh ghi đè log. "
              "Chạy lệnh đầu tại bản P6, sau đó chạy các lệnh còn lại tại bản P8, cùng thư mục kết quả. "
              "Mốc P6 dùng thuật toán trước cải tiến chất lượng và lựa chọn lịch gần giờ Excel.", "",
              "```powershell",
              "py -X utf8 test/acceptance/schedule_benchmark.py --seeds 0:5 --output work/repeat/baseline.jsonl",
              "py -X utf8 test/acceptance/schedule_benchmark.py --scenario rebuild --output work/repeat/rebuild.jsonl",
              "py -X utf8 test/acceptance/schedule_benchmark.py --scenario fill --output work/repeat/fill.jsonl",
              "py -X utf8 test/acceptance/schedule_benchmark.py --scenario preview --output work/repeat/preview.jsonl",
              "py -X utf8 test/acceptance/schedule_benchmark.py --scenario confirmed --seeds 0:1 --output work/repeat/confirmed.jsonl",
              "py -X utf8 test/acceptance/schedule_report.py work/repeat",
              "```"]
    (folder / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    with (folder / "runs.csv").open("w", newline="", encoding="utf-8-sig") as out:
        keys = list(dict.fromkeys(k for row in rows for k in row))
        writer = csv.DictWriter(out, fieldnames=keys)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list,dict)) else v
                             for k,v in row.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--count", type=int, default=100)
    args = parser.parse_args()
    render(args.folder, args.count)
