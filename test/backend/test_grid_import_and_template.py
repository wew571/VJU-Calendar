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
