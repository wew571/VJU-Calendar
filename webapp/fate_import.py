# -*- coding: utf-8 -*-
"""Doc file ke hoach giang day (Excel) ra cac DONG CHUAN HOA de nap vao form
"Du lieu hoc phan".

Doc file cho FORM: lay DU 29 cot ma bang mirror dang hien (ma HP, so TC, khoa,
so SV, email, SDT, dia diem, hinh thuc, ngon ngu, ghi chu...), de giao vu nap
file cu vao roi sua tiep nhu tu go tay. (Truoc day con mot duong doc thu hai
chi lay ~12 cot cho rieng thuat toan - scheduler_core.load_real_fate_data - da
bo, nay chi con MOT duong doc file duy nhat la module nay.)

Module nay CHI doc va chuan hoa - khong dung toi Flask, khong dung toi STATE.
Viec dung du lieu nhap tay tu cac dong nay do domain/excel_rows.py lam, bang
chinh cac ham ma endpoint nhap tay dung (domain/sections.py:
validate_section_body va domain/time_rules.py: apply_section_time), de du lieu
import ra khong khac gi du lieu go tay.
"""
import re
from domain.teaching_weeks import parse_week
import unicodedata

import openpyxl

from app_config import CONFIG

# KHONG con import scheduler_core: cho duy nhat dung den no la _parse_time_text()
# cho cot text tu do - cot do da bo han. Module nay gio doc Excel thuan tuy.

# O ten GV co the ghi NHIEU nguoi dong giang, ngan boi dau phay HOAC xuong dong.
# Chi dung cho o email/SDT; ten nguoi phai tach bang _split_names (ngoac).
_NAME_SPLIT_RE = re.compile(r"[,\n]")

# Ghi chu "(...)" dinh sau ten - cat bo de ban ghi GV sach VA de cung mot nguoi
# ghi kem ghi chu khac nhau van gop lam mot: file that co "TS. Ta Quang Ngoc
# (tro giang)" ben canh "TS. Ta Quang Ngoc", "TS. Hai (Thu 2 buoi sang va chieu)".
# Khong cat thi mot nguoi tach lam hai va het phat hien duoc ho trung lich voi
# chinh minh - dung cai gia ma cong cu nay ton tai de tim.
_TEN_GHI_CHU_RE = re.compile(r"\s*\([^)]*\)\s*$")

# Cac o "GV" thuc ra la ghi chu dieu phoi, khong phai mot con nguoi cu the:
# "Phong Dao tao dieu phoi", "JLE dieu phoi"...
#
# KHONG duoc chi quet chu "dieu phoi": trong file that co o ghi
# "TS. Ta Quang Ngoc (dieu phoi)" - la NGUOI THAT kem ghi chu, quet thô se bo oan
# ca mot lop. Phan biet bang hoc ham/hoc vi: co TS./ThS./PGS/GS thi la nguoi.
_COORD_RE = re.compile(r"điều phối|chưa có|chưa phân|tbd|n/a", re.IGNORECASE)
_PERSON_TITLE_RE = re.compile(r"\b(gs|pgs|ts|ths|cn|bs|kts|ks|kỹ sư|dr|prof)\b\.?", re.IGNORECASE)
# Manh CHI co hoc ham/hoc vi, khong co ten nguoi.
_CHI_HOC_HAM_RE = re.compile(r"^(gs|pgs|ts|ths|cn|bs|kts|ks|dr|prof)(\.\s*(gs|pgs|ts|ths))*\.?$",
                             re.IGNORECASE)
# So thu tu nguoi viet vao dau o ten (HK2 dong 178-185: "1. TS. Pham Hoai Luan").
_SO_THU_TU_RE = re.compile(r"^\d+\s*[.)]\s*")

# O "GV" thuc ra ghi mot DON VI/vai tro chung, khong phai mot ca nhan: "Khoa FATE",
# "GV Thỉnh giảng", "Chuyên gia", "Viện Toán học". Cung ban chat voi "Phòng Đào tạo
# điều phối" (_COORD_RE) nen phai xu ly nhu nhau: coi la CHUA PHAN CONG.
#
# Chi khop khi tu don vi o DAU o, KHONG co hoc ham/hoc vi, va o ngan (<=4 tu) -
# de khong bat oan nguoi that: "TS. Nguyễn Đăng Khoa" co chu "khoa" nhung co hoc vi
# va chu do khong o dau; "Chuyên gia Nguyễn Văn A" thi dai hon 4 tu.
_DON_VI_RE = re.compile(
    r"^(khoa|phòng|viện|trung tâm|bộ môn|ban|gv|giảng viên|chuyên gia|nhóm|tổ)\b",
    re.IGNORECASE)


def khoa_gv(name):
    """KHOA de gop hai ban ghi giang vien lam MOT nguoi. Bo hoc ham/hoc vi, so
    thu tu, dau cau; gop khoang trang; bo hoa/thuong; dua ve NFC.

    Vi sao khong lay nguyen ten lam khoa: file that ghi cung mot nguoi nhieu kieu
    - "PGS.TS. Nguyễn Đình Thắng" / "PGS. TS. Nguyễn Đình Thắng" (khac dau cach),
    "Tạ Kim Nhung" / "TS. Tạ Kim Nhung" (co/khong hoc ham). Moi bien the thanh mot
    ban ghi rieng -> he thong khong con thay nguoi do TRUNG LICH VOI CHINH MINH,
    dung cong dung chinh cua cong cu. Do tren file that: HK2 3 cap, HK1 6 cap,
    HK1-2 2 cap.

    KHONG gop theo email: file that co 4 truong hop mot email dung cho HAI nguoi
    khac nhau (loi copy-paste khi nhap), gop theo email se nhap 2 nguoi thanh 1.
    """
    s = _SO_THU_TU_RE.sub("", _chuan(name))
    s = _PERSON_TITLE_RE.sub(" ", s)
    return " ".join(re.sub(r"[.,;:()\-–]", " ", s).split())


def _split_names(cell):
    """Tach o ten GV thanh danh sach NGUOI. Ngan boi dau phay/xuong dong, nhung
    KHONG tach ben trong ngoac va bo cac manh chi co ghi chu.

    File that (HK2 dong 188) ghi:
        "TS. Bui Huy Kien
         ThS. Nguyen Tien Dat
         (Nhung, IoT, Robotic)"
    Tach tho theo dau phay/xuong dong ra 5 manh, trong do ba manh "(Nhung",
    "IoT", "Robotic)" khong phai nguoi. Truoc day vo hai vi chi nguoi DAU duoc
    dung; nay ca nhom deu thanh GV that co rang buoc lich nen phai loc cho dung.
    """
    parts, buf, sau = [], [], 0
    for ch in cell or "":
        if ch == "(":
            sau += 1
        elif ch == ")":
            sau = max(0, sau - 1)
        if ch in ",\n" and sau == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))

    out, hoc_ham_le = [], ""
    for p in parts:
        p = " ".join(p.split())
        if not p or p.startswith("("):
            continue  # manh chi la ghi chu chuyen mon, khong phai mot con nguoi
        # So thu tu nguoi nhap them vao ("1. TS. Pham Hoai Luan") khong phai mot
        # phan cua ten - de lai thi ban ghi nay khong gop voi cac dong ghi ten
        # khong danh so.
        p = _SO_THU_TU_RE.sub("", p)
        p = _TEN_GHI_CHU_RE.sub("", p).strip()
        if not p:
            continue
        # O ghi "TS, Nomura" (dau phay thay cho dau cham sau hoc vi - HK2 dong
        # 215): tach ra thi "TS" thanh mot "nguoi" rieng con "Nomura" thanh nguoi
        # thu hai. Manh chi co hoc ham/hoc vi thi ghep vao ten NGAY SAU.
        if _CHI_HOC_HAM_RE.match(p):
            hoc_ham_le = p if p.endswith(".") else p + "."
            continue
        out.append(f"{hoc_ham_le} {p}".strip() if hoc_ham_le else p)
        hoc_ham_le = ""
    return out


def _is_placeholder(cell):
    """True khi o ten GV thuc ra la don vi/vai tro chung chu khong phai ca nhan."""
    if _PERSON_TITLE_RE.search(cell):
        return False  # co hoc ham/hoc vi -> la nguoi that (co the kem ghi chu)
    if _COORD_RE.search(cell):
        return True
    return bool(_DON_VI_RE.match(cell)) and len(cell.split()) <= 4


def _text(v):
    if v is None:
        return ""
    s = str(v).strip()
    return "" if s.lower() in ("none", "nan") else s


def _chuan(s):
    """Chuan hoa ten de so sanh: gop moi khoang trang/xuong dong lam mot, bo hoa
    thuong, dua dau tieng Viet ve dang NFC. Ten hoc phan trong file co ca xuong
    dong giua chung ("Tieng Nhat so cap 1\\n(Du kien chia lam 4 lop...").

    NFC vi cung mot chu ("Khóa") co the duoc luu o hai dang Unicode khac nhau
    tuy cong cu tao file - so sanh nhan cot ma khong chuan hoa thi hai dang do
    khong khop nhau."""
    return unicodedata.normalize("NFC", " ".join(str(s or "").split()).lower())


# --- Nhan dien COT theo NHAN o hang tieu de --------------------------------
#
# Ban dau module nay map cot theo VI TRI co dinh, chon bang TEN SHEET. Da vo:
# file "FATE.TKB.HK1 2026-2027-2.xlsx" giu cau truc HK1 (co cot "TT" o dau, co
# block "GV ky truoc de doi chieu") nhung sheet duoc doi ten thanh "FATE" ->
# khop vao layout HK2 -> LECH DUNG 1 COT tu dau den cuoi (ma hoc phan thanh ten
# hoc phan, GV ky truoc thanh GV ky nay, dia diem thanh ngon ngu...) va doc tu
# dong 6 nen 2 dong tieu de bi nap thanh lop.
#
# Ten sheet va vi tri cot deu do giao vu sua moi ky, khong on dinh. NHAN cot thi
# on dinh (van la "Mã lớp học phần", "Tiết đầu"...) -> doc theo nhan.
#
# Moi cot duoc xet bang mot DUONG DAN nhan (labels tu hang tieu de tren cung
# xuong hang duoi cung), vi rieng nhan la KHONG du de phan biet:
#   "Lý thuyết" duoi "Phân bổ TC"  -> so tin chi ly thuyet
#   "Lý thuyết" duoi "Số giờ dạy"  -> so gio day ly thuyet
#   "Họ và tên" duoi "HK1 năm 2025-2026 (để đối chiếu)" -> GV KY TRUOC
_PREV_MARK_RE = re.compile(r"đối chiếu|năm ngoái|năm trước|kỳ trước|hk trước")
_LB_NAME_RE = re.compile(r"^(họ và tên|họ tên|tên gv|tên giảng viên)")
_LB_ORG_RE = re.compile(r"^(đơn vị|cơ quan) công tác")


