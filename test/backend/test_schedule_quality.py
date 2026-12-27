from test_time_auto_schedule import _add_section, _base_data
from domain.joint_schedule import plan_joint


def test_gap_next_to_fixed_meeting_is_closed():
    d = _base_data()
    _add_section(d, 0, teacher_ids=[1], slot=7, time_assumed=False, location="")
    _add_section(d, 1, teacher_ids=[1], location="")
    d["manual_teacher_windows"][1] = [1, 2, 5, 6]
    report = plan_joint(d, {0: 7}, mode="confirmed")
    assert report["autoSchedule"]["scheduled"][0]["slot"] == 5
    assert report["jointStats"]["qualityChanges"] == 1


def test_prefer_next_morning_over_late_evening_but_keep_weekend_if_needed():
    d = _base_data()
    _add_section(d, 1, teacher_ids=[3], location="")
    d["manual_teacher_windows"][3] = [9, 10, 13, 14, 61, 62]
    assert plan_joint(d, {})["autoSchedule"]["scheduled"][0]["slot"] == 13
    d["manual_teacher_windows"][3] = [61, 62]
    assert plan_joint(d, {})["autoSchedule"]["scheduled"][0]["slot"] == 61


def test_spread_load_only_between_approved_equally_ranked_lecturers():
    d = _base_data()
    _add_section(d, 0, teacher_ids=[1], slot=13, time_assumed=False)
    _add_section(d, 1, teacher_ids=[0], course_id=1)
    d["sections"][1]["replacement_teacher_ids"] = [1, 3]
    d["manual_teacher_windows"].update({1: [1, 2], 3: [1, 2]})
    report = plan_joint(d, {0: 13}, mode="confirmed")
    assert report["autoAssignment"]["assignments"][0]["teacherId"] == 3
    metrics = report["autoSchedule"]["quality"]
    assert metrics["after"]["maxLoad"] == 2
    assert metrics["before"]["maxLoad"] == 4
    d["sections"][1]["replacement_teacher_ids"] = [1]
    assert plan_joint(d, {0: 13}, mode="confirmed")["autoAssignment"]["assignments"][0]["teacherId"] == 1


def test_close_student_gap_across_lecturers_but_do_not_mix_weeks():
    d = _base_data()
    _add_section(d, 0, teacher_ids=[1], slot=7, time_assumed=False)
    _add_section(d, 1, teacher_ids=[3], course_id=1)
    d["manual_teacher_windows"][3] = [1, 2, 5, 6]
    result = plan_joint(d, {0: 7}, mode="confirmed")["autoSchedule"]
    assert result["scheduled"][0]["slot"] == 5
    assert result["quality"]["before"]["studentGaps"] == 4
    assert result["quality"]["after"]["studentGaps"] == 0
    d["sections"][0]["week_pattern"] = "odd"
    d["sections"][1]["week_pattern"] = "even"
    assert plan_joint(d, {0: 7})["autoSchedule"]["quality"]["before"]["studentGaps"] == 0
