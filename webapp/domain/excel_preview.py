# -*- coding: utf-8 -*-
"""BAN XEM TRUOC khi nap file Excel: gom cac dong bi bo / can luu y theo LOAI.

Gom theo loai roi moi hien - ban dau tra ve danh sach phang roi cat 20 dong dau,
ra man hinh thanh 20 dong lap y het nhau va mot dong "...va 12 dong nua cung loai"
khong ai hieu la loai gi. Nguoi dung can biet QUY TAC nao lam dong bi bo, kem so
luong - khong phai doc tung dong mot.

Tach khoi domain/excel_rows.py: day la tang BAO CAO cho giao dien, khong tham gia
vao viec dung du lieu.
"""

import fate_audit
import fate_import


# Nhan doc duoc cho tung LOAI dong bi bo / dong can luu y. Gom theo loai roi moi
# hien - ban dau tra ve danh sach phang rồi cat 20 dong dau, ra man hinh thanh 20
# dong lap y het nhau va mot dong "…va 12 dong nua cung loai" khong ai hieu la
# loai gi. Nguoi dung can biet QUY TAC nao lam dong bi bo, kem so luong - khong
# phai doc tung dong mot.
NHAN_BO_QUA = {
    "don_vi_dieu_phoi": "Ô giảng viên ghi tên một ĐƠN VỊ điều phối, không phải một người cụ thể",
    "thieu_ten_hoc_phan": "Không xác định được Tên học phần cho dòng đó",
    "o_gv_rong": "Ô giảng viên rỗng sau khi tách tên",
}
NHAN_LUU_Y = {
    "week_review": "Ghi chú/cột Tuần học chỉ định dạy một phần kỳ nên tạm giữ cả kỳ để an toàn. Cách sửa: ghi rõ “Tuần lẻ” / “Tuần chẵn” (hoặc để trống nếu học cả kỳ).",
    "duration_conflict": "Số tiết từ giờ học khác cột “Số tiết”. Cách sửa: kiểm tra lại cặp Tiết đầu–Tiết cuối hoặc cột “Số tiết” ở dòng bên dưới rồi nhập lại.",
    "time_sources": "Cột Thứ / Tiết đầu / Tiết cuối bị thiếu, lệch số buổi hoặc khác cột giờ dạng chữ. Cách sửa: mở đúng ô Excel bên dưới, sửa khớp từng buổi rồi nhập lại.",
    "grid_import": "Đã đọc từ file dạng LƯỚI (thiếu Khóa, CTĐT, Số SV, Đơn vị GV, Email/SĐT). Cách sửa: sau khi nhập, bổ sung Đơn vị GV (nếu là cơ hữu) và Khóa/CTĐT trong “Dữ liệu học phần” để check trùng SV.",
    "grid_overlay_moved": "Đã nhận vị trí giờ mới chỉnh trực tiếp trên sheet lưới “Thoi khoa bieu” và giữ nguyên toàn bộ thông tin gốc 27 cột.",
    "grid_overlay_cleared": "Buổi đã bị xóa khỏi sheet lưới “Thoi khoa bieu” — tự động chuyển về trạng thái chưa có giờ (chờ xếp) để không làm mất học phần.",
    "grid_overlay_added": "Buổi học được thêm mới trực tiếp trên sheet lưới “Thoi khoa bieu” — hãy bổ sung thêm Khóa/CTĐT/Đơn vị GV nếu cần.",
    "cohort_sheet_import": "Đã đọc từ Google Sheet / Excel chia tab theo khóa (FATE2026..2023), tự gắn cơ sở theo mã phòng (QG→Hòa Lạc, MĐ→Mỹ Đình) và gộp alias EFTH→FTH, EMJM→MJM. Cách sửa: rà lại Mã HP / Số TC và Đơn vị GV nếu thiếu.",
    "grid_hoc_chung": "Ô lưới có dấu ×N (nhiều lớp học chung). Cách sửa: kiểm tra trong “Dữ liệu học phần” và tách đủ mã lớp hoặc ghép lại nhóm HỌC CHUNG nếu cần.",
    "chua_phan_cong": "Lớp chưa có tên giảng viên cụ thể — vẫn nạp đủ. Cách sửa: gán GV ở “Dữ liệu học phần” (hoặc dùng nút Tự phân công).",
    "thieu_ten_hoc_phan": "Dòng không có Tên học phần ở trên — tạm lấy theo mã lớp. Cách sửa: điền tên môn đúng trong “Dữ liệu học phần”.",
    "dong_giang": "Ô ghi nhiều GV đồng giảng (tất cả đều bị ràng buộc lịch). Cách kiểm tra: đảm bảo email/SĐT khớp vị trí tên nếu cần liên hệ từng người.",
    "nhieu_buoi": "Dòng ghi nhiều buổi trong tuần — đã tách thành nhiều buổi cùng mã lớp. Cách kiểm tra: đối chiếu lại từng cặp Thứ/Tiết nếu chưa đúng ý.",
    "gv_dong_giang_dong_rieng": "Dòng chỉ điền tên GV (trống mã lớp/tên môn) đã tự gộp làm đồng giảng của lớp ngay trên.",
    "gop_giang_vien": "Cùng họ tên nhưng ghi khác đơn vị công tác — đã gộp làm 1 người (lấy đơn vị đầu). Cách sửa: nếu là 2 người khác nhau, thêm ghi chú phân biệt tên rồi nhập lại.",
    "gop_bien_the_ten": "Cùng tên nhưng khác học hàm/dấu cách/số thứ tự — đã gộp làm 1 người. Cách sửa: kiểm tra lại nếu thực ra là 2 người trùng tên.",
    "dong_nhap_trung": "Đã tự bỏ dòng nhập trùng (cùng mã lớp + GV + giờ + CTĐT), giữ dòng nhiều SV nhất. Cách sửa: nếu thực sự là 2 lớp khác nhau, đổi mã lớp/CTĐT rồi nhập lại.",
    "ngay_ngoai_quy_dinh_giu_nguyen": "Thứ 7 cần liên hệ và xác nhận giảng viên đồng ý trước khi chốt; Chủ nhật ngoài quy định. Cách sửa: xác nhận với GV rồi ghi chú trong lớp, hoặc bấm “Bỏ ghim” để xếp lại Thứ 2–6.",
    "gio_ngoai_pham_vi_tiet": "Tiết trong file vượt giới hạn hợp lý nên đã bỏ giờ, chuyển tự xếp. Cách sửa: sửa đúng Tiết đầu–Tiết cuối trong file rồi nhập lại nếu muốn chốt giờ này.",
    "noi_so_tiet": "File có giờ vượt số tiết/ngày mặc định — đã tự nới số tiết/ngày để giữ đúng giờ gốc.",
    "so_tiet_khong_doc_duoc": "Ô “Số tiết” không phải số nguyên (vd “2 hoặc 3”) nên đã bỏ qua. Cách sửa: điền 1 số nguyên trong file hoặc sửa trong “Dữ liệu học phần”.",
    "so_tiet_qua_ngan": "Buổi học chỉ có 1 tiết và không ghi online/lý do. Cách sửa: kiểm tra Tiết đầu–Tiết cuối có gõ nhầm không; nếu đúng là 1 tiết thì giữ nguyên.",
    "tu_dong_hoc_chung": "Đã tự ghép học chung các lớp ghi rõ “học ghép” / “học chung” trùng GV, môn, giờ và cơ sở.",
    "so_tiet_doan": "Lớp bỏ trống cả giờ học lẫn ô “Số tiết” — hệ thống đang tạm suy ra. Cách sửa: điền cột “Số tiết” trong file hoặc cập nhật trong “Dữ liệu học phần”.",
}


