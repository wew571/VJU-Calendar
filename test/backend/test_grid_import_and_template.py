import io

import openpyxl

from domain.excel_rows import build_manual_data_from_rows
import fate_export_luoi
import fate_import


def test_template_downloads_and_roundtrips(assistant_client):
    res = assistant_client.get("/api/manual/import/template.xlsx")
    assert res.status_code == 200
    assert "spreadsheetml" in res.mimetype

    wb = openpyxl.load_workbook(io.BytesIO(res.data))
    assert "FATE" in wb.sheetnames
    assert "Huong dan" in wb.sheetnames
    wb.close()

    parsed, err = fate_import.read_rows(io.BytesIO(res.data))
    assert err is None
    assert parsed["sheet"] == "FATE"
    assert len(parsed["rows"]) == 2
    assert parsed["rows"][0]["day"] == 0
    assert parsed["rows"][0]["periodStart"] == 1
    assert parsed["rows"][0]["periodEnd"] == 3
    assert parsed["rows"][1]["autoSchedule"] is True

    data, row_errors, _ = build_manual_data_from_rows(parsed["rows"])
    assert row_errors == []
    assert len(data["sections"]) == 2


def test_grid_export_imports_back_cleanly(assistant_client):
    buf = fate_export_luoi.build_workbook({
        "label": "HK1 2026-2027",
        "moTaBoLoc": "Toàn khoa",
        "numDays": 7,
        "slotsPerDay": 12,
        "tenNgay": ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "CN"],
        "soCotMoiNgay": [2, 1, 1, 1, 1, 1, 1],
        "cells": [
            {
                "day": 0, "period": 0, "duration": 3, "col": 0,
                "maLop": "ECE2011-1", "loaiPhong": "LAB",
                "daGhim": True, "coVanDe": True, "hocChung": 2,
                "tenMon": "Đồ án 1: Kết cấu công trình (ECE2011)",
                "giangVien": "TS. Nguyễn Văn A (GV#7)",
                "soTiet": 3, "diaDiem": "Hòa Lạc",
                "khacCoSo": "Mỹ Đình",
                "mau": {"bg": "#fffbeb", "border": "#f59e0b", "text": "#92400e"},
            },
            {
                "day": 0, "period": 0, "duration": 2, "col": 1,
                "maLop": "#2", "loaiPhong": "LT",
                "tenMon": "Kỹ thuật lập trình (CSE1002)",
                "giangVien": "Phòng Đào tạo điều phối (GV#0)",
                "soTiet": 2, "diaDiem": "Mỹ Đình",
                "mau": {"bg": "#eff6ff", "border": "#3b82f6", "text": "#1e40af"},
            },
        ],
    })
    raw = buf.getvalue()
    parsed, err = fate_import.read_rows(io.BytesIO(raw))
    assert err is None
    assert parsed["sheet"] == "Thoi khoa bieu"
    assert len(parsed["rows"]) == 2

    first, second = parsed["rows"]
    assert first["classCode"] == "ECE2011-1"
    assert first["courseCode"] == "ECE2011"
    assert first["courseName"] == "Đồ án 1: Kết cấu công trình"
    assert first["teacherName"] == "TS. Nguyễn Văn A"
    assert first["chuaPhanCong"] is False
    assert first["day"] == 0
    assert first["periodStart"] == 1
    assert first["periodEnd"] == 3
    assert first["duration"] == 3
    assert first["location"] == "Hòa Lạc"

    assert second["classCode"] == ""
    assert second["courseCode"] == "CSE1002"
    assert second["chuaPhanCong"] is True
    assert second["periodStart"] == 1
    assert second["periodEnd"] == 2
    assert second["location"] == "Mỹ Đình"

    kinds = {w["kind"] for w in parsed["warnings"]}
    assert "grid_import" in kinds
    assert "grid_hoc_chung" in kinds

    data, row_errors, _ = build_manual_data_from_rows(parsed["rows"])
    assert row_errors == []
    assert len(data["sections"]) == 2

    # API preview endpoint also accepts grid files directly.
    preview = assistant_client.post(
        "/api/manual/import/preview",
        data={"file": (io.BytesIO(raw), "luoi-tkb.xlsx")},
    )
    assert preview.status_code == 200
    assert preview.json["summary"]["soLopDungDuoc"] == 2


