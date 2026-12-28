# -*- coding: utf-8 -*-
"""Sinh va doc khuon MAU THOI KHOA BIEU 27 cot (A..AA) theo dung cau truc file
thuc 'Giảng dạy cho FATE & BJS' (FATE.TKB.HK1 2026-2027).

Dung cho tab 'Mẫu thời khóa biểu':
  - Khong sua gi -> tai ngay khuon mau trong (.xlsx) ve tu dien tren Excel.
  - Sua tay truc tiep tren bang web -> xuat ra file .xlsx dung du lieu vua sua,
    giu nguyen 3 tang tieu de, dong bang o, dropdown va format Text cho cot SDT.
  - File xuat ra nap lai qua 'Nhap tu Excel' (fate_import.read_rows) khop 100%.
"""

import io
import re

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import fate_import

DEFAULT_SEMESTER_LABEL = "HỌC KỲ 1 NĂM HỌC 2026-2027"
MAIN_SHEET_NAME = "Giảng dạy cho FATE & BJS"

TEMPLATE_COLUMNS = [
    {"key": "tt", "col": "A", "group": "", "label": "TT", "width": 6},
    {"key": "courseCode", "col": "B", "group": "", "label": "Mã học phần", "width": 13},
    {"key": "courseName", "col": "C", "group": "", "label": "Tên học phần", "width": 32},
    {"key": "credits", "col": "D", "group": "", "label": "Số tín chỉ", "width": 9},
    {"key": "classCode", "col": "E", "group": "", "label": "Mã lớp học phần", "width": 14},
    {"key": "soTiet", "col": "F", "group": "", "label": "Số tiết", "width": 9},
    {"key": "ltCredits", "col": "G", "group": "Phân bổ TC", "label": "Lý thuyết", "width": 10},
    {"key": "thCredits", "col": "H", "group": "Phân bổ TC", "label": "Thực hành", "width": 10},
    {"key": "cohort", "col": "I", "group": "", "label": "Khóa", "width": 11},
    {"key": "program", "col": "J", "group": "", "label": "CTĐT", "width": 13},
    {"key": "expectedStudents", "col": "K", "group": "", "label": "Số SV theo lớp học phần dự kiến", "width": 13},
    {"key": "thu", "col": "L", "group": "Thời gian", "label": "Thứ", "width": 8},
    {"key": "tietDau", "col": "M", "group": "Thời gian", "label": "Tiết đầu", "width": 9},
    {"key": "tietCuoi", "col": "N", "group": "Thời gian", "label": "Tiết cuối", "width": 9},
    {"key": "teacherTitle", "col": "O", "group": "Giảng viên", "label": "Học hàm, học vị", "width": 13},
    {"key": "teacherName", "col": "P", "group": "Giảng viên", "label": "Họ và tên", "width": 24},
    {"key": "teacherOrg", "col": "Q", "group": "Giảng viên", "label": "Cơ quan công tác", "width": 28},
    {"key": "teacherEmail", "col": "R", "group": "Giảng viên", "label": "Email", "width": 24},
    {"key": "teacherPhone", "col": "S", "group": "Giảng viên", "label": "Số điện thoại", "width": 15},
    {"key": "teachingHoursLt", "col": "T", "group": "Số giờ dạy", "label": "Lý thuyết", "width": 10},
    {"key": "teachingHoursTh", "col": "U", "group": "Số giờ dạy", "label": "Thực hành", "width": 10},
    {"key": "location", "col": "V", "group": "", "label": "Địa điểm giảng dạy\n(Hòa Lạc/Mỹ Đình)", "width": 15},
    {"key": "teachingMode", "col": "W", "group": "", "label": "Hình thức giảng dạy\n(Trực tuyến/ trực tiếp, kết hợp LMS)", "width": 15},
    {"key": "language", "col": "X", "group": "", "label": "Ngôn ngữ giảng dạy", "width": 13},
    {"key": "otherRequirements", "col": "Y", "group": "", "label": "Yêu cầu khác", "width": 22},
    {"key": "notes", "col": "Z", "group": "", "label": "Ghi chú", "width": 26},
    {"key": "coordinatorOverride", "col": "AA", "group": "", "label": "Giảng viên điều phối học phần", "width": 22},
]

