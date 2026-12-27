# -*- coding: utf-8 -*-
"""Ra soat CHAT LUONG DU LIEU cua file ke hoach giang day, hien ngay o buoc xem
truoc khi nhap.

Khac gi voi `warnings` cua fate_import?
  - `warnings` noi ve viec IMPORT da phai tu quyet dinh gi ("dong nay 2 buoi nen
    tach thanh 2 lop", "o giang vien de trong"). Doc xong la biet import lam gi.
  - Module nay noi ve LOI TRONG CHINH FILE: cung mot hoc phan ghi hai ma khac
    nhau, mot ma lop dung cho hai hoc phan, ten hoc phan khac dau tieng Viet
    thanh hai hoc phan, mot email gan cho hai nguoi, dong bi nhap trung... Import
    khong "sai" o cho nao, nhung du lieu ra khong dung y giao vu.

Vi sao can: ra soat tay ba file that tim ra ~12 loai loi nhu vay (mot ma lop
FLF1108 dung cho ca "Tieng Anh B1" va "Tieng Anh B2"; ma MNS2006 gan cho lop
VJU2012-3; VJU2031 ghi 3 va 5 tin chi...). Truoc do buoc xem truoc KHONG he
hien nhung thu nay - phai viet script rieng moi thay, tuc thuc te la khong ai
thay. Nay moi lan nhap file la thay.

Tra ve dung khuon nhom ma UI dang render (loai/nhan/so/dong/chiTiet), kem `muc`
de UI tach "sai chac chan" ra khoi "nen ra lai".
"""
import re
import unicodedata
from collections import defaultdict

from domain.programs import canonical_program_name

# Ô email chuẩn: đúng một địa chỉ, không lẫn SĐT/địa chỉ thứ hai.
_EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[a-z]{2,}$", re.IGNORECASE)
# CTĐT phải là mã chương trình (BCSE, MJM, FTH + ESAS...) chứ không phải một câu.
_CTDT_LA_RE = re.compile(r"[()]|\bvới\b|\bhọc ghép\b|\bchưa\b|\bđã\b", re.IGNORECASE)
# Ma khoa: chu + NAM nhap hoc, vd "VJU2026". Ghep nhieu khoa thi ngan boi +/,/;
# tung phan phai khop mau nay.
_KHOA_RE = re.compile(r"^[A-Z]{2,4}(19|20)\d{2}$")
# Dau hieu ghi chu thuc su bi dan vao o Ten hoc phan (khong bat nham ten mon dai).
_TEN_GHI_CHU_RE = re.compile(
    r"\n|\((?:dự kiến|khoa sẽ|hk\s*\d|do số|chia làm|chia thành|học\s+ghép|học\s+lms|lms)"
    r"|chia thành\s+\d+\s+lớp|mỗi lớp\s+\d+\s+buổi",
    re.IGNORECASE,
)
_SO_DONG_HIEN = 40  # so dong Excel gui kem moi nhom (UI con cat ngan nua)


