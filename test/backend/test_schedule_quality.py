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