_COL_KEYS = tuple(c["key"] for c in TEMPLATE_COLUMNS)
_INT_OR_FLOAT_KEYS = frozenset({
    "credits", "soTiet", "ltCredits", "thCredits",
    "expectedStudents", "teachingHoursLt", "teachingHoursTh",
})
_SINGLE_INT_KEYS = frozenset({"thu", "tietDau", "tietCuoi"})

SAMPLE_ROWS = [
    {
        "tt": "1", "courseCode": "HIS1001", "courseName": "Lịch sử Đảng Cộng sản Việt Nam",
        "credits": "2", "classCode": "HIS1001", "soTiet": "",
        "ltCredits": "28", "thCredits": "4", "cohort": "VJU2025", "program": "FTH",
        "expectedStudents": "40", "thu": "4", "tietDau": "6", "tietCuoi": "9",
        "teacherTitle": "", "teacherName": "Phòng Đào tạo điều phối",
        "teacherOrg": "Phòng Đào tạo điều phối", "teacherEmail": "", "teacherPhone": "",
        "teachingHoursLt": "", "teachingHoursTh": "",
        "location": "Hòa Lạc", "teachingMode": "Trực tiếp", "language": "Tiếng Việt",
        "otherRequirements": "", "notes": "", "coordinatorOverride": "",
    },
    {
        "tt": "2", "courseCode": "FTH2002", "courseName": "Sinh học người",
        "credits": "2", "classCode": "FTH2002", "soTiet": "2",
        "ltCredits": "30", "thCredits": "0", "cohort": "VJU2025", "program": "FTH",
        "expectedStudents": "40", "thu": "", "tietDau": "", "tietCuoi": "",
        "teacherTitle": "PGS.TS.", "teacherName": "Nguyễn Đình Thắng",
        "teacherOrg": "Trường Đại học Việt Nhật", "teacherEmail": "nd.thang@vju.ac.vn", "teacherPhone": "",
        "teachingHoursLt": "15", "teachingHoursTh": "0",
        "location": "Hòa Lạc", "teachingMode": "Trực tiếp", "language": "Tiếng Việt",
        "otherRequirements": "", "notes": "Ví dụ lớp chưa chốt giờ (hệ thống tự xếp) + đồng giảng ở dòng dưới",
        "coordinatorOverride": "",
    },
    {
        "tt": "", "courseCode": "", "courseName": "",
        "credits": "", "classCode": "", "soTiet": "",
        "ltCredits": "", "thCredits": "", "cohort": "", "program": "",
        "expectedStudents": "", "thu": "", "tietDau": "", "tietCuoi": "",
        "teacherTitle": "TS.", "teacherName": "Đặng Minh Hiếu",
        "teacherOrg": "Trường Đại học Việt Nhật", "teacherEmail": "dm.hieu@vju.ac.vn", "teacherPhone": "",
        "teachingHoursLt": "15", "teachingHoursTh": "0",
        "location": "Hòa Lạc", "teachingMode": "Trực tiếp", "language": "Tiếng Việt",
        "otherRequirements": "", "notes": "", "coordinatorOverride": "",
    },
    {
        "tt": "3", "courseCode": "SAS2007", "courseName": "Sinh học tế bào",
        "credits": "2", "classCode": "SAS2007", "soTiet": "3",
        "ltCredits": "20", "thCredits": "20", "cohort": "VJU2025", "program": "FTH",
        "expectedStudents": "40", "thu": "", "tietDau": "", "tietCuoi": "",
        "teacherTitle": "TS.", "teacherName": "Đặng Minh Hiếu",
        "teacherOrg": "Trường Đại học Việt Nhật", "teacherEmail": "dm.hieu@vju.ac.vn", "teacherPhone": "",
        "teachingHoursLt": "20", "teachingHoursTh": "20",
        "location": "Hòa Lạc", "teachingMode": "Trực tiếp", "language": "Tiếng Việt",
        "otherRequirements": "", "notes": "", "coordinatorOverride": "",
    },
    {
        "tt": "4", "courseCode": "AET2014", "courseName": "Nhập môn lập trình",
        "credits": "2", "classCode": "AET2014-6", "soTiet": "",
        "ltCredits": "15", "thCredits": "30", "cohort": "VJU2025", "program": "FTH+ESAS",
        "expectedStudents": "60", "thu": "6", "tietDau": "6", "tietCuoi": "9",
        "teacherTitle": "ThS.", "teacherName": "Đinh Đức Mạnh",
        "teacherOrg": "Trường ĐH FPT", "teacherEmail": "manh.dev.2010@gmail.com", "teacherPhone": "",
        "teachingHoursLt": "15", "teachingHoursTh": "30",
        "location": "Hòa Lạc", "teachingMode": "Trực tiếp", "language": "Tiếng Việt",
        "otherRequirements": "", "notes": "Ví dụ lớp ghép nhiều CTĐT (FTH+ESAS) và GV thỉnh giảng",
        "coordinatorOverride": "",
    },
    {
        "tt": "5", "courseCode": "MJM3005", "courseName": "An toàn lao động",
        "credits": "2", "classCode": "MJM3005", "soTiet": "",
        "ltCredits": "20", "thCredits": "20", "cohort": "VJU2025", "program": "MJM",
        "expectedStudents": "47", "thu": "6", "tietDau": "2", "tietCuoi": "5",
        "teacherTitle": "PGS. TS.", "teacherName": "Nguyễn Như Tùng",
        "teacherOrg": "Trường Quốc Tế, ĐHQGHN", "teacherEmail": "tungnn@vnu.edu.vn", "teacherPhone": "0988480490",
        "teachingHoursLt": "20", "teachingHoursTh": "20",
        "location": "Hòa Lạc", "teachingMode": "Trực tiếp", "language": "Tiếng Việt",
        "otherRequirements": "", "notes": "Thực hành tại PTN của chương trình MJM",
        "coordinatorOverride": "",
    },
]