def _hien_tai(path):
    """True khi duong dan nhan KHONG mang dau hieu 'du lieu ky truoc, de doi
    chieu' - de khong lay GV/gio cua ky truoc lam cua ky nay."""
    return not _PREV_MARK_RE.search(path)


# (ten_truong, dieu_kien(nhan_la, duong_dan)) - xet theo thu tu, cot khop rule
# nao truoc thi thuoc truong do. Truong khong tim thay cot nao thi de None va se
# ra rong trong form (giao vu dien sau), dung nhu khi thieu cot truoc day.
_COLUMN_RULES = (
    ("courseCode", lambda leaf, path: leaf == "mã học phần"),
    ("courseName", lambda leaf, path: leaf == "tên học phần"),
    ("credits", lambda leaf, path: leaf == "số tín chỉ"),
    ("classCode", lambda leaf, path: leaf == "mã lớp học phần"),
    # SO TIET MOI BUOI, do giao vu ghi thang trong file (cot ngay sau "Mã lớp học
    # phần"). Khop CHINH XAC de khong an nham "số tín chỉ" / "số giờ dạy" / "số SV";
    # "tiết đầu"/"tiết cuối" ben khoi Thoi gian cung khong dinh vi khac la.
    #
    # Cot nay MOI co: trong 5 file that chi FATE.TKB.HK1 2026-2027 (1).xlsx co no.
    # Khong co cot -> layout["soTiet"] = None -> col() tra None -> quay ve suy ra
    # (xem domain/excel_rows.doan_so_tiet). Nen file cu van nap binh thuong.
    ("soTiet", lambda leaf, path: leaf == "số tiết"),
    ("ltCredits", lambda leaf, path: leaf == "lý thuyết" and "phân bổ" in path),
    ("thCredits", lambda leaf, path: leaf == "thực hành" and "phân bổ" in path),
    ("weekPattern", lambda leaf, path: leaf in ("tuần", "tuần học", "tuần giảng dạy", "weeks")),
    ("cohort", lambda leaf, path: leaf == "khóa"),
    ("program", lambda leaf, path: leaf == "ctđt"),
    ("expectedStudents", lambda leaf, path: leaf.startswith("số sv")),
    ("timeText", lambda leaf, path: re.fullmatch(r"thời gian\s*\(thứ\s*,\s*tiết\)", leaf)),
    ("thu", lambda leaf, path: leaf == "thứ"),
    ("tietDau", lambda leaf, path: leaf == "tiết đầu"),
    ("tietCuoi", lambda leaf, path: leaf == "tiết cuối"),
    ("teachingHoursLt", lambda leaf, path: leaf == "lý thuyết" and "số giờ" in path),
    ("teachingHoursTh", lambda leaf, path: leaf == "thực hành" and "số giờ" in path),
    ("teacherTitle", lambda leaf, path: leaf.startswith("học hàm") and _hien_tai(path)),
    ("teacherName", lambda leaf, path: _LB_NAME_RE.match(leaf) and _hien_tai(path)),
    ("teacherOrg", lambda leaf, path: _LB_ORG_RE.match(leaf) and _hien_tai(path)),
    ("teacherEmail", lambda leaf, path: leaf.startswith("email") and _hien_tai(path)),
    ("teacherPhone", lambda leaf, path: leaf in ("số điện thoại", "sđt", "điện thoại") and _hien_tai(path)),
    ("prevTeacherName", lambda leaf, path: _LB_NAME_RE.match(leaf) and not _hien_tai(path)),
    ("prevTeacherOrg", lambda leaf, path: _LB_ORG_RE.match(leaf) and not _hien_tai(path)),
    ("location", lambda leaf, path: leaf.startswith("địa điểm")),
    ("teachingMode", lambda leaf, path: leaf.startswith("hình thức")),
    ("language", lambda leaf, path: leaf.startswith("ngôn ngữ")),
    ("otherRequirements", lambda leaf, path: leaf.startswith("yêu cầu khác") or leaf.startswith("đề xuất")),
    ("notes", lambda leaf, path: leaf.startswith("ghi chú") or leaf.startswith("phụ trách nhập điểm")),
    ("coordinatorOverride", lambda leaf, path: "điều phối" in leaf and ("giảng viên" in leaf or leaf.startswith("gv"))),
    ("roomType", lambda leaf, path: leaf == "loại phòng"),
    ("gridCell", lambda leaf, path: leaf == "ô lưới"),
)

FIELDS = tuple(dict.fromkeys(f for f, _ in _COLUMN_RULES))

# Cot BAT BUOC phai tim thay, kem nhan de bao loi cho nguoi dung. Thieu mot
# trong so nay thi khong phai bang du lieu hoc phan (vd sheet "Thống kê số lớp
# HP" cung co cot "Mã học phần") -> bao loi thay vi nap ra du lieu rac.
_REQUIRED = (
    ("courseName", "Tên học phần"),
    ("classCode", "Mã lớp học phần"),
    ("teacherName", "Họ và tên giảng viên"),
)

# Trong block thong tin GV, khi CO NHIEU cot cung khop mot truong (file HK1 co
# hai cap "Họ và tên / Đơn vị công tác": ky truoc va ky nay) thi lay cot BEN
# PHAI. Dau hieu chinh de loai cot ky truoc van la _PREV_MARK_RE; day chi la
# luoi do thu hai cho truong hop file khong ghi "(để đối chiếu)" nua - theo
# khuon file that, du lieu de doi chieu nam BEN TRAI, du lieu ky nay ben phai.
_TEACHER_FIELDS = frozenset({
    "teacherTitle", "teacherName", "teacherOrg", "teacherEmail", "teacherPhone",
})

# Nhan hay gap o hang tieu de - dung de nhan ra "hang nay chi gom nhan, chua
# phai du lieu" (xem _header_bottom).
_HEADER_LABEL_RE = re.compile(
    r"^(tt|stt|mã |tên |số |phân bổ|lý thuyết|thực hành|tự học|khóa|ctđt|thời gian"
    r"|thứ|tiết |họ |đơn vị|cơ quan|học hàm|email|sđt|điện thoại|địa điểm|hình thức"
    r"|ngôn ngữ|yêu cầu|ghi chú|đề xuất|phụ trách|giảng viên|gv |trạng thái)"
)

_HEADER_SCAN_ROWS = 20  # so dong dau file de tim hang tieu de
_HEADER_MAX_DEPTH = 3   # tieu de sau nhat da gap: 3 hang (nhom / nhom con / la)


def _find_header_top(sh):
    """Hang tieu de TREN CUNG = hang co o ghi dung "Mã học phần" (cot dau tien
    cua bang o ca hai khuon file da gap). None neu khong thay."""
    for r in range(1, min(sh.max_row, _HEADER_SCAN_ROWS) + 1):
        for c in range(1, sh.max_column + 1):
            if _chuan(sh.cell(row=r, column=c).value) == "mã học phần":
                return r
    return None


def _is_label_row(sh, r):
    """True khi hang chi gom NHAN: khong o nao la so, va co it nhat 3 nhan quen
    biet. Dong du lieu luon co so (so tin chi, so SV, thu, tiet...) nen day la
    ranh gioi du chac giua vung tieu de va vung du lieu."""
    dem = 0
    for c in range(1, sh.max_column + 1):
        v = sh.cell(row=r, column=c).value
        if v is None:
            continue
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return False
        if _HEADER_LABEL_RE.match(_chuan(v)):
            dem += 1
    return dem >= 3


def _header_bottom(sh, top):
    """Hang tieu de DUOI CUNG (hang nhan la). Lay xa nhat trong hai dau hieu:

      - o gop DOC bat dau tu hang `top` (file that gop "Số tín chỉ" D5:D7...);
      - hang chi gom nhan nam ngay duoi (file do CHINH webapp xuat ra khong gop
        o nao ca - xem fate_export.py - nhung van co hang nhan la o duoi).

    Can ca hai vi moi dau hieu rieng le deu thieu voi mot trong hai loai file.
    """
    bottom = top
    for mr in sh.merged_cells.ranges:
        if mr.min_row == top:
            bottom = max(bottom, mr.max_row)
    for r in range(top + 1, min(top + _HEADER_MAX_DEPTH, sh.max_row) + 1):
        if _is_label_row(sh, r):
            bottom = max(bottom, r)
    return min(bottom, top + _HEADER_MAX_DEPTH)


def _label_grid(sh, top, bottom):
    """Luoi nhan da chuan hoa cua vung tieu de [top..bottom] x [moi cot]."""
    ncol = sh.max_column
    grid = [[_chuan(sh.cell(row=r, column=c).value) for c in range(1, ncol + 1)]
            for r in range(top, bottom + 1)]

    # Bung o gop: openpyxl chi tra gia tri o o goc tren-trai, phan con lai None.
    for mr in sh.merged_cells.ranges:
        if mr.max_row < top or mr.min_row > bottom:
            continue
        val = _chuan(sh.cell(row=mr.min_row, column=mr.min_col).value)
        if not val:
            continue
        for r in range(max(mr.min_row, top), min(mr.max_row, bottom) + 1):
            for c in range(mr.min_col, min(mr.max_col, ncol) + 1):
                grid[r - top][c - 1] = val

    # Nhan NHOM co the chi ghi o o dau nhom, cac o sau de trong ma KHONG gop o
    # (file webapp xuat ra la vay) -> keo nhan sang phai.
    # Chi lam voi cac hang NHOM, KHONG lam voi hang nhan la duoi cung: o trong o
    # hang do nghia la "cot nay khong co nhan rieng", keo sang se de nhan cua
    # cot khac len (nhan "Thực hành" tran sang cot "Khóa").
    for i in range(len(grid) - 1):
        for c in range(1, ncol):
            if grid[i][c] or not grid[i][c - 1]:
                continue
            # Chi keo trong pham vi mot nhom cha: hang tren cung khong co cha nen
            # keo tu do, hang duoi chi keo khi o ben trai CUNG cha voi o nay.
            if i == 0 or grid[i - 1][c] == grid[i - 1][c - 1]:
                grid[i][c] = grid[i][c - 1]
    return grid


def read_layout(sh):
    """Doc ban do COT -> truong cua form tu chinh hang tieu de cua sheet.

    Tra ve dict {ten_truong: chi_so_cot_0based | None} kem "firstDataRow" va
    "headerRows"; None neu sheet khong co hang tieu de nhan ra duoc.

    Khoa dat trung ten field trong body JSON cua POST /api/manual/section, de
    app.py chi viec chuyen tiep.
    """
    top = _find_header_top(sh)
    if top is None:
        return None
    bottom = _header_bottom(sh, top)
    grid = _label_grid(sh, top, bottom)

    layout = dict.fromkeys(FIELDS)
    layout["firstDataRow"] = bottom + 1
    layout["headerRows"] = (top, bottom)
    for c in range(len(grid[0])):
        labels = [grid[r][c] for r in range(len(grid))]
        leaf = next((l for l in reversed(labels) if l), "")
        if not leaf:
            continue
        # Duong dan nhan tu tren xuong, bo cac nhan lap lai lien tiep do bung o
        # gop doc ("Số tín chỉ | Số tín chỉ | Số tín chỉ").
        path_parts = []
        for l in labels:
            if l and (not path_parts or path_parts[-1] != l):
                path_parts.append(l)
        path = " | ".join(path_parts)
        for field, khop in _COLUMN_RULES:
            if not khop(leaf, path):
                continue
            if layout[field] is None or field in _TEACHER_FIELDS:
                layout[field] = c
            break
    return layout


