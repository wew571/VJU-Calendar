import fate_import as fi


def parse(*values):
    return fi.parse_time_sources(values, dict(zip(("thu", "tietDau", "tietCuoi", "timeText"), range(4))), 8)


def test_multiple_days_repeat_single_range_and_warn():
    result = parse("2\n3\n4", 11, 13, "Chủ nhật, tiết 6–8")
    assert result["meetings"] == [(0, 11, 13), (1, 11, 13), (2, 11, 13)]
    assert result["preferredMeetings"] == [(6, 6, 8)]
    assert result["sourceCells"]["thu"] == "A8"
    assert result["repeatReview"]
    assert len(result["warnings"]) >= 2


def test_text_is_never_committed_and_bad_lists_are_not_zipped():
    assert parse(None, None, None, "Thứ 3, tiết 7-9")["meetings"] == []
    assert parse(None, None, None, "Thứ 5")["preferredMeetings"] == []
    for day in ["2\n3\n4", "2\nx\n4"]:
        result = parse(day, "1\n6", "4\n9", None)
        assert result["warnings"] and not result["meetings"]


def test_two_meetings_from_real_workbook_layout(tmp_path):
    import openpyxl
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["Mã học phần", "Tên học phần", "Mã lớp học phần", "Họ và tên",
                  "Thời gian (Thứ, Tiết)", "Thứ", "Tiết đầu", "Tiết cuối", "Số SV", "CTĐT"])
    sheet.append(["A", "Toán", "A1", "An", "Thứ 3, tiết 2-4", "5\n7 (online)", "2\n4", "5\n6", 50, "ECE"])
    sheet.append([None, None, None, "Bình", "Thứ 3, tiết 2-4"])
    path = tmp_path / "meetings.xlsx"
    book.save(path)
    result, err = fi.read_rows(path)
    assert not err
    assert result["columns"]["timeText"] == "E"
    assert len(result["rows"]) == 2
    assert [(r["day"], r["teachingMode"]) for r in result["rows"]] == [(3, ""), (5, "Online đồng bộ")]

    from domain.excel_rows import build_manual_data_from_rows
    data, errors, _ = build_manual_data_from_rows(result["rows"])
    assert not errors
    assert [(x["class_code"], x["program_raw"]) for x in data["sections"].values()] == [
        ("A1", "ECE"), ("A1", "ECE")]


def test_synchronous_online_reserves_student_time():
    from domain.nhom_sinh_vien import hoc_truc_tuyen
    assert not hoc_truc_tuyen({"teaching_mode": "Online đồng bộ"})
    assert hoc_truc_tuyen({"teaching_mode": "Online"})