def _short_semester(semester_label):
    """'HỌC KỲ 1 NĂM HỌC 2026-2027' -> 'HK1 năm 2026-2027'."""
    s = " ".join(str(semester_label or "").split())
    m = re.search(r"(?:học\s*kỳ|hk)\s*(\d+).*?(\d{4}\s*[-–]\s*\d{4})", s, re.I)
    if m:
        return f"HK{m.group(1)} năm {m.group(2).replace(' ', '')}"
    return s or "HK hiện tại"


def _excel_cell_value(key, raw):
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    if key == "teacherPhone":
        return s  # giu nguyen dang chuoi de khong mat so 0 dau
    if key in _INT_OR_FLOAT_KEYS:
        try:
            f = float(s.replace(",", "."))
            return int(f) if f.is_integer() else f
        except ValueError:
            return s
    if key in _SINGLE_INT_KEYS:
        if re.fullmatch(r"\d+", s):
            return int(s)
        return s  # giu nguyen '2\n5' hoac '7 (online)'
    return s


def _row_has_content(row):
    if not isinstance(row, dict):
        return False
    return any(str(row.get(k) or "").strip() for k in _COL_KEYS)


def _thin_border():
    side = Side(style="thin", color="FFCBD5E1")
    return Border(left=side, right=side, top=side, bottom=side)


def _header_border():
    side = Side(style="thin", color="FF94A3B8")
    return Border(left=side, right=side, top=side, bottom=side)