def _missing_required(layout):
    """Nhan cua cac cot bat buoc ma khong tim thay trong hang tieu de."""
    thieu = [nhan for field, nhan in _REQUIRED if layout.get(field) is None]
    # Nguon gio DUY NHAT: 3 cot cau truc. Thieu chung thi ca file khong lop nao co
    # gio - bao loi ngay o buoc xem truoc con hon nap ra 300 lop deu "chua co gio".
    if any(layout.get(k) is None for k in ("thu", "tietDau", "tietCuoi")):
        thieu.append("Thời gian (Thứ / Tiết đầu / Tiết cuối)")
    return thieu


def detect_sheet(wb):
    """Chon sheet du lieu va doc ban do cot cua no -> (ten_sheet, layout, loi).

    Uu tien sheet co chu "FATE" trong ten: file that con co sheet cua khoa khac
    ("Giảng dạy cho BJS") va cac sheet phu ("Thống kê số lớp HP", "HP ở MĐ cần
    thực hành...") - nhung sheet do CUNG co cot "Mã học phần"/"Tên học phần" nen
    khong loc theo ten thi rat de doc dung sheet sai.
    """
    uu_tien = [n for n in wb.sheetnames if "fate" in _chuan(n)]
    da_thu = []
    for name in uu_tien or wb.sheetnames:
        layout = read_layout(wb[name])
        if layout is None:
            da_thu.append((name, "không thấy hàng tiêu đề nào có ô “Mã học phần”"))
            continue
        thieu = _missing_required(layout)
        if not thieu:
            return name, layout, None
        da_thu.append((name, "thiếu cột " + ", ".join(f"“{t}”" for t in thieu)))

    chi_tiet = "; ".join(f"sheet “{n}”: {ly_do}" for n, ly_do in da_thu)
    return None, None, (
        "Không tìm thấy bảng dữ liệu học phần trong file. "
        + (chi_tiet or "File không có sheet nào.")
        + ". Cần một sheet có hàng tiêu đề với các cột “Mã học phần”, "
        "“Tên học phần”, “Mã lớp học phần”, “Họ và tên giảng viên” và "
        "“Thứ / Tiết đầu / Tiết cuối”."
    )


