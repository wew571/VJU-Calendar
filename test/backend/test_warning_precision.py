import io

import openpyxl

from domain.excel_preview import build_import_preview_response
from domain.excel_rows import build_manual_data_from_rows
import fate_audit
import fate_export
import fate_import


def _row(**overrides):
    base = {
        "excelRow": 6,
        "courseCode": "CSE1001",
        "courseName": "Nhập môn lập trình",
        "credits": 3,
        "classCode": "CSE1001-1",
        "program": "ECE",
        "cohort": "VJU2026",
        "expectedStudents": 50,
        "teacherName": "TS. Nguyễn Văn A",
        "teacherOrg": "Trường ĐH Việt Nhật",
        "teacherTitle": "",
        "teacherEmail": "",
        "teacherPhone": "",
        "chuaPhanCong": False,
        "coTeacherNames": [],
        "coTeacherEmails": [],
        "coTeacherPhones": [],
        "coTeacherOrgs": [],
        "day": 0,
        "periodStart": 2,
        "periodEnd": 4,
        "duration": 3,
        "autoSchedule": False,
        "weekPattern": "all",
        "weekText": "",
        "soTiet": None,
        "soTietTho": "",
        "ltCredits": 2,
        "thCredits": 1,
        "location": "Hòa Lạc",
        "teachingMode": "Trực tiếp",
        "language": "",
        "otherRequirements": "",
        "notes": "",
        "coordinatorOverride": "",
        "prevTeacherName": "",
        "prevTeacherOrg": "",
        "teachingHoursLt": None,
        "teachingHoursTh": None,
    }
    base.update(overrides)
    return base


def test_note_week_pattern_distinguishes_frequency_from_partial_weeks():
    for noise in [
        "Xếp 3 tiết/tuần",
        "Xếp 2 tiết/tuần và 1 lịch online 1 tiết (tiết muộn tầm tiết 11 hoặc tiết 12)",
        "1 tuần 2 buổi sáng thứ 5 và chiều thứ 3",
    ]:
        assert not fate_import._note_has_week_pattern(noise), noise

    for real in [
        "Xếp phòng trong 1 tuần đầu",
        "7 tuần đầu dạy lớp HP6",
        "7 tuần sau dạy lớp HP7",
        "Tuần lẻ",
        "Tuần chẵn",
        "odd weeks",
    ]:
        assert fate_import._note_has_week_pattern(real), real


def test_org_abbreviation_and_intentional_one_period_skip_false_warnings():
    rows = [
        _row(excelRow=6, teacherOrg="Trường ĐH Việt Nhật", periodStart=11, periodEnd=11,
             duration=1, notes="1 lịch online 1 tiết"),
        _row(excelRow=7, classCode="CSE1001-2", teacherOrg="Trường Đại học Việt Nhật - ĐHQGHN",
             day=1, periodStart=2, periodEnd=4, duration=3),
    ]
    data, errs, warnings = build_manual_data_from_rows(rows)
    assert errs == []
    assert len(data["teachers"]) == 1
    kinds = {w["kind"] for w in warnings}
    assert "gop_giang_vien" not in kinds
    assert "so_tiet_qua_ngan" not in kinds


def test_fate_audit_precision_and_actionable_goi_y():
    rows = [
        # Different CTĐT/cohort sharing placeholder teacher & slot -> NOT duplicate
        _row(excelRow=10, classCode="FLF1107", program="MJM", cohort="VJU2026",
             teacherName="Phòng Đào tạo điều phối", chuaPhanCong=True),
        _row(excelRow=11, classCode="FLF1107", program="ECE", cohort="VJU2026",
             teacherName="Phòng Đào tạo điều phối", chuaPhanCong=True),
        # Real duplicate (same class, teacher, slot, program, cohort) -> flagged
        _row(excelRow=20, classCode="AET2017-1", program="BCSE", cohort="VJU2025",
             teacherName="Nguyễn Văn B", chuaPhanCong=False),
        _row(excelRow=21, classCode="AET2017-1", program="BCSE", cohort="VJU2025",
             teacherName="Nguyễn Văn B", chuaPhanCong=False),
        # Long legitimate course name -> NOT flagged as embedded note
        _row(excelRow=30, classCode="ECE4099", courseCode="ECE4099",
             courseName="Trí tuệ nhân tạo và những vấn đề hiện đại trong lĩnh vực Công nghệ và Kỹ thuật Xây dựng"),
        # Dash-spacing variant only -> NOT flagged as different course
        _row(excelRow=31, classCode="PHI1006", courseCode="PHI1006", courseName="Triết học Mác - Lênin"),
        _row(excelRow=32, classCode="PHI1006", courseCode="PHI1006", courseName="Triết học Mác-Lênin", day=2),
    ]
    issues = fate_audit.kiem_tra(rows, teachers={})
    by_kind = {g["loai"]: g for g in issues}
    assert by_kind["dong_nghi_trung_lap"]["so"] == 1
    assert "AET2017-1" in by_kind["dong_nghi_trung_lap"]["chiTiet"][0]["text"]
    assert "ten_hp_co_ghi_chu" not in by_kind
    assert "ma_lop_nhieu_hoc_phan" not in by_kind
    assert "ten_hp_khac_dau" not in by_kind
    for g in issues:
        assert g.get("goiY"), f"Missing goiY for {g['loai']}"

    buf = fate_export.build_issues_workbook(issues, "sample.xlsx")
    wb = openpyxl.load_workbook(io.BytesIO(buf.getvalue()))
    headers = [c.value for c in wb.active[1]]
    assert headers[-1] == "Gợi ý cách sửa"
    wb.close()

    # Grid preview suppresses redundant missing-column audit noise
    grid_result = {"sheet": "Thoi khoa bieu", "sourceKind": "grid", "columns": {}, "rows": [_row(cohort="", expectedStudents=None, credits=None)], "skipped": [], "warnings": []}
    data, errs, cbs = build_manual_data_from_rows(grid_result["rows"])
    assert not errs
    pv = build_import_preview_response(grid_result, data, errs, cbs, "grid.xlsx")
    assert pv["dataIssues"] == []