def _bo_dau(s):
    """Bo dau tieng Viet + hoa/thuong + khoang trang du - de nhan ra "Hoá học 2"
    va "Hóa học 2" LA MOT hoc phan bi ghi hai kieu."""
    s = unicodedata.normalize("NFD", " ".join(str(s or "").split()).lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.replace("đ", "d")


def _khoa_ten(s):
    """Khoa so sanh ten hoc phan bo qua khac biet dau gach/khoang trang
    ('Mác - Lênin' == 'Mác-Lênin')."""
    return " ".join(re.sub(r"[-–—]+", " ", _bo_dau(s)).split())


def _nhom(loai, nhan, muc, chi_tiet, don_vi="trường hợp", goi_y=""):
    """`so` dem TRUONG HOP, kem `goiY` de nguoi dung biet cach sua cu the."""
    return {
        "loai": loai, "nhan": nhan, "muc": muc, "so": len(chi_tiet), "donVi": don_vi,
        "goiY": goi_y,
        "chiTiet": [{"text": t, "so": n, "dong": sorted(set(d))[:_SO_DONG_HIEN]}
                    for t, n, d in chi_tiet],
        "dong": sorted({x for _, _, d in chi_tiet for x in d})[:_SO_DONG_HIEN],
    }


def _gom(rows, khoa_fn, gia_tri_fn):
    """{khoa: (cac gia tri khac nhau, cac dong Excel)} - bo qua khoa/gia tri rong."""
    ra = defaultdict(lambda: (defaultdict(int), []))
    for r in rows:
        k = khoa_fn(r)
        v = gia_tri_fn(r)
        if not k or not v:
            continue
        dem, dong = ra[k]
        dem[v] += 1
        dong.append(r["excelRow"])
    return ra


def _ten(r):
    return " ".join((r["courseName"] or "").split())


def kiem_tra(rows, teachers=None, is_grid=False):
    """rows: fate_import.read_rows()["rows"]; teachers: data["teachers"].
    is_grid=True bo qua cac canh bao thieu cot von khong ton tai tren luoi."""
    nhom = []

    # --- 1. Mot MA LOP dung cho nhieu hoc phan ---------------------------------
    g = _gom(rows, lambda r: (r["classCode"] or "").strip(), _ten)
    xau = [(k, v) for k, v in g.items() if len({_khoa_ten(x) for x in v[0]}) > 1]
    if xau:
        nhom.append(_nhom(
            "ma_lop_nhieu_hoc_phan",
            "Một mã lớp học phần dùng cho NHIỀU học phần khác nhau",
            "nghiem_trong",
            [(f"{k} → {' | '.join(sorted(v[0]))}"[:220], sum(v[0].values()), v[1])
             for k, v in xau],
            goi_y="Đặt hậu tố phân biệt cho mã lớp (vd -1, -2) hoặc xóa ghi chú thừa trong ô Tên học phần rồi nhập lại.",
        ))

    # --- 2. Mot MA HOC PHAN mang nhieu ten -------------------------------------
    g = _gom(rows, lambda r: (r["courseCode"] or "").strip(), _ten)
    xau = [(k, v) for k, v in g.items()
           if len({_khoa_ten(x) for x in v[0]}) > 1]
    if xau:
        nhom.append(_nhom(
            "ma_hp_nhieu_ten",
            "Một mã học phần mang nhiều TÊN học phần khác nhau",
            "nghiem_trong",
            [(f"{k} → {' | '.join(sorted(v[0]))}"[:220], sum(v[0].values()), v[1])
             for k, v in xau],
            goi_y="Thống nhất 1 tên chuẩn (chuyển phần ghi chú sang cột Ghi chú) hoặc sửa lại mã học phần nếu bị gõ nhầm.",
        ))

    # --- 3. Cung TEN hoc phan nhung nhieu MA ----------------------------------
    ten_that = {}
    for r in rows:
        ten_that.setdefault(_khoa_ten(_ten(r)), _ten(r))
    g = _gom(rows, lambda r: _khoa_ten(_ten(r)), lambda r: (r["courseCode"] or "").strip())
    xau = [(k, v) for k, v in g.items() if len(v[0]) > 1]
    if xau:
        nhom.append(_nhom(
            "ten_hp_nhieu_ma",
            "Cùng một tên học phần nhưng ghi nhiều MÃ khác nhau",
            "nghiem_trong",
            [(f"{ten_that.get(k, k)[:60]} → {' | '.join(sorted(v[0]))}",
               sum(v[0].values()), v[1]) for k, v in xau],
            goi_y="Nếu là 2 lớp học chung (vd BCE/ECE), ghi “học ghép” trong cột Ghi chú để hệ thống tự gom; nếu gõ sai mã thì sửa trong file gốc.",
        ))

    # --- 4. Ten hoc phan chi khac DAU / hoa thuong ----------------------------
    g = _gom(rows, lambda r: _khoa_ten(_ten(r)), _ten)
    xau = [(k, v) for k, v in g.items() if len(v[0]) > 1]
    # Loai tru cap chi khac dau gach / khoang trang quanh gach (vd 'Mác - Lênin' vs 'Mác-Lênin').
    xau = [(k, v) for k, v in xau
           if len({re.sub(r"\s*[-–—]\s*", "-", x.lower()) for x in v[0]}) > 1]
    if xau:
        nhom.append(_nhom(
            "ten_hp_khac_dau",
            "Cùng một học phần nhưng tên ghi khác dấu/hoa-thường → tách thành 2 học phần",
            "nghiem_trong",
            [(" | ".join(sorted(v[0]))[:220], sum(v[0].values()), v[1]) for k, v in xau],
            goi_y="Thống nhất 1 cách gõ dấu/hoa-thường trong cột Tên học phần của file gốc để tránh tách đôi môn.",
        ))

    # --- 5. So tin chi khac nhau giua cac dong cung hoc phan ------------------
    g = _gom(rows, lambda r: ((r["courseCode"] or "").strip(), _khoa_ten(_ten(r))),
             lambda r: r["credits"] and str(r["credits"]))
    xau = [(k, v) for k, v in g.items() if len(v[0]) > 1]
    if xau:
        nhom.append(_nhom(
            "so_tc_khac_nhau",
            "Cùng một học phần nhưng Số tín chỉ ghi khác nhau giữa các dòng",
            "nghiem_trong",
            [(f"{k[0] or '(không mã)'} {ten_that.get(k[1], k[1])[:45]} → "
              f"{', '.join(sorted(v[0]))} tín chỉ", sum(v[0].values()), v[1])
             for k, v in xau],
            goi_y="Đối chiếu khung CTĐT và sửa cột Số tín chỉ cho khớp nhau trên mọi dòng cùng môn.",
        ))

    # --- 6. Dong nghi bi nhap TRUNG LAP --------------------------------------
    # Cung ma lop + GV + gio + CTDT + khoa: hai lop dai cuong cua 2 CTDT/khoa khac
    # nhau (vd FLF1107 cho MJM va ECE) la hai lop rieng, KHONG phai nhap trung.
    dup = defaultdict(list)
    for r in rows:
        if not (r["classCode"] or "").strip() or r["day"] is None:
            continue
        prog = canonical_program_name((r.get("program") or "").strip()).lower()
        cohort = " ".join((r.get("cohort") or "").split()).lower()
        dup[(r["classCode"].strip(), r["teacherName"], r["day"],
             r["periodStart"], r["periodEnd"], prog, cohort)].append(r["excelRow"])
    xau = [(k, v) for k, v in dup.items() if len(set(v)) > 1]
    if xau:
        nhom.append(_nhom(
            "dong_nghi_trung_lap",
            "Nghi NHẬP TRÙNG: cùng mã lớp, giảng viên, giờ, CTĐT và khóa ở nhiều dòng",
            "nghiem_trong",
            [(f"{k[0]} · {k[1][:28]} · {k[5] or '?'}/{k[6] or '?'} · thứ {k[2] + 2}, tiết {k[3]}-{k[4]} → dòng "
              f"{', '.join(str(x) for x in sorted(set(v)))}", len(set(v)), v)
             for k, v in xau],
            goi_y="Xóa bớt dòng thừa trong file gốc; nếu là 2 lớp khác nhóm SV thì điền rõ Khóa/CTĐT hoặc mã lớp khác nhau.",
        ))

    # --- 7. Email --------------------------------------------------------------
    if teachers:
        that = [t for t in teachers.values() if not t.get("placeholder")]
        mail = defaultdict(set)
        loi_mail = []
        for t in that:
            e = (t.get("email") or "").strip()
            if not e:
                continue
            if _EMAIL_RE.match(e):
                mail[e.lower()].add(t["name"])
            else:
                loi_mail.append((f"{t['name']} → {e[:70]}", 1, []))
        chung = [(f"{k} → {' | '.join(sorted(v))}", len(v), []) for k, v in mail.items()
                 if len(v) > 1]
        if chung:
            nhom.append(_nhom(
                "email_nhieu_nguoi",
                "Một địa chỉ email được gán cho NHIỀU giảng viên khác nhau",
                "nghiem_trong", chung,
                goi_y="Kiểm tra và sửa lại đúng email từng giảng viên (nghi copy-paste nhầm) trong file gốc hoặc mục Giảng viên.",
            ))
        if loi_mail:
            nhom.append(_nhom(
                "email_khong_hop_le",
                "Ô email không đúng định dạng một địa chỉ (lẫn SĐT hoặc nhiều email)",
                "luu_y", loi_mail,
                goi_y="Chỉ giữ 1 email chính trong ô Email; chuyển SĐT/email phụ sang đúng cột hoặc Ghi chú.",
            ))

    # --- 8. CTDT khong phai ma chuong trinh -----------------------------------
    ctdt = defaultdict(list)
    for r in rows:
        if _CTDT_LA_RE.search(r["program"] or ""):
            ctdt[r["program"]].append(r["excelRow"])
    if ctdt:
        nhom.append(_nhom(
            "ctdt_khong_phai_ma",
            "Cột CTĐT chứa cả câu giải thích → tách thành một “chương trình” riêng",
            "luu_y",
            [(k[:120], len(v), v) for k, v in ctdt.items()],
            goi_y="Chỉ ghi mã CTĐT (vd ECE, BCSE+MJM) ở cột CTĐT; chuyển câu giải thích sang cột Ghi chú.",
        ))

    # --- 8b. Cot Khoa ---------------------------------------------------------
    la_khoa, bien_the = defaultdict(list), defaultdict(dict)
    for r in rows:
        khoa = " ".join((r["cohort"] or "").split())
        if not khoa:
            continue
        phan = [x.strip().upper() for x in re.split(r"[+,;/]", khoa) if x.strip()]
        if any(not _KHOA_RE.match(x) for x in phan):
            la_khoa[khoa].append(r["excelRow"])
        elif len(phan) > 1:
            bien_the[tuple(sorted(set(phan)))].setdefault(khoa, []).extend([r["excelRow"]])
    if la_khoa:
        nhom.append(_nhom(
            "khoa_khong_hop_le",
            "Cột Khóa có giá trị không phải mã khóa (vd mã học phần lọt vào)",
            "nghiem_trong",
            [(k[:120], len(v), v) for k, v in la_khoa.items()],
            goi_y="Đổi về đúng mã khóa dạng VJU2024 / VJU2025 để bộ lọc theo khóa và kiểm tra trùng sinh viên hoạt động chính xác.",
        ))
    nhieu_kieu = {k: v for k, v in bien_the.items() if len(v) > 1}
    if nhieu_kieu:
        nhom.append(_nhom(
            "khoa_ghep_nhieu_kieu",
            "Cùng một nhóm khóa nhưng viết nhiều thứ tự/dấu cách",
            "luu_y",
            [(" | ".join(f"“{x}”" for x in sorted(v)), sum(len(d) for d in v.values()),
              [d for ds in v.values() for d in ds]) for v in nhieu_kieu.values()],
            goi_y="Không ảnh hưởng bộ lọc (đã tự tách); nên viết thống nhất 1 thứ tự (vd VJU2023+VJU2024) cho dễ đọc.",
        ))

    # --- 9. Ten hoc phan chua ghi chu ----------------------------------------
    gc = defaultdict(list)
    for r in rows:
        raw_name = r["courseName"] or ""
        if _TEN_GHI_CHU_RE.search(raw_name):
            gc[_ten(r)].append(r["excelRow"])
    if gc:
        nhom.append(_nhom(
            "ten_hp_co_ghi_chu",
            "Ghi chú bị viết lẫn vào ô Tên học phần",
            "luu_y",
            [(k[:120], len(v), v) for k, v in gc.items()],
            goi_y="Tách phần “(chia làm 2 lớp…)” / xuống dòng sang cột Ghi chú để tên học phần gọn và không bị tách đôi môn.",
        ))

    # --- 10. Thieu du lieu (bo qua voi file dang LUOI vi grid_import da bao 1 lan) ---
    if not is_grid:
        thieu = [
            ("thieu_ma_lop", "Dòng không có Mã lớp học phần",
             lambda r: not (r["classCode"] or "").strip(),
             "Điền mã lớp duy nhất (vd CSE3003-1) trong file gốc hoặc mục Dữ liệu học phần để dễ theo dõi & tái nhập."),
            ("thieu_ma_hp", "Dòng không có Mã học phần",
             lambda r: not (r["courseCode"] or "").strip(),
             "Bổ sung mã học phần trong file gốc để tránh nhầm giữa các môn trùng tên."),
            ("thieu_so_tc", "Dòng không có Số tín chỉ", lambda r: not r["credits"],
             "Bổ sung cột Số tín chỉ trong file gốc nếu cần thống kê tải học tập."),
            ("thieu_khoa", "Dòng không có Khóa", lambda r: not (r["cohort"] or "").strip(),
             "Bổ sung cột Khóa (vd VJU2026) để hệ thống kiểm tra được trùng lịch sinh viên."),
            ("thieu_so_sv", "Dòng không có Số SV dự kiến", lambda r: not r["expectedStudents"],
             "Bổ sung Số SV dự kiến trong file gốc hoặc mục Dữ liệu học phần để đối chiếu sức chứa phòng."),
        ]
        for loai, nhan, dk, goi_y in thieu:
            dong = sorted({r["excelRow"] for r in rows if dk(r)})
            if dong:
                nhom.append({
                    "loai": loai, "nhan": nhan, "muc": "luu_y", "so": len(dong),
                    "donVi": "dòng", "goiY": goi_y, "chiTiet": [], "dong": dong[:_SO_DONG_HIEN],
                })

    return sorted(nhom, key=lambda g: (g["muc"] != "nghiem_trong", -g["so"]))


def tom_tat(nhom):
    """{soNghiemTrong, soLuuY} - de UI hien con so ngay o tieu de."""
    return {
        "soNghiemTrong": sum(g["so"] for g in nhom if g["muc"] == "nghiem_trong"),
        "soLuuY": sum(g["so"] for g in nhom if g["muc"] == "luu_y"),
    }
