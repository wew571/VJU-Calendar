import io

import openpyxl

from domain.excel_rows import build_manual_data_from_rows
from domain.nhom_sinh_vien import hoc_truc_tuyen
from domain.programs import canonical_program_name, tach_phan, PROGRAM_PART_RE
import fate_import
import scheduler_core as sc


def test_program_aliases_and_location_normalization():
    assert canonical_program_name("EFTH") == "FTH"
    assert canonical_program_name("EMJM") == "MJM"
    assert canonical_program_name("EFTH+BCSE") == "BCSE+FTH"
    assert tach_phan("EFTH+EMJM", PROGRAM_PART_RE) == ["FTH", "MJM"]
    assert sc.chuan_dia_diem("Hoà Lạc") == "Hòa Lạc"
    assert sc.chuan_dia_diem("mỹ đình") == "Mỹ Đình"
    assert sc.chuan_dia_diem("online") == "Online"


def test_pure_online_vs_hybrid_rooms_and_student_time():
    pure = {"teaching_mode": "Online", "location": "Online", "notes": ""}
    hybrid_mode = {"teaching_mode": "Online + Trực tiếp", "location": "Mỹ Đình", "notes": ""}
    hybrid_note = {"teaching_mode": "Online", "location": "", "notes": "Có buổi off xen với online"}
    lms = {"teaching_mode": "LMS", "location": "", "notes": ""}

    assert sc.thuan_online(pure) is True
    assert hoc_truc_tuyen(pure) is True

    for s in (hybrid_mode, hybrid_note, lms):
        assert sc.thuan_online(s) is False
        assert hoc_truc_tuyen(s) is False


def test_campus_room_pool_enforced_in_guest_phase():
    data = {
        "params": {
            "numDays": 5, "slotsPerDay": 10, "duration": 2,
            "ltPool": 10, "labPool": 10,
            "campusPools": {"hoa lac": {"LT": 1}},
        },
        "programs": [0], "faculty_names": ["FATE"], "program_faculty": {0: 0},
        "program_names_reverse": {0: "BCSE"}, "coordinator_names": {0: "DPV"},
        "teachers": {
            0: {"id": 0, "name": "GV A", "type": "GUEST"},
            1: {"id": 1, "name": "GV B", "type": "GUEST"},
        },
        "sections": {
            0: {"id": 0, "program": 0, "program_ids": [0], "course_id": 0, "course_name": "M1",
                "teacher_id": 0, "teacher_ids": [0], "teacher_type": "GUEST",
                "room_type": "LT", "duration": 2, "location": "Hòa Lạc", "teaching_mode": "Trực tiếp"},
            1: {"id": 1, "program": 0, "program_ids": [0], "course_id": 1, "course_name": "M2",
                "teacher_id": 1, "teacher_ids": [1], "teacher_type": "GUEST",
                "room_type": "LT", "duration": 2, "location": "Hòa Lạc", "teaching_mode": "Trực tiếp"},
        },
        # Both forced into identical slot 1 -> campus pool 1 allows only 1 placed.
        "submissions": {0: [1], 1: [1]},
        "forced_conflict_teacher_ids": set(),
        "hoc_chung": [],
    }
    res = sc.solve_guest_phase(data)
    assert len(res["lessons"]) == 1
    assert len(res["unplaced"]) == 1


def test_saturday_warning_requires_teacher_consent():
    row = {
        "excelRow": 10, "courseCode": "ECE4001", "courseName": "Đồ án", "credits": 3,
        "classCode": "ECE4001-1", "program": "ECE", "cohort": "VJU2024",
        "expectedStudents": 40, "teacherName": "TS. Nguyễn Tiến Dũng",
        "teacherOrg": "Trường ĐH Việt Nhật", "teacherTitle": "", "teacherEmail": "", "teacherPhone": "",
        "chuaPhanCong": False, "coTeacherNames": [], "coTeacherEmails": [],
        "coTeacherPhones": [], "coTeacherOrgs": [], "day": 5, "periodStart": 2, "periodEnd": 4,
        "duration": 3, "autoSchedule": False, "weekPattern": "all", "weekText": "",
        "soTiet": 3, "soTietTho": "", "ltCredits": 3, "thCredits": 0,
        "location": "Mỹ Đình", "teachingMode": "Trực tiếp", "language": "",
        "otherRequirements": "", "notes": "", "coordinatorOverride": "",
        "prevTeacherName": "", "prevTeacherOrg": "", "teachingHoursLt": None, "teachingHoursTh": None,
    }
    _, errs, warnings = build_manual_data_from_rows([row])
    assert errs == []
    sat = [w for w in warnings if w["kind"] == "ngay_ngoai_quy_dinh_giu_nguyen"]
    assert len(sat) == 1
    assert "cần liên hệ và xác nhận giảng viên đồng ý" in sat[0]["detail"]


