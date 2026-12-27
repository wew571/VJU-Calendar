from test_api_auto_schedule_times import setup_api
from domain.teachers import teaching_slots_of
from state import STATE


def test_only_approved_declared_candidates_and_scope(setup_api):
    client, data = setup_api
    url = "/api/manual/sections/auto-schedule-times"
    payload = dict(mode="confirmed", assignTeachers=True, sectionIds=[0])
    data["sections"][0]["replacement_teacher_ids"] = [2]
    report = client.post(url, json=payload).get_json()
    assert report["jointStats"]["completed"] == 0
    assert report["autoAssignment"]["unresolved"][0]["diagnostic"]["missingTeacherIds"] == [2]
    data = STATE["data"]
    data["teachers"][2]["availability_source"] = "declared"
    data["manual_teacher_windows"][2] = [13, 14]
    report = client.post(url, json=payload).get_json()
    assert report["jointStats"]["completed"] == 1
    saved = STATE["data"]
    assert saved["sections"][0]["teacher_ids"] == [2]
    assert saved["sections"][0]["original_slot"] == 13
    assert saved["manual_teacher_windows"][2] == [13, 14]
    assert saved["sections"][1]["time_assumed"]


def test_partial_busy_slot_can_only_fill_opposite_week(setup_api):
    client, data = setup_api
    data["sections"][1].update(week_pattern="odd", original_slot=1, time_assumed=False)
    data["sections"][2].update(week_pattern="even")
    data["manual_teacher_windows"][1] = [1, 2]
    assert not teaching_slots_of(data, 1, fully_busy=True)
    result = client.post("/api/manual/sections/auto-schedule-times",
                         json=dict(mode="confirmed", assignTeachers=True, sectionIds=[2]))
    assert result.status_code == 200, result.get_json()
    assert result.get_json()["autoSchedule"]["scheduledCount"] == 1
    assert teaching_slots_of(STATE["data"], 1, fully_busy=True) == {1, 2}
