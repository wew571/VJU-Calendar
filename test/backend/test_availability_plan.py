from test_api_auto_schedule_times import setup_api
from state import STATE


def test_k_fills_shared_window_and_keeps_declared_hours(setup_api):
    client, data = setup_api
    data["submissions"] = {1: []}
    data["sections"] = {1: data["sections"][1]}
    data["sections"][1]["teacher_ids"] = [1, 2, 3]
    data["manual_teacher_windows"][2] = []
    data["manual_teacher_windows"][1] = [1, 2]
    result = client.post("/api/manual/sections/auto-schedule-times",
                         json={"mode": "test", "assignTeachers": True})
    assert result.status_code == 200
    assert result.json["autoSchedule"]["scheduledCount"] == 1
    saved = STATE["data"]
    assert saved["manual_teacher_windows"][1] == [1, 2]
    for tid in (2, 3):
        assert saved["teachers"][tid]["availability_source"] == "generated"
        assert not {1, 2}.intersection(saved["manual_teacher_windows"][tid])


def test_no_declared_window_is_not_relaxed(setup_api):
    client, data = setup_api
    data["submissions"] = {1: []}
    data["sections"] = {1: data["sections"][1]}
    data["manual_teacher_windows"][1] = [1, 3]
    result = client.post("/api/manual/sections/auto-schedule-times",
                         json={"mode": "test", "assignTeachers": True})
    assert result.json["autoSchedule"]["scheduledCount"] == 0
    assert STATE["data"] == data


def test_19_required_periods_are_not_cut_to_random_sample(setup_api):
    from domain.availability_plan import derive_test_windows
    import pytest
    _, data = setup_api
    data["manual_teacher_windows"][2] = list(range(60))
    for i in range(5):
        data["sections"][i] = {"teacher_ids": [2], "teacher_id": 2, "duration": 4 if i else 3}
    starts = {i: i * 12 + 1 for i in range(5)}
    windows = derive_test_windows(data, starts, seed=8)
    required = {start + j for i, start in starts.items() for j in range(data["sections"][i]["duration"])}
    assert len(required) == 19 and required.issubset(windows[2])
    data["manual_teacher_windows"][2] = sorted(required)[1:]
    with pytest.raises(ValueError):
        derive_test_windows(data, starts, seed=8)


def test_bulk_generator_preserves_declarations(setup_api):
    client, data = setup_api
    old = data["manual_teacher_windows"][1].copy()
    res = client.post("/api/manual/teachers/generate-availability")
    assert res.status_code == 200
    assert STATE["data"]["manual_teacher_windows"][1] == old
    assert STATE["data"]["teachers"][1]["availability_source"] == "declared"