def gom_theo_loai(items, nhan_map):
    """Gom danh sach {row, kind, detail} theo `kind`. Moi nhom kem so luong, danh
    sach so dong Excel, va cac gia tri `detail` khac nhau da gap (co dem)."""
    nhom = {}
    for x in items:
        kind = x.get("kind", "khac")
        g = nhom.setdefault(kind, {"loai": kind, "nhan": nhan_map.get(kind, kind),
                                   "so": 0, "dong": [], "_ct": {}})
        g["so"] += 1
        if x.get("row") is not None:
            g["dong"].append(x["row"])
        d = (x.get("detail") or "").strip()
        if d:
            g["_ct"][d] = g["_ct"].get(d, 0) + 1
    out = []
    for g in nhom.values():
        g["chiTiet"] = [{"text": t, "so": n}
                        for t, n in sorted(g.pop("_ct").items(), key=lambda kv: -kv[1])]
        out.append(g)
    return sorted(out, key=lambda g: -g["so"])


def build_import_preview_response(result, data, loi, canh_bao_gv, file_name):
    """Gop ket qua doc file thanh BAN XEM TRUOC cho UI."""
    summary = fate_import.summarize(result)
    summary["soLopDungDuoc"] = len(data["sections"])
    summary["soGiangVien"] = len(data["teachers"])
    summary["soHocPhan"] = len(data["courses"])

    all_warnings = result["warnings"]
    summary["soCanhBao"] = len(all_warnings) + len(canh_bao_gv)
    data_issues = fate_audit.kiem_tra(
        result["rows"], data["teachers"],
        is_grid=result.get("sourceKind") in ("grid", "cohort_sheet"),
    )

    return {
        "fileName": file_name,
        "summary": summary,
        "repeatReview": [
            {"row": r["excelRow"], "classCode": r["classCode"], "day": r["day"],
             "start": r["periodStart"], "end": r["periodEnd"]}
            for r in result["rows"] if (r.get("timeSourceInfo") or {}).get("repeatReview")
        ],
        # Gom theo LOAI, khong cat top-20: so nhom it (2-3) nen gui het duoc, ma
        # nguoi dung doc mot cai la biet ngay co bao nhieu kieu dong bi bo va moi
        # kieu bao nhieu dong.
        "skippedGroups": gom_theo_loai(result["skipped"], NHAN_BO_QUA),
        "warningGroups": gom_theo_loai(all_warnings + canh_bao_gv, NHAN_LUU_Y),
        # LOI TRONG CHINH FILE (khac warningGroups - xem fate_audit): ma lop dung
        # cho 2 hoc phan, ten khac dau thanh 2 hoc phan, mot email 2 nguoi, dong
        # nhap trung... Import khong sai o dau ca, nhung du lieu ra khong dung y.
        "dataIssues": data_issues,
        "dataIssuesSummary": fate_audit.tom_tat(data_issues),
        "errors": loi[:20],
        "sampleRows": [
            {
                "timeSourceInfo": r.get("timeSourceInfo"),
                "excelRow": r["excelRow"], "courseCode": r["courseCode"],
                "courseName": r["courseName"], "classCode": r["classCode"],
                "program": r["program"], "teacherName": r["teacherName"],
                "day": r["day"], "periodStart": r["periodStart"], "periodEnd": r["periodEnd"],
            }
            for r in result["rows"][:8]
        ],
    }
