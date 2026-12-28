import io

import openpyxl

from app import app
from client_helpers import AuthenticatedTestClient
from database import create_user, initialize_database
import fate_import
from domain.excel_rows import build_manual_data_from_rows


def _client_as(db_path, role, username, program=None):
    app.config["DATABASE_PATH"] = str(db_path)
    app.config["TESTING"] = True
    initialize_database(db_path)
    create_user(username, "test-password-long", role, program=program, path=db_path)
    app.test_client_class = AuthenticatedTestClient
    c = app.test_client()
    r = c.post("/api/auth/login", json={"username": username, "password": "test-password-long"})
    assert r.status_code == 200
    c.csrf_token = r.get_json()["csrfToken"]
    return c


def test_blank_template_27_cols_structure_and_accessible_to_all_roles(tmp_path):
    """Any authenticated role (including viewer and gdct) can download the blank 27-col template."""
    viewer = _client_as(tmp_path / "u1.sqlite3", role="viewer", username="viewer_tpl")
    res = viewer.get("/api/manual/template/blank.xlsx?semester=HỌC+KỲ+1+NĂM+HỌC+2026-2027")
    assert res.status_code == 200
    assert "spreadsheetml" in res.mimetype

    wb = openpyxl.load_workbook(io.BytesIO(res.data))
    assert wb.sheetnames[0] == "Giảng dạy cho FATE & BJS"
    assert "Thống kê số lớp HP" in wb.sheetnames
    assert "Hướng dẫn" in wb.sheetnames

    ws = wb["Giảng dạy cho FATE & BJS"]
    assert ws.freeze_panes == "D8"
    assert "HỌC KỲ 1 NĂM HỌC 2026-2027" in (ws["A3"].value or "")
    # Verify key 27-column headers on rows 5-7
    assert ws["A5"].value == "TT"
    assert ws["B5"].value == "Mã học phần"
    assert ws["C5"].value == "Tên học phần"
    assert ws["F5"].value == "Số tiết"
    assert ws["L7"].value == "Thứ"
    assert ws["M7"].value == "Tiết đầu"
    assert ws["N7"].value == "Tiết cuối"
    assert ws["O7"].value == "Học hàm, học vị"
    assert ws["P7"].value == "Họ và tên"
    assert ws["Q7"].value == "Cơ quan công tác"
    assert ws["S7"].value == "Số điện thoại"
    assert ws["AA5"].value == "Giảng viên điều phối học phần"
    wb.close()