def test_cohort_sheet_workbook_imports_with_email_enrichment_and_noon_break():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "FATE2026"
    ws.cell(1, 4, "Khóa VJU2026")
    ws.cell(3, 1, "Day")
    ws.cell(3, 2, "Session")
    ws.cell(3, 3, "Time")
    ws.cell(3, 4, "BCSE (150)")
    ws.cell(3, 5, "EFTH (55)")
    ws.cell(4, 1, "Thứ 2 (Mon)")
    ws.cell(4, 2, 4)
    ws.cell(5, 2, 5)
    ws.cell(6, 2, "-")
    ws.cell(6, 3, "12:00-12:50")
    ws.cell(7, 2, 6)
    ws.cell(4, 4, "Giải tích 1\nTS. Lê Xuân Thanh\nQG-GD1-203")
    ws.merge_cells("D4:E5")
    ws.cell(7, 4, "Triết học (lịch học theo hướng dẫn của Phòng ĐT)")

    em = wb.create_sheet("Email giảng viên")
    em.cell(11, 4, "TS.")
    em.cell(11, 5, "Lê Xuân Thanh")
    em.cell(11, 6, "Viện Toán học")
    em.cell(11, 7, "lxthanh@math.ac.vn")

    buf = io.BytesIO()
    wb.save(buf)
    wb.close()

    res, err = fate_import.read_rows(io.BytesIO(buf.getvalue()))
    assert err is None
    assert res["sourceKind"] == "cohort_sheet"
    assert len(res["rows"]) == 2
    r1, r2 = res["rows"]
    assert r1["cohort"] == "VJU2026"
    assert r1["program"] == "BCSE+FTH"
    assert r1["expectedStudents"] == 205
    assert r1["periodStart"] == 4 and r1["periodEnd"] == 5 and r1["duration"] == 2
    assert r1["location"] == "Hòa Lạc"
    assert r1["teacherOrg"] == "Viện Toán học"
    assert r1["teacherEmail"] == "lxthanh@math.ac.vn"
    assert r1["teacherTitle"] == ""  # Title already present in teacherName; never double "TS. TS."
    assert r2["chuaPhanCong"] is True
    assert r2["teacherName"] == "Phòng Đào tạo điều phối"

    data, errs, _ = build_manual_data_from_rows(res["rows"])
    assert errs == []
    assert len(data["sections"]) == 2
    assert sc.chuan_dia_diem("GĐ-3101") == "Hòa Lạc"
    assert sc.chuan_dia_diem("GĐ3105") == "Hòa Lạc"
    assert sc.chuan_dia_diem("MĐ-504") == "Mỹ Đình"


def test_cohort_sheet_merges_non_adjacent_ghep_classes():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "FATE2025"
    ws.cell(1, 4, "Khóa VJU2025")
    ws.cell(3, 1, "Day"); ws.cell(3, 2, "Session"); ws.cell(3, 3, "Time")
    ws.cell(3, 4, "BCSE (100)"); ws.cell(3, 5, "ECE (50)"); ws.cell(3, 6, "MJM (40)")
    ws.cell(4, 1, "Thứ 2 (Mon)"); ws.cell(4, 2, 6); ws.cell(5, 2, 7)
    ws.cell(4, 4, "Luật và Xã hội\nPGS.TS. Phan Thị Thanh Thủy\nGĐ3102")
    ws.merge_cells("D4:D5")
    ws.cell(4, 6, "Luật và Xã hội (ghép với BCSE)\nPGS.TS. Phan Thị Thanh Thủy\nGĐ3102")
    ws.merge_cells("F4:F5")
    buf = io.BytesIO(); wb.save(buf); wb.close()
    res, err = fate_import.read_rows(io.BytesIO(buf.getvalue()))
    assert err is None
    assert len(res["rows"]) == 1
    assert res["rows"][0]["program"] == "BCSE+MJM"
    assert res["rows"][0]["expectedStudents"] == 140
    assert res["rows"][0]["location"] == "Hòa Lạc"
