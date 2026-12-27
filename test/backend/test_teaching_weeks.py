from copy import deepcopy

from domain.excel_rows import resolve_duration
from domain.excel_trung import bo_dong_nhap_trung
from domain.joint_schedule import plan_joint
from domain.schedule_diagnostics import validate_proposal
from domain.teaching_weeks import parse_week
from domain.time_auto_schedule import auto_schedule_times
from fate_export import build_workbook
from fate_import import read_rows
from test_time_auto_schedule import _base_data, _add_section


def test_import_export_weeks_and_duration():
    rows = [dict(courseCode="BIO", classCode="BIO-X", courseName="Ecology", teacherName="Helen",
                 weekPattern=w, duration=3, program="Z") for w in ("odd", "even")]
    result, err = read_rows(build_workbook(rows, "test"))
    assert not err
    assert [(x["weekPattern"], x["soTiet"]) for x in result["rows"]] == [("odd", 3), ("even", 3)]
    rows, _ = bo_dong_nhap_trung(result["rows"])
    assert len(rows) == 2
    assert parse_week("7 tuần đầu") == parse_week("tuần chẵn và lẻ") == "review"
    assert resolve_duration(dict(courseCode="X", courseName="Y", teachingHoursLt=24, weekPattern="odd"), {})["duration"] == 3
    twin = dict(rows[0], coTeacherNames=["Someone Else"])
    assert len(bo_dong_nhap_trung([rows[0], twin])[0]) == 2


def test_parity_reserves_teachers_students_and_rooms_per_week():
    d = _base_data()
    d["params"]["ltPool"] = 1
    d["manual_teacher_windows"][1] = [1, 2]
    for i, w in enumerate(["odd", "even", "all"]):
        _add_section(d, i, teacher_ids=[1], course_id=i)["week_pattern"] = w
    report = plan_joint(d, {}, mode="confirmed")
    assert report["jointStats"]["cpCalls"] == 1
    assert {x["sectionId"] for x in report["autoSchedule"]["scheduled"]} == {0, 1}
    after = deepcopy(d)
    for i in [0, 1]:
        after["sections"][i].update(original_slot=1, day=0, period_start=2, period_end=3, time_assumed=False)
    assert validate_proposal(d, after, {0, 1})["ok"]
    after["sections"][0]["week_pattern"] = "all"
    assert "NEW_CONFLICT" in validate_proposal(d, after, {0, 1})["errors"]


def test_fixed_odd_meeting_allows_even_and_blocks_ambiguous():
    d = _base_data()
    _add_section(d, 1, teacher_ids=[1], slot=1, time_assumed=False)["week_pattern"] = "odd"
    x = _add_section(d, 2, teacher_ids=[1], course_id=1)
    d["manual_teacher_windows"][1] = [1, 2]
    x["week_pattern"] = "even"
    assert auto_schedule_times(d, {1: 1})["scheduledCount"] == 1
    x["week_pattern"] = "review"
    assert auto_schedule_times(d, {1: 1})["scheduledCount"] == 0