def test_unrecognized_xlsx_still_returns_error():
    wb = openpyxl.Workbook()
    wb.active.append(["Cot la", "Gia tri"])
    wb.active.append(["a", "b"])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    parsed, err = fate_import.read_rows(io.BytesIO(buf.getvalue()))
    assert parsed is None
    assert "Không tìm thấy bảng dữ liệu học phần" in err


def test_standalone_grid_preserves_lab_program_and_flexible_headers():
    """Standalone 1-sheet grid preserves LAB room_type, infers CTĐT, handles flexible headers."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Thoi khoa bieu"
    ws["A1"] = "THỜI KHÓA BIỂU HK1 2026-2027 (2)"
    ws["A2"] = "Giảng viên: Vũ Văn In (GV#88)"
    # Header shifted to start at column B with numeric period labels (1, 2, 3...)
    ws["B4"] = "Ca/Tiết"
    ws["C4"] = "Thứ 2"
    ws["D4"] = "Thứ 3"
    ws["E4"] = "Thứ 6"
    for p in range(1, 7):
        ws.cell(row=4 + p, column=2, value=p)

    ws["E6"] = (
        "FTH3013 📌 · LAB\n"
        "Kiểm soát và quản lý chất lượng thực phẩm (FTH3013)\n"
        "Vũ Văn In (GV#88)\n"
        "4 tiết · Mỹ Đình"
    )
    ws.merge_cells("E6:E9")

    ws["C5"] = (
        "FTH2010 · LT\n"
        "Vật lý và hoá học của thực phẩm (FTH2010)\n"
        "2 tiết · Mỹ Đình"
    )
    ws.merge_cells("C5:C6")

    buf = io.BytesIO()
    wb.save(buf)
    wb.close()

    parsed, err = fate_import.read_rows(io.BytesIO(buf.getvalue()))
    assert err is None
    assert parsed["sourceKind"] == "grid"
    assert len(parsed["rows"]) == 2

    by_code = {r["classCode"]: r for r in parsed["rows"]}
    lab_row = by_code["FTH3013"]
    assert lab_row["roomType"] == "LAB"
    assert lab_row["program"] == "FTH"
    assert lab_row["day"] == 4  # Thứ 6
    assert lab_row["periodStart"] == 2
    assert lab_row["periodEnd"] == 5
    assert lab_row["teacherName"] == "Vũ Văn In"

    lt_row = by_code["FTH2010"]
    assert lt_row["roomType"] == "LT"
    assert lt_row["program"] == "FTH"
    # Missing teacher line falls back to Row 2 "Giảng viên: Vũ Văn In (GV#88)"
    assert lt_row["teacherName"] == "Vũ Văn In"

    data, row_errors, _ = build_manual_data_from_rows(parsed["rows"])
    assert row_errors == []
    secs = {s["class_code"]: s for s in data["sections"].values()}
    assert secs["FTH3013"]["room_type"] == "LAB"
    assert secs["FTH2010"]["room_type"] == "LT"
    assert secs["FTH3013"]["program_raw"] == "FTH"


def test_grid_export_with_source_sheet_roundtrips_losslessly_and_tracks_grid_edits(assistant_client):
    """Exporting a grid embeds 'Du lieu goc' (full metadata); re-importing preserves all fields
    AND picks up cell moves made directly on 'Thoi khoa bieu' in Excel."""
    source_classes = [
        {
            "sectionId": 10,
            "courseCode": "FTH3013",
            "courseName": "Kiểm soát và quản lý chất lượng thực phẩm",
            "credits": 3,
            "classCode": "FTH3013-1",
            "ltCredits": 30,
            "thCredits": 30,
            "cohort": "VJU2023",
            "programName": "FTH",
            "expectedStudents": 45,
            "day": 4,
            "periodStart": 2,
            "periodEnd": 5,
            "duration": 4,
            "teacherTitle": "TS.",
            "teacherName": "Vũ Văn In",
            "teacherOrg": "Trường Đại học Việt Nhật",
            "teacherEmail": "vv.in@vju.ac.vn",
            "teacherPhone": "0901234567",
            "teachingHoursLt": 30,
            "teachingHoursTh": 30,
            "location": "Mỹ Đình",
            "teachingMode": "Trực tiếp",
            "language": "Tiếng Việt",
            "otherRequirements": "Phòng lab thực phẩm",
            "notes": "Ưu tiên sáng",
            "coordinatorOverride": "Đặng Minh Hiếu",
            "teachers": [
                {
                    "name": "Vũ Văn In",
                    "title": "TS.",
                    "org": "Trường Đại học Việt Nhật",
                    "email": "vv.in@vju.ac.vn",
                    "phone": "0901234567",
                }
            ],
        },
        {
            "sectionId": 11,
            "courseCode": "FTH2002",
            "courseName": "Sinh học người",
            "credits": 2,
            "classCode": "FTH2002-1",
            "ltCredits": 30,
            "thCredits": 0,
            "cohort": "VJU2025",
            "programName": "FTH",
            "expectedStudents": 40,
            "day": None,
            "periodStart": None,
            "periodEnd": None,
            "duration": 3,
            "durationAssumed": False,
            "teacherTitle": "PGS.TS.",
            "teacherName": "Nguyễn Đình Thắng",
            "teacherOrg": "Trường Đại học Việt Nhật",
            "teacherEmail": "nd.thang@vju.ac.vn",
            "teacherPhone": "",
            "location": "Hòa Lạc",
            "teachingMode": "Trực tiếp",
            "language": "Tiếng Việt",
            "teachers": [
                {
                    "name": "Nguyễn Đình Thắng",
                    "title": "PGS.TS.",
                    "org": "Trường Đại học Việt Nhật",
                    "email": "nd.thang@vju.ac.vn",
                    "phone": "",
                }
            ],
        },
    ]

    buf = fate_export_luoi.build_workbook(
        {
            "label": "HK1 2026-2027",
            "moTaBoLoc": "Chương trình: FTH",
            "numDays": 7,
            "slotsPerDay": 12,
            "tenNgay": ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "CN"],
            "soCotMoiNgay": [1, 1, 1, 1, 1, 1, 1],
            "cells": [
                {
                    "sectionIds": [10],
                    "day": 4, "period": 1, "duration": 4, "col": 0,
                    "maLop": "FTH3013-1", "loaiPhong": "LAB", "daGhim": True,
                    "tenMon": "Kiểm soát và quản lý chất lượng thực phẩm (FTH3013)",
                    "giangVien": "Vũ Văn In (GV#88)",
                    "soTiet": 4, "diaDiem": "Mỹ Đình",
                    "mau": {"bg": "#ccfbf1", "border": "#0d9488", "text": "#115e59"},
                },
            ],
        },
        source_classes=source_classes,
    )
    raw = buf.getvalue()

    # 1) Unmodified round-trip keeps all 27-col metadata + waiting class
    wb_check = openpyxl.load_workbook(io.BytesIO(raw))
    assert "Thoi khoa bieu" in wb_check.sheetnames
    assert "Du lieu goc" in wb_check.sheetnames
    wb_check.close()

    parsed, err = fate_import.read_rows(io.BytesIO(raw))
    assert err is None
    assert len(parsed["rows"]) == 2
    by_code = {r["classCode"]: r for r in parsed["rows"]}
    placed = by_code["FTH3013-1"]
    assert placed["cohort"] == "VJU2023"
    assert placed["program"] == "FTH"
    assert placed["expectedStudents"] == 45
    assert placed["teacherOrg"] == "Trường Đại học Việt Nhật"
    assert placed["teacherEmail"] == "vv.in@vju.ac.vn"
    assert placed["teacherTitle"] == "TS."
    assert placed["coordinatorOverride"] == "Đặng Minh Hiếu"
    assert placed["day"] == 4 and placed["periodStart"] == 2 and placed["periodEnd"] == 5

    waiting = by_code["FTH2002-1"]
    assert waiting["autoSchedule"] is True
    assert waiting["soTiet"] == 3
    assert waiting["cohort"] == "VJU2025"

    data, row_errors, _ = build_manual_data_from_rows(parsed["rows"])
    assert row_errors == []
    teachers_by_name = {t["name"]: t for t in data["teachers"].values()}
    assert teachers_by_name["Vũ Văn In"]["type"] == "RESIDENT"

    # 2) Move FTH3013-1 on Sheet 1 ("Thoi khoa bieu") in Excel from Thứ 6 (col F, rows 6-9)
    #    to Thứ 3 (col C, rows 5-7, 3 periods) and verify import picks up the new time
    #    while preserving all 27-column metadata from "Du lieu goc".
    wb_edit = openpyxl.load_workbook(io.BytesIO(raw))
    ws_grid = wb_edit["Thoi khoa bieu"]
    old_val = ws_grid["F6"].value
    ws_grid.unmerge_cells("F6:F9")
    ws_grid["F6"].value = None
    ws_grid["C5"].value = old_val
    ws_grid.merge_cells("C5:C7")
    edited_buf = io.BytesIO()
    wb_edit.save(edited_buf)
    wb_edit.close()

    parsed_edit, err_edit = fate_import.read_rows(io.BytesIO(edited_buf.getvalue()))
    assert err_edit is None
    by_code_edit = {r["classCode"]: r for r in parsed_edit["rows"]}
    moved = by_code_edit["FTH3013-1"]
    assert moved["day"] == 1  # Thứ 3
    assert moved["periodStart"] == 1
    assert moved["periodEnd"] == 3
    assert moved["duration"] == 3
    # Full metadata still intact!
    assert moved["cohort"] == "VJU2023"
    assert moved["teacherOrg"] == "Trường Đại học Việt Nhật"
    assert moved["teacherEmail"] == "vv.in@vju.ac.vn"
    assert any(w["kind"] == "grid_overlay_moved" for w in parsed_edit["warnings"])

    # 3) Clearing the moved cell turns the class into autoSchedule (waiting),
    #    and typing a new cell on the grid appends a brand-new class.
    wb_edit2 = openpyxl.load_workbook(io.BytesIO(raw))
    ws_grid2 = wb_edit2["Thoi khoa bieu"]
    ws_grid2.unmerge_cells("F6:F9")
    ws_grid2["F6"].value = None
    ws_grid2["B5"].value = "ECE2011-1 · LAB\nĐồ án 1 (ECE2011)\nNguyễn Ngọc Vinh\n2 tiết · Mỹ Đình"
    ws_grid2.merge_cells("B5:B6")
    buf2 = io.BytesIO()
    wb_edit2.save(buf2)
    wb_edit2.close()

    parsed_edit2, err_edit2 = fate_import.read_rows(io.BytesIO(buf2.getvalue()))
    assert err_edit2 is None
    by_code2 = {r["classCode"]: r for r in parsed_edit2["rows"]}
    assert by_code2["FTH3013-1"]["autoSchedule"] is True
    assert by_code2["ECE2011-1"]["day"] == 0
    assert by_code2["ECE2011-1"]["roomType"] == "LAB"
    # Subtitle says "Chương trình: FTH", so newly added grid cells inherit FTH
    assert by_code2["ECE2011-1"]["program"] == "FTH"
    kinds2 = {w["kind"] for w in parsed_edit2["warnings"]}
    assert "grid_overlay_cleared" in kinds2
    assert "grid_overlay_added" in kinds2


def test_export_luoi_endpoint_embeds_source_sheet_and_roundtrips_api(assistant_client):
    """POST /api/manual/export-luoi embeds 'Du lieu goc' from active data, and
    uploading that .luoi.xlsx back to /api/manual/import/preview keeps full metadata."""
    assert assistant_client.post("/api/manual/init").status_code == 200
    t_res = assistant_client.post("/api/manual/teacher", json={
        "name": "TS. Vũ Văn In",
        "teacherType": "RESIDENT",
        "org": "Trường Đại học Việt Nhật",
        "email": "vv.in@vju.ac.vn",
        "phone": "0912345678",
    })
    assert t_res.status_code == 200
    tid = t_res.json["teachers"][-1]["id"]

    c_res = assistant_client.post("/api/manual/course", json={
        "code": "FTH3013",
        "name": "Kiểm soát chất lượng thực phẩm",
        "credits": 3,
    })
    assert c_res.status_code == 200
    cid = c_res.json["courses"][-1]["id"]

    s_res = assistant_client.post("/api/manual/section", json={
        "teacherIds": [tid],
        "courseId": cid,
        "classCode": "FTH3013-1",
        "program": "FTH",
        "cohort": "VJU2023",
        "expectedStudents": 50,
        "duration": 3,
        "day": 4,
        "periodStart": 2,
        "periodEnd": 4,
        "ltCredits": 30,
        "thCredits": 30,
        "location": "Mỹ Đình",
    })
    assert s_res.status_code == 200
    sid = s_res.json["classes"][-1]["sectionId"]

    exp = assistant_client.post("/api/manual/export-luoi", json={
        "label": "HK1 2026-2027",
        "moTaBoLoc": "Chương trình: FTH",
        "numDays": 7,
        "slotsPerDay": 12,
        "tenNgay": ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "CN"],
        "soCotMoiNgay": [1, 1, 1, 1, 1, 1, 1],
        "cells": [{
            "sectionIds": [sid],
            "day": 4, "period": 1, "duration": 3, "col": 0,
            "maLop": "FTH3013-1", "loaiPhong": "LAB",
            "tenMon": "Kiểm soát chất lượng thực phẩm (FTH3013)",
            "giangVien": "TS. Vũ Văn In",
            "soTiet": 3, "diaDiem": "Mỹ Đình",
            "mau": {"bg": "#ccfbf1", "border": "#0d9488", "text": "#115e59"},
        }],
        "waitingSectionIds": [],
    })
    assert exp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(exp.data))
    assert wb.sheetnames == ["Thoi khoa bieu", "Du lieu goc"]
    wb.close()

    prev = assistant_client.post(
        "/api/manual/import/preview",
        data={"file": (io.BytesIO(exp.data), "FATE.TKB.HK1.luoi.xlsx")},
    )
    assert prev.status_code == 200
    assert prev.json["summary"]["sheet"] == "Du lieu goc"
    assert prev.json["summary"]["soLopDungDuoc"] == 1

    commit = assistant_client.post("/api/manual/import/commit", json={
        "importId": prev.json["importId"],
        "mode": "replace",
    })
    assert commit.status_code == 200
    cls = commit.json["classes"][0]
    assert cls["classCode"] == "FTH3013-1"
    assert cls["cohort"] == "VJU2023"
    assert cls["programName"] == "FTH"
    assert cls["expectedStudents"] == 50
    assert cls["roomType"] == "LAB"
    assert commit.json["teachers"][0]["type"] == "RESIDENT"


def test_merge_standalone_grid_preserves_existing_resident_teacher_type():
    """Merging a 1-sheet standalone grid into existing data keeps existing teacher's RESIDENT type."""
    from domain.merge import gop_manual_data

    existing_rows = [{
        "excelRow": 8, "weekPattern": "all", "weekText": "",
        "courseCode": "FTH2009", "courseName": "Môn có sẵn", "credits": 2,
        "classCode": "FTH2009-1", "soTiet": 2, "soTietTho": "",
        "ltCredits": 30, "thCredits": 0, "cohort": "VJU2024", "program": "FTH",
        "expectedStudents": 40, "teacherTitle": "TS.", "teacherName": "Vũ Văn In",
        "chuaPhanCong": False, "coTeacherNames": [], "coTeacherEmails": [],
        "coTeacherPhones": [], "coTeacherOrgs": [], "teacherOrg": "Trường Đại học Việt Nhật",
        "teacherEmail": "vv.in@vju.ac.vn", "teacherPhone": "",
        "teachingHoursLt": 30, "teachingHoursTh": 0, "location": "Mỹ Đình",
        "teachingMode": "Trực tiếp", "language": "Tiếng Việt",
        "otherRequirements": "", "notes": "", "coordinatorOverride": "",
        "prevTeacherName": "", "prevTeacherOrg": "", "roomType": "LT",
        "day": 1, "periodStart": 5, "periodEnd": 6, "autoSchedule": False, "duration": 2,
    }]
    cu, _, _ = build_manual_data_from_rows(existing_rows)

    grid_rows = [{
        **existing_rows[0],
        "courseCode": "FTH3013", "courseName": "Môn từ lưới", "classCode": "FTH3013-1",
        "teacherOrg": "", "teacherEmail": "", "roomType": "LAB",
        "day": 4, "periodStart": 2, "periodEnd": 5, "duration": 4, "soTiet": 4,
    }]
    moi, _, _ = build_manual_data_from_rows(grid_rows)
    assert moi["teachers"][0]["type"] == "GUEST"  # standalone had no org

    gop_manual_data(cu, moi)
    added = [s for s in cu["sections"].values() if s["class_code"] == "FTH3013-1"][0]
    assert added["teacher_type"] == "RESIDENT"
    assert added["room_type"] == "LAB"