def test_template_export_from_edited_rows_roundtrips_100_percent(tmp_path):
    """Exporting user-edited rows on the web produces a 27-col .xlsx that imports back cleanly."""
    gdct = _client_as(tmp_path / "u2.sqlite3", role="gdct", program="FTH", username="gdct_tpl")
    payload = {
        "semesterLabel": "HỌC KỲ 1 NĂM HỌC 2026-2027",
        "rows": [
            {
                "tt": "1",
                "courseCode": "FTH2002",
                "courseName": "Sinh học người",
                "credits": "2",
                "classCode": "FTH2002",
                "soTiet": "3",
                "ltCredits": "30",
                "thCredits": "0",
                "cohort": "VJU2025",
                "program": "FTH",
                "expectedStudents": "40",
                "thu": "",
                "tietDau": "",
                "tietCuoi": "",
                "teacherTitle": "PGS.TS.",
                "teacherName": "Nguyễn Đình Thắng",
                "teacherOrg": "Trường Đại học Việt Nhật",
                "teacherEmail": "nd.thang@vju.ac.vn",
                "teacherPhone": "0988123456",
                "teachingHoursLt": "15",
                "teachingHoursTh": "0",
                "location": "Hòa Lạc",
                "teachingMode": "Trực tiếp",
                "language": "Tiếng Việt",
                "otherRequirements": "",
                "notes": "",
                "coordinatorOverride": "Vũ Văn In",
            },
            {
                # Co-teacher line (empty courseCode/courseName/classCode)
                "tt": "",
                "courseCode": "",
                "courseName": "",
                "credits": "",
                "classCode": "",
                "soTiet": "",
                "ltCredits": "",
                "thCredits": "",
                "cohort": "",
                "program": "",
                "expectedStudents": "",
                "thu": "",
                "tietDau": "",
                "tietCuoi": "",
                "teacherTitle": "TS.",
                "teacherName": "Đặng Minh Hiếu",
                "teacherOrg": "Trường Đại học Việt Nhật",
                "teacherEmail": "dm.hieu@vju.ac.vn",
                "teacherPhone": "",
                "teachingHoursLt": "15",
                "teachingHoursTh": "0",
                "location": "Hòa Lạc",
                "teachingMode": "Trực tiếp",
                "language": "Tiếng Việt",
                "otherRequirements": "",
                "notes": "",
                "coordinatorOverride": "",
            },
            {
                "tt": "2",
                "courseCode": "AET2014",
                "courseName": "Nhập môn lập trình",
                "credits": "2",
                "classCode": "AET2014-6",
                "soTiet": "",
                "ltCredits": "15",
                "thCredits": "30",
                "cohort": "VJU2025",
                "program": "FTH+ESAS",
                "expectedStudents": "60",
                "thu": "6",
                "tietDau": "6",
                "tietCuoi": "9",
                "teacherTitle": "ThS.",
                "teacherName": "Đinh Đức Mạnh",
                "teacherOrg": "Trường ĐH FPT",
                "teacherEmail": "manh.dev.2010@gmail.com",
                "teacherPhone": "0912000111",
                "teachingHoursLt": "15",
                "teachingHoursTh": "30",
                "location": "Hòa Lạc",
                "teachingMode": "Trực tiếp",
                "language": "Tiếng Việt",
                "otherRequirements": "Phòng máy",
                "notes": "",
                "coordinatorOverride": "",
            },
        ],
    }

    res = gdct.post("/api/manual/template/export", json=payload)
    assert res.status_code == 200
    assert "spreadsheetml" in res.mimetype

    # Leading zero in phone preserved as string
    wb = openpyxl.load_workbook(io.BytesIO(res.data))
    ws = wb["Giảng dạy cho FATE & BJS"]
    assert ws["S8"].value == "0988123456"
    assert ws["S8"].number_format == "@"
    wb.close()

    # Round-trip through fate_import.read_rows
    parsed, err = fate_import.read_rows(io.BytesIO(res.data))
    assert err is None
    assert parsed["sheet"] == "Giảng dạy cho FATE & BJS"
    assert len(parsed["rows"]) == 2

    first, second = parsed["rows"]
    assert first["courseCode"] == "FTH2002"
    assert first["soTiet"] == 3
    assert first["autoSchedule"] is True
    assert first["teacherName"] == "Nguyễn Đình Thắng"
    assert first["coTeacherNames"] == ["Đặng Minh Hiếu"]
    assert first["teacherPhone"] == "0988123456"
    assert first["coordinatorOverride"] == "Vũ Văn In"

    assert second["classCode"] == "AET2014-6"
    assert second["program"] == "FTH+ESAS"
    assert second["day"] == 4  # Thứ 6
    assert second["periodStart"] == 6
    assert second["periodEnd"] == 9
    assert second["expectedStudents"] == 60

    data, row_errors, _ = build_manual_data_from_rows(parsed["rows"])
    assert row_errors == []
    assert len(data["sections"]) == 2


def test_template_parse_and_import_preview_permissions(tmp_path):
    """Any role can parse a file into template draft; only assistant can push directly to import preview."""
    db_path = tmp_path / "shared_tpl.sqlite3"
    viewer = _client_as(db_path, role="viewer", username="viewer_tpl2")
    assistant = _client_as(db_path, role="assistant", username="assistant_tpl2")
    blank = viewer.get("/api/manual/template/blank.xlsx?includeExamples=1")
    assert blank.status_code == 200

    parsed_res = viewer.post(
        "/api/manual/template/parse",
        data={"file": (io.BytesIO(blank.data), "mau.xlsx")},
    )
    assert parsed_res.status_code == 200
    assert len(parsed_res.json["rows"]) >= 4

    # Viewer cannot push directly to official import preview (requires manage_data)
    denied = viewer.post("/api/manual/template/import-preview", json={
        "semesterLabel": "HK1 2026-2027",
        "rows": parsed_res.json["rows"],
    })
    assert denied.status_code == 403

    # Assistant can push directly to 2-step preview and commit
    prev = assistant.post("/api/manual/template/import-preview", json={
        "semesterLabel": "HK1 2026-2027",
        "rows": parsed_res.json["rows"],
    })
    assert prev.status_code == 200
    assert prev.json["importId"]
    assert prev.json["summary"]["soLopDungDuoc"] >= 3

    commit = assistant.post("/api/manual/import/commit", json={
        "importId": prev.json["importId"],
        "mode": "replace",
    })
    assert commit.status_code == 200
    assert len(commit.json["classes"]) >= 3

    # From-current also works for any logged-in role after commit
    from_cur = viewer.get("/api/manual/template/from-current?clearTimes=1")
    assert from_cur.status_code == 200
    assert len(from_cur.json["rows"]) >= 3
    assert all(r["thu"] == "" and r["tietDau"] == "" for r in from_cur.json["rows"])