def _num(v):
    """Excel tra ve float cho moi so (2.0, 20.0). Tra ve int khi tron, float khi
    le, None khi o rong hoac khong phai so."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v) if float(v).is_integer() else float(v)
    s = str(v).strip().replace(",", ".")
    if not s:
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    return int(f) if f.is_integer() else f


def _nums(v):
    """Doc mot o THOI GIAN co the chua NHIEU gia tri, moi gia tri mot dong.

    File that ghi kieu: Thu='2\\n2', Tiet dau='2\\n6', Tiet cuoi='5\\n9'
    -> hai buoi: Thu 2 tiet 2-5 VA Thu 2 tiet 6-9.

    Ham _num() cu tra None cho chuoi nhu vay (float('2\\n2') loi), lam 68 dong o
    HK1 va 61 dong o HK2 MAT SACH gio va bi danh nham la "de he thong tu xep".
    """
    if v is None:
        return []
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        n = _num(v)
        return [] if n is None else [n]
    out = []
    for phan in re.split(r"[\n,;/]", str(v)):
        n = _num(phan)
        if n is not None:
            out.append(n)
    return out


def _split_aligned(cell, n):
    """Tach o co the ghi NHIEU gia tri (email/SDT cua dong dong giang, vd
    "a@x, b@x, c@x" cho 3 nguoi) thanh DUNG n phan, theo vi tri.

    Tra ve [] khi so phan khong bang n: luc do khong biet phan nao cua ai, doan
    bua se gan email cua nguoi nay cho nguoi khac - tha de trong de giao vu dien.
    """
    parts = [p.strip() for p in _NAME_SPLIT_RE.split(cell or "") if p.strip()]
    return parts if len(parts) == n else []


def _phan(ds, k):
    """Phan tu thu k, "" neu khong co - o file that so email thuong khong khop so
    nguoi trong o ten."""
    return ds[k] if ds and k < len(ds) else ""


def parse_time_sources(row, columns, excel_row):
    """Structured cells define meetings. Legacy free text is for review only."""
    cells, raw = {}, {}
    for key in ("thu", "tietDau", "tietCuoi", "timeText"):
        idx = columns.get(key)
        if idx is not None and idx < len(row):
            raw[key] = _text(row[idx])
            cells[key] = f"{openpyxl.utils.get_column_letter(idx + 1)}{excel_row}"
    warnings = []

    def warn(message):
        warnings.append({"row": excel_row, "kind": "time_sources",
                         "detail": f"{', '.join(cells.values())} — {message}"})

    fields = [raw.get(k, "") for k in ("thu", "tietDau", "tietCuoi")]
    # A day annotation belongs to its own meeting, not to the whole row.
    day_tokens = re.split(r"[\n,;/]", fields[0])
    if (len(day_tokens) > 1 and day_tokens[0].lower().startswith("xếp sau ")
            and len(day_tokens) - 1 == len(_nums(fields[1])) == len(_nums(fields[2]))):
        warn(f"Ghi chú trước danh sách ngày: {day_tokens.pop(0)}")
        fields[0] = "\n".join(day_tokens)
    online = [bool(re.search(r"\(online\)\s*$", token, re.I)) for token in day_tokens]
    fields[0] = re.sub(r"(?<=\d)[ \t]*\(online\)", "", fields[0], flags=re.I)
    parts = [[_num(v) for v in re.split(r"[\n,;/]", field)] if field else [] for field in fields]
    days, starts, ends = parts
    meetings = []
    repeat_review = False
    if any(parts):
        if len(days) > 1 and len(starts) == len(ends) == 1:
            repeat_review = True
            starts, ends = starts * len(days), ends * len(days)
            warn(f"Nhiều ngày cùng khoảng tiết {fields[1]}–{fields[2]}. Xác nhận các buổi trước khi nhập hoặc tách mỗi buổi 1 dòng.")
        if len(days) == 1 and len(starts) == len(ends) > 1:
            days = days * len(starts)
        if not (len(days) == len(starts) == len(ends)) or any(not isinstance(n, int) for col in parts for n in col):
            warn(f"Thiếu hoặc lệch dữ liệu (Thứ='{fields[0]}', Tiết đầu='{fields[1]}', Tiết cuối='{fields[2]}'). Điền đủ 3 ô khớp từng buổi hoặc để trống cả 3 để tự xếp.")
        else:
            items = [(d - 2, a, b) for d, a, b in zip(days, starts, ends)]
            meetings = _hop_le(items)
            online = [online[i % len(online)] for i, item in enumerate(items) if item in meetings]
            if len(meetings) != len(days):
                warn(f"Có buổi ngoài phạm vi {fields}. Kiểm tra lại.")
    text = _chuan(raw.get("timeText"))
    hints = []
    if text:
        for day, start, end in re.findall(
                r"(?:thứ\s*([2-7])|chủ nhật)\s*,?\s*tiết\s*(\d+)\s*[-–—]\s*(\d+)", text):
            hints.extend(_hop_le([(int(day or 8)-2, int(start), int(end))]))
        if not hints or hints != meetings:
            actual = _sessions_label(meetings) if meetings else "chưa có giờ"
            warn(f"Giờ dạng chữ “{text}” chỉ để đối chiếu. Giờ nhập theo cột thứ, tiết là {actual}.")
    return {"repeatReview": repeat_review and bool(meetings), "hasStructured": any(parts),
            "online": online, "meetings": meetings, "preferredMeetings": hints, "sourceCells": cells,
            "warnings": warnings}


_DAY_LABELS_VN = list(CONFIG["calendar"]["dayLabels"])

# Tiet lon nhat con TIN DUOC. He thong khong con chot cung 12 tiet/ngay: app.py noi
# slotsPerDay theo tiet lon nhat gap trong file (file HK1 2026-2027-2 dung tiet 13),
# nen "ngoai pham vi" chi con nghia la gia tri VO LY - gan nhu chac chan go sai.
#
# 16 vi mot ngay hoc toi da la sang (1-5) + chieu (6-10) + toi (11-15); ghi tiet 20
# hay 99 thi khong the la gio hoc that, ma noi slotsPerDay theo do se phong to mo
# hinh solver vo ich (moi tiet x 7 ngay).
MAX_TIET = CONFIG["calendar"]["maxImportedPeriod"]


def _session_label(session):
    day, p_start, p_end = session
    if day is None:
        return "chưa có giờ"
    return f"{_DAY_LABELS_VN[day]}, tiết {p_start}-{p_end}"


def _sessions_label(sessions):
    """Nhan cho CA DANH SACH buoi - mot o gio co the ghi nhieu buoi/tuan, va man
    "Xac nhan gio hoc" phai noi ro moi ben ghi may buoi (truoc day chi hien duoc
    truong hop 1 buoi nen dong nhieu buoi khong bao gio hien ra).

    Buoi vuot pham vi tiet duoc ghi ro NGAY TREN NHAN: giao vu bam chon nguon o
    man do, phai thay truoc hau qua chu khong bam roi moi biet lop mat gio."""
    if not sessions:
        return "không có giờ"
    nhan = " + ".join(_session_label(s) for s in sessions)
    if any(s[2] > MAX_TIET for s in sessions):
        nhan += f" (tiết > {MAX_TIET}, nghi gõ sai — sẽ phải để hệ thống tự xếp)"
    return nhan


def _hop_le(sessions):
    """Bo cac buoi khong dung duoc (thu ngoai 0-6, tiet <1, tiet cuoi < tiet dau).

    Loc NGAY khi doc tung nguon, truoc khi so sanh/chon nguon: co dong ghi rac o
    mot nguon, neu chi loc SAU khi chon thi lop mat sach gio du nguon con lai co
    gio dung.

    CO Y khong loc buoi vuot MAX_TIET o day: gia tri do van phai hien o man "Xac
    nhan gio hoc" de giao vu doi chieu voi file (file HK1-2 dong 280/281 ghi tiet
    11-13). Cho nao chiu no la app._parse_class_time - coi nhu chua co gio."""
    return [s for s in sessions if 0 <= s[0] < CONFIG["calendar"]["numDays"] and s[1] >= 1 and s[2] >= s[1]]


def _gop_gv_phu(rows, chi_so, row, col, teacher_cell):
    """Dua nguoi o DONG GV PHU vao chinh cac dong cua lop ngay tren.

    MOI buoi cua lop deu nhan nguoi nay (`chi_so` la tat ca cac dong ma lop do
    sinh ra): mot nguoi day CA LOP chu khong rieng buoi dau tuan.

    Lop phia tren CHUA phan cong giang vien ma dong duoi moi la nguoi that thi
    nguoi do la GV CHINH, khong phai "dong giang cua mot cho trong" - file that
    co dong ghi "Phong Dao tao dieu phoi" o lop roi ten nguoi that o dong duoi.

    O ten ghi mot DON VI ("Chuyen gia", "JLE dieu phoi") thi khong them ai ca:
    do khong phai mot con nguoi de rang buoc lich, y het _is_placeholder o duong
    thong thuong. Dong do van bi gop (khong tao lop ma), chi la khong co ten nao
    duoc them vao.
    """
    ten = [] if _is_placeholder(teacher_cell) else _split_names(teacher_cell)
    if not ten:
        return []
    email_cell = _text(col(row, "teacherEmail"))
    phone_cell = _text(col(row, "teacherPhone"))
    org_cell = _text(col(row, "teacherOrg"))
    # Cung luat voi duong thong thuong: chi tach email/SDT/don vi khi so luong
    # khop so nguoi, khong thi de trong con hon gan nham cua nguoi nay cho nguoi kia.
    emails = _split_aligned(email_cell, len(ten)) if len(ten) > 1 else []
    phones = _split_aligned(phone_cell, len(ten)) if len(ten) > 1 else []
    orgs = _split_aligned(org_cell, len(ten)) if len(ten) > 1 else []

    def lay(ds, cell, k):
        return _phan(ds, k) if ds else (cell if k == 0 else "")

    for i in chi_so:
        r = rows[i]
        dau = 0
        if r["chuaPhanCong"]:
            r["teacherName"] = ten[0]
            r["chuaPhanCong"] = False
            r["teacherTitle"] = r["teacherTitle"] or _text(col(row, "teacherTitle"))
            r["teacherEmail"] = lay(emails, email_cell, 0)
            r["teacherPhone"] = lay(phones, phone_cell, 0)
            r["teacherOrg"] = lay(orgs, org_cell, 0)
            dau = 1
        for k in range(dau, len(ten)):
            # `base` dung chung MOT list cho moi buoi cua lop, nen dong thu hai
            # tro di se thay ten da co - kiem tra nay giu cho khong them hai lan.
            if ten[k] == r["teacherName"] or ten[k] in r["coTeacherNames"]:
                continue
            r["coTeacherNames"].append(ten[k])
            r["coTeacherEmails"].append(lay(emails, email_cell, k))
            r["coTeacherPhones"].append(lay(phones, phone_cell, k))
            r["coTeacherOrgs"].append(lay(orgs, org_cell, k))
    return ten


def read_rows(source):
    """Doc file Excel -> (ket_qua, loi).

    `source` la duong dan hoac doi tuong file-like (vd stream cua file upload).

    ket_qua = {
      "sheet":       ten sheet da dung,
      "columns":     ban do {ten_truong: cot Excel} da nhan dien tu hang tieu de
                     (de doi chieu khi nghi ngo doc lech cot),
      "rows":        danh sach dong chuan hoa (moi dong = 1 LOP se tao trong form),
      "skipped":     danh sach {row, reason} - dong bi bo qua va vi sao,
      "warnings":    danh sach {row, message} - dong VAN nap nhung co diem can biet,
    }

    Mot dong Excel co the sinh ra NHIEU dong ket qua: khi o thoi gian ghi nhieu
    buoi trong tuan (vd "T2 tiet 1-3, T5 tiet 6-8"), moi buoi la mot lop rieng -
    dung khai niem "1 lop hoc N buoi/tuan = N dong cung Ma lop" ma form dang dung.
    """
    try:
        wb = openpyxl.load_workbook(source, data_only=True)
    except Exception as e:  # file hong / khong phai xlsx
        return None, f"Không đọc được file Excel: {e}"

    sheet_name, layout, err = detect_sheet(wb)
    if err:
        cohort_res = _read_cohort_sheets_workbook(wb)
        if cohort_res is not None:
            wb.close()
            return cohort_res, None
        grid_res = _read_grid_workbook(wb)
        wb.close()
        if grid_res is not None:
            return grid_res, None
        return None, err

    sh = wb[sheet_name]
    first_data_row = layout["firstDataRow"]
    raw_rows = list(sh.iter_rows(min_row=first_data_row, values_only=True))
    has_grid_companion = (
        _chuan(sheet_name) == "du lieu goc"
        and any(_chuan(n) in ("thoi khoa bieu", "thời khóa biểu", "thời khoá biểu") for n in wb.sheetnames)
    )
    if not has_grid_companion:
        wb.close()

    def col(row, key):
        idx = layout.get(key)
        if idx is None or idx >= len(row):
            return None
        return row[idx]

    rows, skipped, warnings = [], [], []
    # Excel gop o theo chieu doc cho cac cot muc hoc phan -> dong sau de trong,
    # phai nho lai gia tri dong truoc.
    carry = {"courseCode": None, "courseName": None, "credits": None,
             "classCode": None, "ltCredits": None, "thCredits": None,
             # "So tiet" nam trong khoi cot muc HOC PHAN (B..G) nen ke thua y het
             # credits/ltCredits: Excel gop o doc, dong duoi de trong va phai nho
             # gia tri dong tren. Vong lap o tren XOA sach carry khi doi TEN hoc
             # phan, nen no khong bao gio tran sang hoc phan khac.
             "soTiet": None}
    # Chi so cac dong ket qua ma LOP gan nhat sinh ra - de dong GV phu ngay duoi
    # biet gop nguoi vao dau (xem khoi "DONG GIANG VIEN PHU" ben duoi).
    chi_so_lop_truoc = []

    for i, row in enumerate(raw_rows):
        excel_row = i + first_data_row

        # Doi TEN hoc phan -> CAT ke thua truoc khi doc dong nay.
        #
        # Excel gop o theo chieu doc cho cac cot muc hoc phan, nen dong sau de
        # trong va phai nho gia tri dong truoc. Nhung co hai tinh huong khac han
        # nhau ma khong duoc gop lam mot:
        #
        #   dong 14-15  "Giai tich 1" / "Giai tich 1"  -> CUNG hoc phan, chi rieng
        #               o "So tin chi" bi gop doc  => PHAI ke thua.
        #   dong  8-9   "Triet hoc Mac-Lenin" / "Tu tuong Ho Chi Minh..." -> HAI
        #               hoc phan KHAC nhau, dong sau bo trong Ma HP/Ma lop/LT/TH
        #               => KHONG duoc ke thua, neu khong se gan nham ma PHI1006 va
        #               so gio 42/6 cua "Triet hoc" sang "Tu tuong Ho Chi Minh".
        #
        # Phan biet bang chinh TEN hoc phan: co ten rieng va KHAC ten dang nho thi
        # la hoc phan moi -> xoa sach cac gia tri dang nho.
        ten_rieng = _text(col(row, "courseName"))
        if ten_rieng and _chuan(ten_rieng) != _chuan(carry["courseName"] or ""):
            for key in carry:
                carry[key] = None

        for key in carry:
            v = col(row, key)
            v = _text(v) if key in ("courseCode", "courseName", "classCode") else _num(v)
            if v not in (None, ""):
                carry[key] = v

        teacher_cell = _text(col(row, "teacherName"))
        # O CUA CHINH dong nay (chua carry) - dung de nhan dien dong co phai mot
        # LOP THAT khong, khi o giang vien bo trong.
        ma_lop_rieng = _text(col(row, "classCode"))
        ten_hp_rieng = _text(col(row, "courseName"))

        # Dong that = co giang vien HOAC co ma lop/ten hoc phan cua rieng no.
        # Hai file deu ~850 dong trong hoan toan o duoi vung du lieu, loc bang
        # dieu kien nay thay vi chi dua vao o giang vien: rat nhieu lop THAT chua
        # phan cong giang vien (o do bo trong hoac ghi ten don vi dieu phoi),
        # nhung van la lop can nap vao form.
        if not (teacher_cell or ma_lop_rieng or ten_hp_rieng):
            continue

        # --- DONG GIANG VIEN PHU: gop vao lop ngay tren, KHONG tao lop moi ---
        #
        # File that ghi giang vien dong giang bang HAI cach. Nhieu ten trong MOT o
        # thi _split_names lo roi; cach thu hai la moi nguoi MOT DONG rieng, chi
        # dien o Ho ten:
        #
        #   r36  VJU2009-1  Sinh hoc 1  Ta Kim Nhung        VJU2026  FTH.ESAS
        #   r37             (trong)     Tran Thi Thanh Hoa  (trong)  (trong)
        #
        # Truoc day r37 thanh MOT LOP RIENG: `carry` cho no muon ma lop va ten hoc
        # phan cua r36, con o Khoa/CTDT bo trong thi khong co gi cho muon nen ra
        # "Chung" khong Khoa. Do tren file HK1 2026-2027: 31 dong nhu vay, sinh ra
        # 43 lop ma. Moi lop ma an THEM MOT PHONG trong AddCumulative, va 12 lop ma
        # khong co gio con duoc solver di xep that - tuc thoi khoa bieu co nhung
        # buoi khong ton tai.
        #
        # Nhan dien: dong khong tu dinh danh duoc (khong ma lop, khong ten hoc phan
        # cua RIENG no), co ten nguoi, va gio hoac BO TRONG hoac TRUNG KHIT lop ngay
        # tren. Do tren file that: 19/31 dong ghi lai dung gio lop tren, 12/31 bo
        # trong, KHONG dong nao ghi gio khac - dieu kien nay khong bo sot ma cung
        # khong nuot mot lop that.
        source = parse_time_sources(row, layout, excel_row)
        week_text = _text(col(row, "weekPattern"))
        note = _text(col(row, "notes"))
        if not week_text and _note_has_week_pattern(note):
            week_text = note
        pattern = parse_week(week_text)
        if pattern == "review":
            warnings.append({"row": excel_row, "kind": "week_review", "detail": week_text[:120]})
        warnings.extend(source["warnings"])
        if not ma_lop_rieng and not ten_hp_rieng and teacher_cell and chi_so_lop_truoc:
            gio_rieng = source["meetings"]
            gio_lop_tren = [(rows[i]["day"], rows[i]["periodStart"], rows[i]["periodEnd"])
                            for i in chi_so_lop_truoc]
            if ((not week_text or (pattern != "review" and rows[chi_so_lop_truoc[0]]["weekPattern"] == pattern))
                    and ((not gio_rieng and not source["hasStructured"]) or gio_rieng == gio_lop_tren)):
                ten_them = _gop_gv_phu(rows, chi_so_lop_truoc, row, col, teacher_cell)
                warnings.append({
                    "row": excel_row, "kind": "gv_dong_giang_dong_rieng",
                    "detail": (f"{', '.join(ten_them)} → đồng giảng của "
                               f"“{carry['classCode'] or carry['courseName'] or '?'}”"
                               if ten_them else
                               f"“{teacher_cell[:40]}” không phải một người — bỏ dòng"),
                })
                continue

        # "Chua phan cong" = chua biet ai day, KHONG phai la ly do bo dong.
        # Van tao lop, chi de trong o giang vien de giao vu gan sau.
        chua_phan_cong = False
        if not teacher_cell:
            chua_phan_cong = True
            warnings.append({"row": excel_row, "kind": "chua_phan_cong", "detail": "(ô giảng viên để trống)"})
        elif _is_placeholder(teacher_cell):
            chua_phan_cong = True
            warnings.append({"row": excel_row, "kind": "chua_phan_cong", "detail": teacher_cell[:60]})

        if not carry["courseName"]:
            # Khong co ten hoc phan o bat ky dong nao phia tren -> lay ma lop lam
            # ten tam de van nap duoc, thay vi vut ca dong di.
            carry["courseName"] = carry["classCode"] or ma_lop_rieng or "(chưa đặt tên học phần)"
            warnings.append({
                "row": excel_row, "kind": "thieu_ten_hoc_phan",
                "detail": f"đặt tạm là “{carry['courseName']}”",
            })

        names = [] if chua_phan_cong else _split_names(teacher_cell)
        if not names:
            # Giu nguyen chu trong file ("Phong Dao tao dieu phoi"...) neu co, con
            # o trong thi ghi ro la chua phan cong.
            names = [teacher_cell.strip() or "(Chưa phân công)"]
            chua_phan_cong = True
        elif len(names) > 1:
            warnings.append({
                "row": excel_row, "kind": "dong_giang",
                "detail": f"{len(names)} người: {', '.join(names)}"[:90],
            })

        # O email/SDT cua dong dong giang ghi nhieu gia tri, khop THEO VI TRI voi
        # danh sach ten. Chi tach khi so luong khop het - xem _split_aligned.
        email_cell = _text(col(row, "teacherEmail"))
        phone_cell = _text(col(row, "teacherPhone"))
        emails = _split_aligned(email_cell, len(names)) if len(names) > 1 else []
        phones = _split_aligned(phone_cell, len(names)) if len(names) > 1 else []
        # DON VI cung phai tach theo vi tri nhu email/SDT. Truoc day KHONG tach:
        # ca nhom nhan nguyen chuoi, ma phan loai co huu/thinh giang doc chinh
        # chuoi do ("Viet Nhat" -> co huu). Dong 243 file HK1-2 ghi
        #   Ho ten: Gota Morota, Hiroyoshi Iwata, Ta Kim Nhung
        #   Don vi: Truong DH Tokyo / Truong DH Tokyo / Truong DH Viet Nhat
        # -> ca ba nhan chuoi co chu "Viet Nhat" nen HAI khach moi DH Tokyo bi
        # xep co huu, roi xuong Giai doan 2 (he thong tu do chon gio cho ho).
        org_cell = _text(col(row, "teacherOrg"))
        orgs = _split_aligned(org_cell, len(names)) if len(names) > 1 else []

        # --- Thoi gian ---
        sessions = source["meetings"]
        if not ma_lop_rieng and ten_hp_rieng and sessions and chi_so_lop_truoc:
            previous = rows[chi_so_lop_truoc[0]]
            if (previous["courseName"] == carry["courseName"] and
                    (previous["day"], previous["periodStart"], previous["periodEnd"]) in sessions):
                warnings.append({"row": excel_row, "kind": "time_sources",
                                 "detail": f"Trùng môn và giờ với dòng {previous['excelRow']}. "
                                           "Giữ riêng để kiểm tra đồng giảng."})
        if not sessions:
            sessions = [(None, None, None)]  # chua co gio -> de thuat toan tu xep
        elif len(sessions) > 1:
            warnings.append({
                "row": excel_row, "kind": "nhieu_buoi",
                "detail": f"{len(sessions)} buổi → {len(sessions)} lớp cùng mã “{carry['classCode'] or '?'}”",
            })

        # Tiet VO LY (> MAX_TIET). Bao tu day (buoc xem truoc) chu khong de
        # app._parse_class_time bao "Thu/Tiet khong hop le" - o luong nap file, loi
        # do lam RUNG CA LOP (mat GV/SV/hoc phan), xem chu thich o _parse_class_time.
        ngoai = [s for s in sessions if s[2] is not None and s[2] > MAX_TIET]
        if ngoai:
            warnings.append({
                "row": excel_row, "kind": "gio_ngoai_pham_vi_tiet",
                "detail": (f"{_sessions_label(ngoai)} — tiết lớn hơn {MAX_TIET} thì "
                           f"không thể là giờ học thật, lớp này chuyển sang "
                           f"“để hệ thống tự xếp”"),
            })

        base = {
            "excelRow": excel_row,
            "weekPattern": pattern, "weekText": week_text,
            "courseCode": carry["courseCode"] or "",
            "courseName": carry["courseName"],
            "credits": carry["credits"],
            "classCode": carry["classCode"] or "",
            # So tiet giao vu ghi thang trong file. None = o trong HOAC ghi thu gi
            # do khong doc ra so ("2 hoặc 3") - `soTietTho` giu nguyen van de
            # domain/excel_rows.py bao ra, thay vi im lang quay ve suy doan.
            "soTiet": carry["soTiet"],
            "soTietTho": _text(col(row, "soTiet")),
            "ltCredits": carry["ltCredits"],
            "thCredits": carry["thCredits"],
            "cohort": _text(col(row, "cohort")),
            "program": _text(col(row, "program")) or "Chung",
            "expectedStudents": _num(col(row, "expectedStudents")),
            "teacherTitle": _text(col(row, "teacherTitle")),
            "teacherName": names[0],
            # Lop chua biet ai day - van nap, giao vu gan giang vien sau trong form.
            "chuaPhanCong": chua_phan_cong,
            # GV dong giang: TUNG NGUOI mot, kem email/SDT cua rieng ho khi tach
            # duoc. app.py tao ban ghi GV that cho ca nhom va dua het vao
            # section["teacher_ids"] - solver ap NoOverlap cho tat ca (xem
            # scheduler_core.solve_*: mot interval, nhieu nguoi).
            "coTeacherNames": names[1:],
            "coTeacherEmails": [_phan(emails, k) for k in range(1, len(names))],
            "coTeacherPhones": [_phan(phones, k) for k in range(1, len(names))],
            "coTeacherOrgs": [_phan(orgs, k) for k in range(1, len(names))],
            "teacherOrg": orgs[0] if orgs else org_cell,
            # Tach duoc thi GV chinh lay phan dau, khong tach duoc thi giu NGUYEN
            # ca o (khong doan bua) - dung nhu truoc day.
            "teacherEmail": emails[0] if emails else email_cell,
            "teacherPhone": phones[0] if phones else phone_cell,
            "teachingHoursLt": _num(col(row, "teachingHoursLt")),
            "teachingHoursTh": _num(col(row, "teachingHoursTh")),
            "location": _text(col(row, "location")),
            "teachingMode": _text(col(row, "teachingMode")),
            "language": _text(col(row, "language")),
            "otherRequirements": _text(col(row, "otherRequirements")),
            "notes": _text(col(row, "notes")),
            "coordinatorOverride": _text(col(row, "coordinatorOverride")),
            "prevTeacherName": _text(col(row, "prevTeacherName")),
            "prevTeacherOrg": _text(col(row, "prevTeacherOrg")),
            "roomType": _text(col(row, "roomType")).upper(),
            "gridCell": _text(col(row, "gridCell")).upper(),
        }

        chi_so_lop_truoc = list(range(len(rows), len(rows) + len(sessions)))
        for index, (day, p_start, p_end) in enumerate(sessions):
            rows.append({
                **base,
                "teachingMode": "Online đồng bộ" if day is not None and source["online"][index] else base["teachingMode"],
                "timeSourceInfo": {"sheet": sheet_name, "row": excel_row, "index": index,
                                   "missingClassAndProgram": not ma_lop_rieng and not _text(col(row, "program")),
                                   "count": len(sessions), "cells": source["sourceCells"],
                                   "repeatReview": source["repeatReview"],
                                   "hints": source["preferredMeetings"]},
                "day": day,
                "periodStart": p_start,
                "periodEnd": p_end,
                # Chua co gio -> bat "de he thong tu xep", dung nghia o cot
                # autoSchedule cua form.
                "autoSchedule": day is None,
                "duration": (p_end - p_start + 1) if (p_start is not None and p_end is not None) else None,
            })

    result = {
        "sheet": sheet_name,
        "columns": {
            f: openpyxl.utils.get_column_letter(layout[f] + 1)
            for f in FIELDS if layout.get(f) is not None
        },
        "rows": rows, "skipped": skipped, "warnings": warnings,
    }
    if has_grid_companion:
        try:
            _overlay_grid_edits(wb, result)
        finally:
            wb.close()
    return result, None


_GRID_PERIOD_RE = re.compile(r"^(?:ti[eế]t|t)?\s*(\d+)(?:\s*$|[\s(\-:])", re.I)
_GRID_DAY_RE = re.compile(r"^(?:th[uứ]\s*|t)([2-7])$", re.I)
_GRID_DAY_WORD_MAP = {
    "thứ hai": 0, "thu hai": 0, "mon": 0, "monday": 0,
    "thứ ba": 1, "thu ba": 1, "tue": 1, "tuesday": 1,
    "thứ tư": 2, "thu tu": 2, "wed": 2, "wednesday": 2,
    "thứ năm": 3, "thu nam": 3, "thu": 3, "thursday": 3,
    "thứ sáu": 4, "thu sau": 4, "fri": 4, "friday": 4,
    "thứ bảy": 5, "thu bay": 5, "sat": 5, "saturday": 5,
    "cn": 6, "chủ nhật": 6, "chu nhat": 6, "sun": 6, "sunday": 6,
}
_GRID_COURSE_CODE_RE = re.compile(r"\(([A-Z]{2,}[A-Z0-9._-]*\d+[A-Z0-9._-]*)\)\s*$")
_GRID_TEACHER_TAG_RE = re.compile(r"\s*\(GV#\d+\)\s*$", re.I)
_GRID_DURATION_LINE_RE = re.compile(r"^(\d+)\s*ti[eế]t(?:\s*[·•\-]\s*(.*))?$", re.I)
_GRID_HC_RE = re.compile(r"×\s*(\d+)")
_GRID_LOC_WARN_RE = re.compile(r"\s*⚠.*$")
_GRID_ICON_RE = re.compile(r"[📌⚠!]+")
_GRID_ROOM_TYPE_RE = re.compile(r"\b(LAB|LT)\b", re.I)
_GRID_CODE_PREFIX_TO_PROGRAM = {
    "FTH": "FTH",
    "ECE": "ECE",
    "BCE": "ECE",
    "CSE": "BCSE",
    "SAS": "ESAS",
    "MJM": "MJM",
    "SCT": "ESCT",
    "IEA": "BICA",
    "JPS": "BJS",
}


def _infer_program_from_code(*codes):
    for code in codes:
        m = re.match(r"^\s*([A-Z]{2,5})\d", str(code or "").strip(), re.I)
        if m:
            prog = _GRID_CODE_PREFIX_TO_PROGRAM.get(m.group(1).upper())
            if prog:
                return prog
    return ""


def _parse_grid_subtitle(sh, header_row):
    """Doc dong mo ta bo loc phia tren hang tieu de (hang 1..header_row-1)
    de lay ngu canh mac dinh: Giang vien, Chuong trinh, Khoa."""
    meta = {"teacher": "", "program": "", "cohort": ""}
    for r in range(1, header_row):
        for c in range(1, min(6, (sh.max_column or 0) + 1)):
            txt = _text(sh.cell(r, c).value)
            if not txt:
                continue
            for seg in re.split(r"\s*[·•|]\s*", txt):
                seg = seg.strip()
                m_gv = re.match(r"^giảng\s*viên\s*:\s*(.+)$", seg, re.I)
                if m_gv and not meta["teacher"]:
                    meta["teacher"] = _GRID_TEACHER_TAG_RE.sub("", m_gv.group(1)).strip()
                m_prog = re.match(r"^(?:chương\s*trình|ctđt)\s*:\s*(.+)$", seg, re.I)
                if m_prog and not meta["program"]:
                    val = m_prog.group(1).strip()
                    if "," not in val:
                        meta["program"] = val
                m_cohort = re.match(r"^kh[oó][aá]\s*:\s*(.+)$", seg, re.I)
                if m_cohort and not meta["cohort"]:
                    val = m_cohort.group(1).strip()
                    if "," not in val:
                        meta["cohort"] = val
    return meta


def _grid_day_index(val):
    s = _chuan(val)
    if s in _GRID_DAY_WORD_MAP:
        return _GRID_DAY_WORD_MAP[s]
    m = _GRID_DAY_RE.match(s)
    return int(m.group(1)) - 2 if m else None


def _parse_grid_cell(text, span_rows, default_teacher="", default_program="", default_cohort=""):
    """Tach noi dung mot o luoi (dinh dang fate_export_luoi._noi_dung_o)."""
    lines = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    if not lines:
        return None

    dong1 = lines[0]
    parts1 = re.split(r"\s*[·•]\s*", dong1, maxsplit=1)
    left1 = parts1[0]
    room_type = ""
    if len(parts1) > 1:
        rm = _GRID_ROOM_TYPE_RE.search(parts1[1])
        if rm:
            room_type = rm.group(1).upper()
    is_pinned = "📌" in left1
    hc_match = _GRID_HC_RE.search(left1)
    hc_count = int(hc_match.group(1)) if hc_match else 0
    class_code = " ".join(_GRID_ICON_RE.sub(" ", _GRID_HC_RE.sub(" ", left1)).split())
    if re.fullmatch(r"#\d+", class_code):
        class_code = ""

    rest = lines[1:]
    duration = span_rows
    location = ""
    if rest:
        dm = _GRID_DURATION_LINE_RE.match(rest[-1])
        if dm:
            if span_rows <= 1:
                duration = max(1, int(dm.group(1)))
            loc_raw = (dm.group(2) or "").strip()
            location = _GRID_LOC_WARN_RE.sub("", loc_raw).strip()
            rest = rest[:-1]

    course_name = ""
    course_code = ""
    teacher_name = ""
    if len(rest) == 1:
        course_name = rest[0]
    elif len(rest) >= 2:
        course_name = " ".join(rest[:-1])
        teacher_name = rest[-1]

    cm = _GRID_COURSE_CODE_RE.search(course_name)
    if cm:
        course_code = cm.group(1)
        course_name = course_name[:cm.start()].strip()

    teacher_name = _GRID_TEACHER_TAG_RE.sub("", teacher_name).strip()
    if not teacher_name and default_teacher:
        teacher_name = default_teacher
    chua_phan_cong = (not teacher_name) or _is_placeholder(teacher_name)
    if not course_name:
        course_name = class_code or "(chưa đặt tên học phần)"

    program = default_program or _infer_program_from_code(course_code, class_code) or "Chung"

    return {
        "classCode": class_code,
        "courseCode": course_code,
        "courseName": course_name,
        "teacherName": teacher_name or "(Chưa phân công)",
        "chuaPhanCong": chua_phan_cong,
        "duration": max(1, duration),
        "location": location,
        "hcCount": hc_count,
        "roomType": room_type,
        "isPinned": is_pinned,
        "program": program,
        "cohort": default_cohort,
    }


_NOTE_WEEK_PATTERN_RE = re.compile(
    r"(?:tu[aầ]n\s*(?:l[eẻ]|ch[aẵ]n|đ[aầ]u|dau|sau|cu[oố]i|cuoi|th[uứ]|thu|\d+(?!\s*(?:bu[oổ]i|ti[eế]t|l[aầ]n|gi[oờ])))"
    r"|\d+\s*tu[aầ]n\s*(?:đ[aầ]u|dau|sau|cu[oố]i|cuoi)"
    r"|t[uừ]\s*tu[aầ]n|c[aá]c\s*tu[aầ]n"
    r"|trong\s*\d+\s*tu[aầ]n"
    r"|(?:odd|even)\s*weeks?|weeks?\s*\d)",
    re.I,
)


def _note_has_week_pattern(note):
    """Chi lay ghi chu vao week_text khi no mo ta tuan hoc cu the (le/chan/dot),
    bo qua tan suat kieu 'Xep 3 tiet/tuan' hay '1 tuan 2 buoi'."""
    return bool(note and _NOTE_WEEK_PATTERN_RE.search(note))


_COHORT_SHEET_RE = re.compile(r"^fate\s*(\d{4})$", re.I)
_COHORT_PROG_HDR_RE = re.compile(r"^([A-Z]{2,6})(?:\s*\((\d+)\)|\s*$)")
_COHORT_DAY_RE = re.compile(r"th[uứ]\s*([2-7])|mon|tue|wed|thu|fri|sat|ch[uủ]\s*nh[aậ]t|\bcn\b", re.I)
_COHORT_ROOM_HL_RE = re.compile(r"\b(?:QG-[A-Z0-9-]+|G[ĐD][\s-]*\d{3,4}[A-Z]?)\b", re.I)
_COHORT_ROOM_MD_RE = re.compile(r"\bM[ĐD][\s-]*\d{3,4}[A-Z]?\b", re.I)
_COHORT_CLASS_SUFFIX_RE = re.compile(r"(?:\s*[_.]\s*|\s+HP\s*|\s+)(\d+)\s*$", re.I)


def _cohort_day_index(val):
    s = _chuan(val)
    if not s:
        return None
    if "chủ nhật" in s or "chu nhat" in s or re.search(r"\bcn\b|\bsun\b", s):
        return 6
    m = re.search(r"th[uứ]\s*([2-7])", s)
    if m:
        return int(m.group(1)) - 2
    for key, idx in (("mon", 0), ("tue", 1), ("wed", 2), ("thu", 3), ("fri", 4), ("sat", 5)):
        if re.search(rf"\b{key}\b", s):
            return idx
    return None


def _read_email_directory(wb):
    """Doc tab 'Email giang vien' (neu co) de dien don vi & email GV ngoai VJU."""
    directory = {}
    for name in wb.sheetnames:
        if "email" not in _chuan(name):
            continue
        sh = wb[name]
        for r in range(1, (sh.max_row or 0) + 1):
            tname = _text(sh.cell(r, 5).value)
            if not tname or _chuan(tname) in ("họ và tên", "ho va ten"):
                continue
            title = _text(sh.cell(r, 4).value)
            org = _text(sh.cell(r, 6).value)
            email = _text(sh.cell(r, 7).value)
            full = f"{title} {tname}".strip() if title else tname
            k = khoa_gv(full)
            if k and k not in directory:
                directory[k] = {"org": org, "email": email, "title": title}
    return directory


def _parse_cohort_cell(text, email_dir):
    """Tach mot o lich tren tab FATE2026..2023 thanh thong tin lop chuan hoa."""
    lines = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    if not lines:
        return None
    joined = " | ".join(lines)
    low = _chuan(joined)

    # Bo qua dong ghi chu/header trong vung cuoi
    if low.startswith(("danh sách các học phần", "tổng số tín chỉ")):
        return None

    course_line = lines[0]
    teacher_line = ""
    room_line = ""
    for ln in lines[1:]:
        l_low = _chuan(ln)
        if (_COHORT_ROOM_HL_RE.search(ln) or _COHORT_ROOM_MD_RE.search(ln)
                or re.fullmatch(r"\(?online\)?", l_low) or "phòng" in l_low and re.search(r"\d", ln)
                or re.match(r"^(?:hp\s*\d+|lớp\s*\d+|nhóm\s*\d+|tuần\s*\d+)\b", l_low)):
            room_line = f"{room_line} {ln}".strip()
        elif not teacher_line:
            teacher_line = ln
        else:
            room_line = f"{room_line} {ln}".strip()

    is_phong_dt = "phòng đào tạo" in low or "phòng đt" in low or "hướng dẫn của phòng đt" in low
    is_online = bool(re.search(r"\bonline\b", low))
    is_lms = "lms" in low
    is_hybrid = bool(re.search(r"trực tiếp|\boff\b|offline|hybrid|xen|kết hợp", low)) or (
        is_online and bool(_COHORT_ROOM_HL_RE.search(joined) or _COHORT_ROOM_MD_RE.search(joined))
    )

    if _COHORT_ROOM_HL_RE.search(joined):
        location = "Hòa Lạc"
    elif _COHORT_ROOM_MD_RE.search(joined):
        location = "Mỹ Đình"
    elif is_online and not is_hybrid:
        location = "Online"
    else:
        location = ""

    if is_lms:
        teaching_mode = "LMS"
    elif is_hybrid:
        teaching_mode = "Online + Trực tiếp"
    elif is_online:
        teaching_mode = "Online"
    else:
        teaching_mode = "Trực tiếp" if location else ""

    # Tach ten hoc phan & ma phu HP1 / _1 / .1 neu co
    clean_course = re.sub(r"\s*\((?:lịch học theo hướng dẫn[^)]*|ghép|online|lms)\)\s*", " ", course_line, flags=re.I).strip()
    clean_course = " ".join(clean_course.split()) or course_line

    # GV
    teacher_name = ""
    chua_phan_cong = False
    teacher_org = ""
    teacher_email = ""
    teacher_title = ""
    if is_phong_dt:
        teacher_name = "Phòng Đào tạo điều phối"
        chua_phan_cong = True
    else:
        raw_t = re.sub(r"\s*\(online\)\s*$", "", teacher_line, flags=re.I).strip()
        if not raw_t or _is_placeholder(raw_t):
            teacher_name = raw_t or "(Chưa phân công)"
            chua_phan_cong = True
        else:
            names = _split_names(raw_t)
            if names:
                teacher_name = names[0]
                meta = email_dir.get(khoa_gv(teacher_name))
                if meta:
                    teacher_org = meta["org"]
                    teacher_email = meta["email"]
                    # Avoid doubling "PGS. TS. PGS. TS. ..." when cell already includes the title.
                    teacher_title = "" if _PERSON_TITLE_RE.match(teacher_name) else meta["title"]
            else:
                teacher_name = raw_t
                chua_phan_cong = True

    co_teachers = []
    if not chua_phan_cong and teacher_line:
        all_names = _split_names(re.sub(r"\s*\(online\)\s*$", "", teacher_line, flags=re.I))
        co_teachers = all_names[1:]

    return {
        "courseName": clean_course,
        "teacherName": teacher_name,
        "chuaPhanCong": chua_phan_cong,
        "coTeacherNames": co_teachers,
        "teacherOrg": teacher_org,
        "teacherEmail": teacher_email,
        "teacherTitle": teacher_title,
        "location": location,
        "teachingMode": teaching_mode,
        "notes": room_line or (joined if ("ghép" in low or "hướng dẫn" in low) else ""),
    }


def _read_cohort_sheets_workbook(wb):
    """Doc Google Sheet/Excel chia tab theo khoa (FATE2026..2023) + tab Email GV."""
    from domain.programs import _chuan_ma_ctdt

    cohort_sheets = []
    for name in wb.sheetnames:
        m = _COHORT_SHEET_RE.match(name.strip())
        if m:
            cohort_sheets.append((name, f"VJU{m.group(1)}"))
    if not cohort_sheets:
        return None

    email_dir = _read_email_directory(wb)
    rows, warnings = [], []
    tabs_used = []
    for sheet_name, cohort in cohort_sheets:
        sh = wb[sheet_name]
        # Tim hang tieu de ma CTDT (uu tien hang co 'Day' + 'Session', tranh nhan nham hang ten day du co 'Khoa ...')
        hdr_row = None
        for r in range(1, min(8, (sh.max_row or 0) + 1)):
            c1 = _chuan(sh.cell(r, 1).value)
            c2 = _chuan(sh.cell(r, 2).value)
            if c1 == "day" and c2 == "session":
                hdr_row = r
                break
        if hdr_row is None:
            for r in range(1, min(8, (sh.max_row or 0) + 1)):
                c1 = _chuan(sh.cell(r, 1).value)
                c2 = _chuan(sh.cell(r, 2).value)
                if c1 == "day" or c2 == "session":
                    hdr_row = r
                    break
        if hdr_row is None:
            continue

        col_info = {}  # col -> (program_code, headcount)
        for rng in sh.merged_cells.ranges:
            if rng.min_row <= hdr_row <= rng.max_row and rng.min_col >= 4:
                raw_h = _text(sh.cell(rng.min_row, rng.min_col).value)
                pm = _COHORT_PROG_HDR_RE.match(raw_h)
                if pm:
                    prog = _chuan_ma_ctdt(pm.group(1))
                    hc = int(pm.group(2)) if pm.group(2) else None
                    for c in range(rng.min_col, rng.max_col + 1):
                        col_info[c] = (prog, hc)
        for c in range(4, (sh.max_column or 0) + 1):
            if c in col_info:
                continue
            raw_h = _text(sh.cell(hdr_row, c).value)
            pm = _COHORT_PROG_HDR_RE.match(raw_h)
            if pm:
                col_info[c] = (_chuan_ma_ctdt(pm.group(1)), int(pm.group(2)) if pm.group(2) else None)
        if not col_info:
            continue

        row_day, row_period = {}, {}
        cur_day = None
        stop_row = sh.max_row or 0
        for r in range(hdr_row + 1, (sh.max_row or 0) + 1):
            dv = _text(sh.cell(r, 1).value)
            sv = _text(sh.cell(r, 2).value)
            if "danh sách các học phần" in _chuan(dv) or "danh sách các học phần" in _chuan(sv):
                stop_row = r - 1
                break
            di = _cohort_day_index(dv)
            if di is not None:
                cur_day = di
            pnum = _num(sv)
            if cur_day is not None and isinstance(pnum, int) and 1 <= pnum <= MAX_TIET:
                row_day[r] = cur_day
                row_period[r] = pnum

        merge_span = {}
        skip_cells = set()
        for rng in sh.merged_cells.ranges:
            if rng.min_row <= hdr_row or rng.min_row > stop_row or rng.min_col < 4:
                continue
            merge_span[(rng.min_row, rng.min_col)] = (rng.max_row, rng.max_col)
            for rr in range(rng.min_row, rng.max_row + 1):
                for cc in range(rng.min_col, rng.max_col + 1):
                    if (rr, cc) != (rng.min_row, rng.min_col):
                        skip_cells.add((rr, cc))

        count_before = len(rows)
        for r in sorted(row_period):
            for c in sorted(col_info):
                if (r, c) in skip_cells:
                    continue
                raw = _text(sh.cell(r, c).value)
                if not raw:
                    continue
                parsed = _parse_cohort_cell(raw, email_dir)
                if not parsed:
                    continue
                end_r, end_c = merge_span.get((r, c), (r, c))
                # Dem so tiet that trong vung gop doc (bo qua dong nghi trua '-')
                p_nums = [row_period[rr] for rr in range(r, end_r + 1) if rr in row_period]
                if not p_nums:
                    continue
                p_start, p_end = min(p_nums), max(p_nums)
                duration = p_end - p_start + 1

                # Hop tat ca CTDT nam trong vung gop ngang
                progs = []
                total_sv = 0
                seen_prog = set()
                for cc in range(c, end_c + 1):
                    if cc not in col_info:
                        continue
                    prog, hc = col_info[cc]
                    if prog not in seen_prog:
                        seen_prog.add(prog)
                        progs.append(prog)
                        if hc:
                            total_sv += hc
                program_str = "+".join(sorted(progs)) or "Chung"

                rows.append({
                    "excelRow": r,
                    "weekPattern": "all", "weekText": "",
                    "courseCode": "",
                    "courseName": parsed["courseName"],
                    "credits": None,
                    "classCode": "",
                    "soTiet": duration, "soTietTho": "",
                    "ltCredits": None, "thCredits": None,
                    "cohort": cohort,
                    "program": program_str,
                    "expectedStudents": total_sv or None,
                    "teacherTitle": parsed["teacherTitle"],
                    "teacherName": parsed["teacherName"],
                    "chuaPhanCong": parsed["chuaPhanCong"],
                    "coTeacherNames": parsed["coTeacherNames"],
                    "coTeacherEmails": [""] * len(parsed["coTeacherNames"]),
                    "coTeacherPhones": [""] * len(parsed["coTeacherNames"]),
                    "coTeacherOrgs": [""] * len(parsed["coTeacherNames"]),
                    "teacherOrg": parsed["teacherOrg"],
                    "teacherEmail": parsed["teacherEmail"],
                    "teacherPhone": "",
                    "teachingHoursLt": None, "teachingHoursTh": None,
                    "location": parsed["location"],
                    "teachingMode": parsed["teachingMode"],
                    "language": "",
                    "otherRequirements": "",
                    "notes": parsed["notes"],
                    "coordinatorOverride": "",
                    "prevTeacherName": "", "prevTeacherOrg": "",
                    "timeSourceInfo": {
                        "sheet": sheet_name, "row": r, "index": 0,
                        "missingClassAndProgram": False,
                        "count": 1, "cells": [f"{openpyxl.utils.get_column_letter(c)}{r}"],
                        "repeatReview": False, "hints": [],
                    },
                    "day": row_day[r], "periodStart": p_start, "periodEnd": p_end,
                    "autoSchedule": False, "duration": duration,
                })
        if len(rows) > count_before:
            tabs_used.append(f"{sheet_name} ({len(rows) - count_before})")

    if not rows:
        return None
    # Merge identical classes written across non-adjacent columns/tabs (e.g. "Luật và Xã hội"
    # in BCSE + "Luật và Xã hội (ghép với BCSE)" in MJM with the same teacher and exact slot).
    merged_rows, by_session = [], {}
    for row in rows:
        if row["chuaPhanCong"] or not row["teacherName"]:
            merged_rows.append(row)
            continue
        base_course = _chuan(re.sub(r"\s*\((?:ghép|học ghép)[^)]*\)\s*", " ", row["courseName"], flags=re.I))
        base_course = " ".join(base_course.split())
        tkey = tuple(sorted(khoa_gv(n) for n in [row["teacherName"], *row["coTeacherNames"]] if n))
        loc_key = _chuan(row["location"])
        skey = (base_course, tkey, row["day"], row["periodStart"], row["periodEnd"])
        existing = by_session.get(skey)
        if existing and (not loc_key or not _chuan(existing["location"]) or loc_key == _chuan(existing["location"])):
            progs = sorted({*existing["program"].split("+"), *row["program"].split("+")} - {""})
            cohorts = sorted({*existing["cohort"].split("+"), *row["cohort"].split("+")} - {""})
            existing["program"] = "+".join(progs)
            existing["cohort"] = "+".join(cohorts)
            if existing["expectedStudents"] or row["expectedStudents"]:
                existing["expectedStudents"] = (existing["expectedStudents"] or 0) + (row["expectedStudents"] or 0)
            if not existing["location"] and row["location"]:
                existing["location"] = row["location"]
            existing["timeSourceInfo"]["count"] += 1
            existing["timeSourceInfo"]["cells"].extend(row["timeSourceInfo"]["cells"])
        else:
            by_session[skey] = row
            merged_rows.append(row)
    rows = merged_rows
    warnings.append({
        "row": 1, "kind": "cohort_sheet_import",
        "detail": f"Đọc {len(rows)} buổi từ {', '.join(tabs_used)}",
    })
    return {
        "sheet": ", ".join(name for name, _ in cohort_sheets),
        "sourceKind": "cohort_sheet",
        "columns": {},
        "rows": rows, "skipped": [], "warnings": warnings,
    }


def _parse_period_label(val):
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)) and float(val).is_integer():
        n = int(val)
        return n if 1 <= n <= MAX_TIET else None
    pm = _GRID_PERIOD_RE.match(_chuan(val))
    if not pm:
        return None
    n = int(pm.group(1))
    return n if 1 <= n <= MAX_TIET else None


def _read_grid_workbook(wb, sheet_names=None):
    """Doc file Excel dang LUOI (xuat boi fate_export_luoi.py hoac nguoi dung tu ke)
    thanh cung khuon ket qua voi read_rows(). Tra ve None neu khong nhan dien duoc luoi."""
    for sheet_name in (sheet_names or wb.sheetnames):
        sh = wb[sheet_name]
        header_row = None
        col_to_day = {}
        max_scan = min(20, sh.max_row or 0)
        max_col = sh.max_column or 0
        for r in range(1, max_scan + 1):
            found = {}
            for rng in sh.merged_cells.ranges:
                if rng.min_row <= r <= rng.max_row and rng.min_col >= 2:
                    di = _grid_day_index(sh.cell(rng.min_row, rng.min_col).value)
                    if di is not None:
                        for c in range(rng.min_col, rng.max_col + 1):
                            found[c] = di
            for c in range(2, max_col + 1):
                if c in found:
                    continue
                di = _grid_day_index(sh.cell(r, c).value)
                if di is not None:
                    found[c] = di
            if len(set(found.values())) >= 2:
                header_row = r
                col_to_day = found
                break
        if header_row is None:
            continue

        first_day_col = min(col_to_day)
        # Tim cot chua nhan Tiet (nam ben trai cot ngay dau tien).
        row_to_period = {}
        for cand_col in range(first_day_col - 1, 0, -1):
            mapping = {}
            for r in range(header_row + 1, (sh.max_row or 0) + 1):
                pnum = _parse_period_label(sh.cell(r, cand_col).value)
                if pnum is not None:
                    mapping[r] = pnum
            if len(mapping) >= 2:
                row_to_period = mapping
                break
        if not row_to_period:
            continue

        subtitle = _parse_grid_subtitle(sh, header_row)

        merge_span = {}
        skip_cells = set()
        for rng in sh.merged_cells.ranges:
            if rng.max_row <= header_row or rng.min_col < first_day_col:
                continue
            merge_span[(rng.min_row, rng.min_col)] = rng.max_row - rng.min_row + 1
            for rr in range(rng.min_row, rng.max_row + 1):
                for cc in range(rng.min_col, rng.max_col + 1):
                    if (rr, cc) != (rng.min_row, rng.min_col):
                        skip_cells.add((rr, cc))

        rows, warnings = [], []
        for r in sorted(row_to_period):
            p_start = row_to_period[r]
            for c in sorted(col_to_day):
                if (r, c) in skip_cells:
                    continue
                raw = _text(sh.cell(r, c).value)
                if not raw:
                    continue
                parsed = _parse_grid_cell(
                    raw,
                    merge_span.get((r, c), 1),
                    default_teacher=subtitle["teacher"],
                    default_program=subtitle["program"],
                    default_cohort=subtitle["cohort"],
                )
                if not parsed:
                    continue
                day = col_to_day[c]
                p_end = p_start + parsed["duration"] - 1
                cell_ref = f"{openpyxl.utils.get_column_letter(c)}{r}"
                if p_end > MAX_TIET:
                    warnings.append({
                        "row": r, "kind": "gio_ngoai_pham_vi_tiet",
                        "detail": f"{_session_label((day, p_start, p_end))} — tiết lớn hơn {MAX_TIET}",
                    })
                if parsed["hcCount"] > 1:
                    warnings.append({
                        "row": r, "kind": "grid_hoc_chung",
                        "detail": f"“{parsed['classCode'] or parsed['courseName']}” (×{parsed['hcCount']})",
                    })
                rows.append({
                    "excelRow": r,
                    "weekPattern": "all", "weekText": "",
                    "courseCode": parsed["courseCode"],
                    "courseName": parsed["courseName"],
                    "credits": None,
                    "classCode": parsed["classCode"],
                    "soTiet": parsed["duration"],
                    "soTietTho": "",
                    "ltCredits": None, "thCredits": None,
                    "cohort": parsed["cohort"], "program": parsed["program"],
                    "expectedStudents": None,
                    "teacherTitle": "",
                    "teacherName": parsed["teacherName"],
                    "chuaPhanCong": parsed["chuaPhanCong"],
                    "coTeacherNames": [], "coTeacherEmails": [],
                    "coTeacherPhones": [], "coTeacherOrgs": [],
                    "teacherOrg": "", "teacherEmail": "", "teacherPhone": "",
                    "teachingHoursLt": None, "teachingHoursTh": None,
                    "location": parsed["location"],
                    "teachingMode": "", "language": "",
                    "otherRequirements": "", "notes": "",
                    "coordinatorOverride": "",
                    "prevTeacherName": "", "prevTeacherOrg": "",
                    "roomType": parsed["roomType"],
                    "gridCell": cell_ref,
                    "isPinned": parsed["isPinned"],
                    "timeSourceInfo": {
                        "sheet": sheet_name, "row": r, "index": 0,
                        "missingClassAndProgram": not parsed["classCode"],
                        "count": 1, "cells": [cell_ref],
                        "repeatReview": False, "hints": [],
                    },
                    "day": day, "periodStart": p_start, "periodEnd": p_end,
                    "autoSchedule": False, "duration": parsed["duration"],
                })

        if rows:
            warnings.insert(0, {
                "row": header_row, "kind": "grid_import",
                "detail": f"Đọc {len(rows)} buổi từ lưới “{sheet_name}”",
            })
            return {
                "sheet": sheet_name,
                "sourceKind": "grid",
                "columns": {},
                "rows": rows, "skipped": [], "warnings": warnings,
            }
    return None


def _overlay_grid_edits(wb, base_result):
    """Dong bo thay doi truc tiep tren sheet Luoi ('Thoi khoa bieu') vao bang
    du lieu goc 27/29 cot ('Du lieu goc'). Giu tron ven metadata goc trong khi
    cap nhat dung (Thu, Tiet dau, Tiet cuoi, Dia diem) neu nguoi dung sua tren luoi."""
    grid_sheets = [n for n in wb.sheetnames if _chuan(n) in ("thoi khoa bieu", "thời khóa biểu", "thời khoá biểu")]
    grid_res = _read_grid_workbook(wb, sheet_names=grid_sheets)
    if not grid_res:
        return

    base_rows = base_result["rows"]
    grid_cells = grid_res["rows"]
    warnings = base_result["warnings"]

    # Gom cac dong "Du lieu goc" theo toa do "Ô lưới" (nhieu lop hoc chung cung 1 o luoi).
    groups = {}
    group_order = []
    for row in base_rows:
        ref = (row.get("gridCell") or "").strip().upper()
        if not ref:
            continue  # lop cho xep (khong nam tren luoi) -> giu nguyen
        if ref not in groups:
            groups[ref] = []
            group_order.append(ref)
        groups[ref].append(row)

    if not groups:
        return

    used_grid = set()
    matched_groups = set()

    def _row_matches_cell(row, cell):
        rc = (row.get("classCode") or "").strip().lower()
        cc = (cell.get("classCode") or "").strip().lower()
        if rc and cc and rc == cc:
            return True
        rn = _chuan(row.get("courseName"))
        cn = _chuan(cell.get("courseName"))
        if rn and cn and (rn == cn or rn in cn or cn in rn):
            return True
        return False

    def _apply_grid_to_group(g_rows, cell, moved):
        old_slot = (g_rows[0]["day"], g_rows[0]["periodStart"], g_rows[0]["periodEnd"])
        new_slot = (cell["day"], cell["periodStart"], cell["periodEnd"])
        changed = old_slot != new_slot or g_rows[0]["duration"] != cell["duration"]
        for r in g_rows:
            r["day"] = cell["day"]
            r["periodStart"] = cell["periodStart"]
            r["periodEnd"] = cell["periodEnd"]
            r["duration"] = cell["duration"]
            r["soTiet"] = cell["duration"]
            r["autoSchedule"] = False
            if cell.get("location"):
                r["location"] = cell["location"]
            if cell.get("roomType"):
                r["roomType"] = cell["roomType"]
        if moved or changed:
            label = g_rows[0].get("classCode") or g_rows[0].get("courseName") or "?"
            warnings.append({
                "row": cell["excelRow"],
                "kind": "grid_overlay_moved",
                "detail": f"“{label}”: {_session_label(old_slot)} → {_session_label(new_slot)}",
            })

    # Pass 1: Khop chinh xac o luoi khong doi toa do
    grid_by_ref = {c["gridCell"]: idx for idx, c in enumerate(grid_cells) if c.get("gridCell")}
    for ref in group_order:
        gi = grid_by_ref.get(ref)
        if gi is None or gi in used_grid:
            continue
        cell = grid_cells[gi]
        if any(_row_matches_cell(r, cell) for r in groups[ref]):
            _apply_grid_to_group(groups[ref], cell, moved=False)
            used_grid.add(gi)
            matched_groups.add(ref)

    # Pass 2: Khop cac buoi bi di chuyen sang o khac tren luoi
    def _group_score(g_rows, cell):
        best = 0
        c_code = (cell.get("classCode") or "").strip().lower()
        c_course = (cell.get("courseCode") or "").strip().lower()
        c_name = _chuan(cell.get("courseName"))
        c_gv = khoa_gv(cell.get("teacherName"))
        for r in g_rows:
            score = 0
            if c_code and c_code == (r.get("classCode") or "").strip().lower():
                score += 6
            if c_course and c_course == (r.get("courseCode") or "").strip().lower():
                score += 4
            rn = _chuan(r.get("courseName"))
            if c_name and rn and (c_name == rn or rn in c_name):
                score += 3
            if c_gv and c_gv == khoa_gv(r.get("teacherName")):
                score += 2
            best = max(best, score)
        return best

    for ref in group_order:
        if ref in matched_groups:
            continue
        best_gi, best_sc = None, 0
        for gi, cell in enumerate(grid_cells):
            if gi in used_grid:
                continue
            sc = _group_score(groups[ref], cell)
            if sc > best_sc:
                best_sc = sc
                best_gi = gi
        if best_gi is not None and best_sc >= 5:
            _apply_grid_to_group(groups[ref], grid_cells[best_gi], moved=True)
            used_grid.add(best_gi)
            matched_groups.add(ref)

    # Pass 3: O luoi da bi xoa khoi sheet Luoi -> chuyen ve chua co gio (cho xep)
    for ref in group_order:
        if ref in matched_groups:
            continue
        for r in groups[ref]:
            r["day"] = None
            r["periodStart"] = None
            r["periodEnd"] = None
            r["autoSchedule"] = True
        label = groups[ref][0].get("classCode") or groups[ref][0].get("courseName") or "?"
        warnings.append({
            "row": groups[ref][0]["excelRow"],
            "kind": "grid_overlay_cleared",
            "detail": f"“{label}” (ô {ref} trống trên lưới) → chuyển về chưa có giờ",
        })

    # Pass 4: O moi duoc nguoi dung go them truc tiep tren sheet Luoi
    for gi, cell in enumerate(grid_cells):
        if gi in used_grid:
            continue
        base_rows.append(cell)
        warnings.append({
            "row": cell["excelRow"],
            "kind": "grid_overlay_added",
            "detail": f"Thêm mới từ lưới ({cell.get('gridCell')}): “{cell.get('classCode') or cell.get('courseName')}”",
        })


def summarize(result):
    """Tom tat de hien o buoc xem truoc, truoc khi ghi de."""
    rows = result["rows"]
    courses, teachers, programs = set(), set(), set()
    co_gio = 0
    for r in rows:
        courses.add((r["courseCode"], r["courseName"]))
        teachers.add(r["teacherName"])
        programs.add(r["program"])
        if r["day"] is not None:
            co_gio += 1
    return {
        "sheet": result["sheet"],
        "soLop": len(rows),
        "soHocPhan": len(courses),
        "soGiangVien": len(teachers),
        "soChuongTrinh": len(programs),
        "soLopDaCoGio": co_gio,
        "soLopChuaCoGio": len(rows) - co_gio,
        "soLopChuaPhanCong": sum(1 for r in rows if r.get("chuaPhanCong")),
        "soDongBoQua": len(result["skipped"]),
        "soCanhBao": len(result["warnings"]),
    }