def _build_main_sheet(ws, rows, semester_label):
    ws.title = MAIN_SHEET_NAME
    sem = " ".join(str(semester_label or DEFAULT_SEMESTER_LABEL).split()) or DEFAULT_SEMESTER_LABEL
    sem_short = _short_semester(sem)

    # --- Quoc hieu & Tieu de (dong 1-3) ---
    ws.merge_cells("B1:N2")
    ws["B1"] = "TRƯỜNG ĐẠI HỌC VIỆT NHẬT\nKHOA CÔNG NGHỆ VÀ KỸ THUẬT TIÊN TIẾN"
    ws["B1"].font = Font(bold=True, size=11)
    ws["B1"].alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws.merge_cells("T1:Y2")
    ws["T1"] = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập – Tự do – Hạnh phúc"
    ws["T1"].font = Font(bold=True, size=11)
    ws["T1"].alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws.merge_cells("A3:AA3")
    ws["A3"] = f"THỜI KHÓA BIỂU {sem}".strip()
    ws["A3"].font = Font(bold=True, size=13)
    ws["A3"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 20
    ws.row_dimensions[2].height = 20
    ws.row_dimensions[3].height = 26
    ws.row_dimensions[4].height = 8

    # --- Tieu de 3 tang (dong 5-7), dung 27 cot A..AA ---
    hdr_fill = PatternFill("solid", fgColor="FFF1F5F9")
    sub_fill = PatternFill("solid", fgColor="FFE2E8F0")
    hdr_font = Font(bold=True, size=10)
    sub_font = Font(bold=True, size=9)
    hdr_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    h_border = _header_border()

    single_cols = [
        (1, "TT"), (2, "Mã học phần"), (3, "Tên học phần"), (4, "Số tín chỉ"),
        (5, "Mã lớp học phần"), (6, "Số tiết"),
        (9, "Khóa"), (10, "CTĐT"), (11, "Số SV theo lớp học phần dự kiến"),
        (22, "Địa điểm giảng dạy\n(Hòa Lạc/Mỹ Đình)"),
        (23, "Hình thức giảng dạy\n(Trực tuyến/ trực tiếp, kết hợp LMS)"),
        (24, "Ngôn ngữ giảng dạy"), (25, "Yêu cầu khác"), (26, "Ghi chú"),
        (27, "Giảng viên điều phối học phần"),
    ]
    for col_idx, text in single_cols:
        ws.merge_cells(start_row=5, start_column=col_idx, end_row=7, end_column=col_idx)
        c = ws.cell(row=5, column=col_idx, value=text)
        c.font = hdr_font

    # Nhom Phan bo TC (G5:H6) -> G7, H7
    ws.merge_cells("G5:H6")
    ws["G5"] = "Phân bổ TC"
    ws["G5"].font = hdr_font
    ws["G7"], ws["H7"] = "Lý thuyết", "Thực hành"

    # Nhom Thoi gian (L5:N6) -> L7, M7, N7
    ws.merge_cells("L5:N6")
    ws["L5"] = "Thời gian"
    ws["L5"].font = hdr_font
    ws["L7"], ws["M7"], ws["N7"] = "Thứ", "Tiết đầu", "Tiết cuối"

    # Nhom Giang vien (O5:S5, O6:S6) -> O7..S7
    ws.merge_cells("O5:S5")
    ws["O5"] = "Giảng viên phụ trách"
    ws["O5"].font = hdr_font
    ws.merge_cells("O6:S6")
    ws["O6"] = sem_short
    ws["O6"].font = sub_font
    for col_idx, lbl in ((15, "Học hàm, học vị"), (16, "Họ và tên"), (17, "Cơ quan công tác"),
                         (18, "Email"), (19, "Số điện thoại")):
        ws.cell(row=7, column=col_idx, value=lbl)

    # Nhom So gio day (T5:U6) -> T7, U7
    ws.merge_cells("T5:U6")
    ws["T5"] = "Số giờ dạy"
    ws["T5"].font = hdr_font
    ws["T7"], ws["U7"] = "Lý thuyết", "Thực hành"

    for r in (5, 6, 7):
        ws.row_dimensions[r].height = 20 if r != 7 else 24
        for c_idx in range(1, 28):
            cell = ws.cell(row=r, column=c_idx)
            cell.alignment = hdr_align
            cell.border = h_border
            if r == 7 and c_idx in (7, 8, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21):
                cell.font = sub_font
                cell.fill = sub_fill
            else:
                cell.fill = hdr_fill

    # --- Du lieu (bat dau tu dong 8) ---
    data_border = _thin_border()
    data_font = Font(size=10)
    align_left = Alignment(horizontal="left", vertical="center", wrap_text=True)
    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    center_keys = {"tt", "courseCode", "credits", "classCode", "soTiet", "ltCredits",
                   "thCredits", "cohort", "program", "expectedStudents", "thu",
                   "tietDau", "tietCuoi", "teachingHoursLt", "teachingHoursTh"}

    clean_rows = [r for r in (rows or []) if _row_has_content(r)]
    first_data_row = 8
    total_rows_to_style = max(len(clean_rows), 25)

    for i, rdata in enumerate(clean_rows):
        excel_r = first_data_row + i
        for c_idx, col_def in enumerate(TEMPLATE_COLUMNS, start=1):
            key = col_def["key"]
            val = _excel_cell_value(key, rdata.get(key))
            cell = ws.cell(row=excel_r, column=c_idx, value=val)
            cell.font = data_font
            cell.border = data_border
            cell.alignment = align_center if key in center_keys else align_left
            if key == "teacherPhone":
                cell.number_format = "@"
            if key == "soTiet" and val is not None:
                cell.font = Font(size=10, color="FFB91C1C", bold=True)

    # Neu bang co du lieu, them dong tong tin chi (=SUM) o cuoi - fate_import tu bo qua dong nay
    if clean_rows:
        sum_r = first_data_row + len(clean_rows)
        sum_cell = ws.cell(row=sum_r, column=4, value=f"=SUM(D{first_data_row}:D{sum_r - 1})")
        sum_cell.font = Font(bold=True, size=10)
        sum_cell.alignment = align_center
        for c_idx in range(1, 28):
            c = ws.cell(row=sum_r, column=c_idx)
            c.border = data_border
            c.fill = PatternFill("solid", fgColor="FFF8FAFC")
    else:
        # Khuon trong: ke khung san 25 dong de nguoi dung mo Excel go thang luon
        for i in range(total_rows_to_style):
            excel_r = first_data_row + i
            ws.row_dimensions[excel_r].height = 22
            for c_idx, col_def in enumerate(TEMPLATE_COLUMNS, start=1):
                cell = ws.cell(row=excel_r, column=c_idx)
                cell.font = data_font
                cell.border = data_border
                cell.alignment = align_center if col_def["key"] in center_keys else align_left
                if col_def["key"] == "teacherPhone":
                    cell.number_format = "@"

    # Dropdown Data Validation cho 3 cot hay go lech (Dia diem / Hinh thuc / Ngon ngu)
    last_dv_row = first_data_row + max(len(clean_rows) + 40, 100)
    dv_loc = DataValidation(type="list", formula1='"Hòa Lạc,Mỹ Đình,Online"', allow_blank=True)
    dv_mode = DataValidation(type="list", formula1='"Trực tiếp,Online,LMS,Kết hợp"', allow_blank=True)
    dv_lang = DataValidation(type="list", formula1='"Tiếng Việt,Tiếng Anh,Tiếng Nhật"', allow_blank=True)
    for dv, col_let in ((dv_loc, "V"), (dv_mode, "W"), (dv_lang, "X")):
        ws.add_data_validation(dv)
        dv.add(f"{col_let}{first_data_row}:{col_let}{last_dv_row}")

    for c_idx, col_def in enumerate(TEMPLATE_COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(c_idx)].width = col_def["width"]
    ws.freeze_panes = "D8"


def _build_stats_sheet(wb, rows):
    ws = wb.create_sheet("Thống kê số lớp HP")
    headers = ["Stt", "Tên học phần", "Số lớp học phần", "Sĩ số dự kiến/ lớp", "Ghi chú (CTĐT & Khóa)", "GV điều phối"]
    ws.append(headers)
    hdr_fill = PatternFill("solid", fgColor="FFF1F5F9")
    for c_idx in range(1, len(headers) + 1):
        c = ws.cell(row=1, column=c_idx)
        c.font = Font(bold=True, size=10)
        c.fill = hdr_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    grouped = {}
    order = []
    for r in (rows or []):
        name = str(r.get("courseName") or "").strip()
        if not name:
            continue
        key = name.lower()
        if key not in grouped:
            grouped[key] = {"name": name, "count": 0, "sv": None, "progs": [], "coord": ""}
            order.append(key)
        g = grouped[key]
        g["count"] += 1
        sv = _excel_cell_value("expectedStudents", r.get("expectedStudents"))
        if isinstance(sv, (int, float)) and (g["sv"] is None or sv > g["sv"]):
            g["sv"] = int(sv)
        tag = " ".join(x for x in (str(r.get("program") or "").strip(), str(r.get("cohort") or "").strip()) if x)
        if tag and tag not in g["progs"]:
            g["progs"].append(tag)
        coord = str(r.get("coordinatorOverride") or "").strip()
        if coord and not g["coord"]:
            g["coord"] = coord

    for idx, key in enumerate(order, start=1):
        g = grouped[key]
        ws.append([idx, g["name"], g["count"], g["sv"], ", ".join(g["progs"]), g["coord"]])

    for col_let, w in zip("ABCDEF", (6, 36, 16, 18, 36, 22)):
        ws.column_dimensions[col_let].width = w
    ws.freeze_panes = "A2"


def _build_guide_sheet(wb):
    ws = wb.create_sheet("Hướng dẫn")
    ws.append(["Cột Excel", "Bắt buộc?", "Quy ước nhập để nạp vào VJU-Calendar khớp 100%"])
    hdr_fill = PatternFill("solid", fgColor="FFF1F5F9")
    for c_idx in range(1, 4):
        c = ws.cell(row=1, column=c_idx)
        c.font = Font(bold=True, size=10)
        c.fill = hdr_fill

    items = [
        ("B — Mã học phần", "Nên có", "VD: FTH2002, CSE3003, AET2014. Dùng gom các lớp cùng môn học."),
        ("C — Tên học phần", "Bắt buộc", "Tên đầy đủ của học phần. Đổi tên sang môn mới thì không kế thừa dữ liệu dòng trên."),
        ("E — Mã lớp học phần", "Bắt buộc", "Duy nhất theo từng lớp (VD: AET2014-1, AET2014-2)."),
        ("F — Số tiết", "Khi tự xếp", "Số tiết/buổi (VD: 2, 3, 4) cho các lớp chưa chốt giờ (L–N để trống)."),
        ("G, H — Phân bổ TC (LT / TH)", "Nên có", "Số tiết lý thuyết / thực hành theo khung CTĐT."),
        ("I, J — Khóa & CTĐT", "Nên có", "Khóa: VJU2026..VJU2022; CTĐT: BCSE, FTH, ESAS, MJM, ECE, ESCT, BICA, BJS (ghép nhiều ngành: FTH+ESAS)."),
        ("L, M, N — Thứ / Tiết đầu / Tiết cuối", "Tùy chọn", "Thứ = 2..7 hoặc 8 (CN). Để trống cả 3 ô nếu muốn hệ thống tự xếp. Nhiều buổi/tuần: xuống dòng trong ô (Alt+Enter)."),
        ("O..S — Thông tin giảng viên", "Nên có", "Cơ quan ghi 'Trường Đại học Việt Nhật' = GV cơ hữu; đơn vị khác = thỉnh giảng. Để trống hoặc ghi 'Phòng Đào tạo điều phối' nếu chưa phân công."),
        ("Đồng giảng (nhiều GV 1 lớp)", "Quy ước", "Cách 1: ghi các tên cách nhau dấu phẩy trong ô P. Cách 2: thêm 1 dòng ngay dưới, ĐỂ TRỐNG Mã HP / Tên HP / Mã lớp và chỉ điền thông tin GV phụ."),
        ("V, W, X — Địa điểm / Hình thức / Ngôn ngữ", "Nên có", "Chọn trực tiếp từ dropdown có sẵn (Hòa Lạc / Mỹ Đình / Online; Trực tiếp / Online / LMS / Kết hợp)."),
        ("Giữ nguyên dòng tiêu đề 5–7", "Lưu ý", "Không xóa hoặc đổi tên nhãn ở các dòng tiêu đề 5–7 của sheet 'Giảng dạy cho FATE & BJS' để nạp lại vào hệ thống tự động."),
    ]
    for row in items:
        ws.append(list(row))
    for col_let, w in zip("ABC", (34, 14, 78)):
        ws.column_dimensions[col_let].width = w
    ws.freeze_panes = "A2"


def build_fate_template_workbook(rows=None, semester_label=DEFAULT_SEMESTER_LABEL, include_examples=False):
    """Tao workbook .xlsx 27 cot 'Giảng dạy cho FATE & BJS' + 2 sheet phu."""
    effective_rows = rows if (rows and any(_row_has_content(r) for r in rows)) else (
        SAMPLE_ROWS if include_examples else []
    )
    wb = openpyxl.Workbook()
    _build_main_sheet(wb.active, effective_rows, semester_label)
    _build_stats_sheet(wb, effective_rows)
    _build_guide_sheet(wb)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _s(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _parsed_rows_to_template_rows(parsed_rows):
    """Chuyen ket qua fate_import.read_rows()['rows'] sang danh sach dong 27 cot
    de sua truc tiep tren giao dien 'Mau thoi khoa bieu'."""
    out = []
    for idx, r in enumerate(parsed_rows, start=1):
        day = r.get("day")
        thu_str = "" if day is None else ("8" if day == 6 else str(day + 2))
        main_row = {
            "tt": str(idx),
            "courseCode": _s(r.get("courseCode")),
            "courseName": _s(r.get("courseName")),
            "credits": _s(r.get("credits")),
            "classCode": _s(r.get("classCode")),
            "soTiet": _s(r.get("soTiet")),
            "ltCredits": _s(r.get("ltCredits")),
            "thCredits": _s(r.get("thCredits")),
            "cohort": _s(r.get("cohort")),
            "program": _s(r.get("program")),
            "expectedStudents": _s(r.get("expectedStudents")),
            "thu": thu_str,
            "tietDau": _s(r.get("periodStart")),
            "tietCuoi": _s(r.get("periodEnd")),
            "teacherTitle": _s(r.get("teacherTitle")),
            "teacherName": "" if r.get("chuaPhanCong") and r.get("teacherName") == "(Chưa phân công)" else _s(r.get("teacherName")),
            "teacherOrg": _s(r.get("teacherOrg")),
            "teacherEmail": _s(r.get("teacherEmail")),
            "teacherPhone": _s(r.get("teacherPhone")),
            "teachingHoursLt": _s(r.get("teachingHoursLt")),
            "teachingHoursTh": _s(r.get("teachingHoursTh")),
            "location": _s(r.get("location")),
            "teachingMode": _s(r.get("teachingMode")),
            "language": _s(r.get("language")),
            "otherRequirements": _s(r.get("otherRequirements")),
            "notes": _s(r.get("notes")),
            "coordinatorOverride": _s(r.get("coordinatorOverride")),
        }
        out.append(main_row)
        # Mo rong GV dong giang thanh dong phu ngay duoi dung quy uoc FATE
        co_names = r.get("coTeacherNames") or []
        co_orgs = r.get("coTeacherOrgs") or []
        co_emails = r.get("coTeacherEmails") or []
        co_phones = r.get("coTeacherPhones") or []
        for j, cname in enumerate(co_names):
            out.append({
                **{k: "" for k in _COL_KEYS},
                "thu": thu_str,
                "tietDau": _s(r.get("periodStart")),
                "tietCuoi": _s(r.get("periodEnd")),
                "teacherName": _s(cname),
                "teacherOrg": _s(co_orgs[j] if j < len(co_orgs) and co_orgs[j] else r.get("teacherOrg")),
                "teacherEmail": _s(co_emails[j] if j < len(co_emails) else ""),
                "teacherPhone": _s(co_phones[j] if j < len(co_phones) else ""),
                "location": _s(r.get("location")),
                "teachingMode": _s(r.get("teachingMode")),
                "language": _s(r.get("language")),
            })
    return out


def parse_workbook_to_template_rows(source):
    """Doc bat ky file .xlsx hop le nao (bang FATE, HK2, luoi .luoi.xlsx) thanh
    cac dong 27 cot cho trang 'Mau thoi khoa bieu'."""
    result, err = fate_import.read_rows(source)
    if err:
        return None, err
    return {
        "sheet": result["sheet"],
        "rows": _parsed_rows_to_template_rows(result["rows"]),
        "warningsCount": len(result.get("warnings") or []),
    }, None


def classes_to_template_rows(classes, clear_times=False):
    """Chuyen danh sach lop dang co trong he thong (build_classes_list) sang
    cac dong 27 cot de dung lam khung mau."""
    out = []
    for idx, cls in enumerate(classes or [], start=1):
        nhom = cls.get("teachers") or []
        first_t = nhom[0] if nhom else {}
        day = None if clear_times else cls.get("day")
        thu_str = "" if day is None else ("8" if day == 6 else str(day + 2))
        p_start = "" if clear_times else _s(cls.get("periodStart"))
        p_end = "" if clear_times else _s(cls.get("periodEnd"))
        so_tiet = "" if cls.get("durationAssumed") else _s(cls.get("duration"))
        tname = first_t.get("name") or cls.get("teacherNameRaw") or cls.get("teacherName") or ""
        if tname == "(Chưa phân công)":
            tname = ""

        out.append({
            "tt": str(idx),
            "courseCode": _s(cls.get("courseCode")),
            "courseName": _s(cls.get("courseName")),
            "credits": _s(cls.get("credits")),
            "classCode": _s(cls.get("classCode")),
            "soTiet": so_tiet,
            "ltCredits": _s(cls.get("ltCredits")),
            "thCredits": _s(cls.get("thCredits")),
            "cohort": _s(cls.get("cohort")),
            "program": _s(cls.get("programName") or cls.get("program")),
            "expectedStudents": _s(cls.get("expectedStudents")),
            "thu": thu_str,
            "tietDau": p_start,
            "tietCuoi": p_end,
            "teacherTitle": _s(first_t.get("title") or cls.get("teacherTitle")),
            "teacherName": _s(tname),
            "teacherOrg": _s(first_t.get("org") or cls.get("teacherOrg")),
            "teacherEmail": _s(first_t.get("email") or cls.get("teacherEmail")),
            "teacherPhone": _s(first_t.get("phone") or cls.get("teacherPhone")),
            "teachingHoursLt": _s(cls.get("teachingHoursLt")),
            "teachingHoursTh": _s(cls.get("teachingHoursTh")),
            "location": _s(cls.get("location")),
            "teachingMode": _s(cls.get("teachingMode")),
            "language": _s(cls.get("language")),
            "otherRequirements": _s(cls.get("otherRequirements")),
            "notes": _s(cls.get("notes")),
            "coordinatorOverride": _s(cls.get("coordinatorOverride")),
        })
        for extra_t in nhom[1:]:
            out.append({
                **{k: "" for k in _COL_KEYS},
                "thu": thu_str,
                "tietDau": p_start,
                "tietCuoi": p_end,
                "teacherTitle": _s(extra_t.get("title")),
                "teacherName": _s(extra_t.get("name")),
                "teacherOrg": _s(extra_t.get("org") or cls.get("teacherOrg")),
                "teacherEmail": _s(extra_t.get("email")),
                "teacherPhone": _s(extra_t.get("phone")),
                "location": _s(cls.get("location")),
                "teachingMode": _s(cls.get("teachingMode")),
                "language": _s(cls.get("language")),
            })
    return out
