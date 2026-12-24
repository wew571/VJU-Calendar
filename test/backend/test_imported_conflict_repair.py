import copy

import pytest

from domain.imported_conflict_repair import repair_imported_conflicts
from domain.sections import empty_manual_data
from domain.teacher_replacement import _conflicts, teacher_ids
from state import STATE


def fixture_data():
    data = empty_manual_data()
    data["teachers"] = {0: {"id": 0, "name": "GV A", "type": "RESIDENT", "availability_source": "declared"},
                        1: {"id": 1, "name": "GV B", "type": "RESIDENT", "availability_source": "declared"}}
    data["manual_teacher_windows"] = {0: [4, 5], 1: [0, 1, 2, 3]}
    data["program_faculty"][0] = 0
    data["program_names_reverse"][0] = "CT"
    for sid, slot in enumerate((0, 1, 2)):
        data["sections"][sid] = {"id": sid, "teacher_id": 0, "teacher_ids": [0], "teacher_type": "RESIDENT",
            "duration": 2, "room_type": "LT", "course_id": sid, "course_name": f"Mon {sid}", "program": 0,
            "time_assumed": False, "original_slot": slot, "day": 0, "period_start": slot + 1, "period_end": slot + 2,
            "chot": {"by": "Nhập từ Excel", "tuFile": True, "truoc": {"day": 0, "periodStart": slot + 1, "periodEnd": slot + 2}}}
        data["submissions"][sid] = [slot]
        data["courses"][sid] = {"id": sid, "name": f"Mon {sid}", "code": f"M{sid}"}
    return data


def occupancy(data):
    return {sid: (teacher_ids(section), section["original_slot"]) for sid, section in data["sections"].items()}


def test_move_middle_imported_class_fixes_two_conflicts_with_one_change():
    data = fixture_data()
    before = copy.deepcopy(data)
    base = occupancy(data)
    changes, info = repair_imported_conflicts(data, base, set(base))
    assert changes == {1: ((0,), 4)}
    assert info["importedMovedCount"] == 1 and info["importedResolvedConflicts"] == 2
    assert not _conflicts(data, {**base, **changes})
    assert data == before


def test_only_imported_locks_and_scope_are_mutable():
    data = fixture_data()
    data["sections"][1]["chot"] = {"by": "manual"}
    base = occupancy(data)
    assert repair_imported_conflicts(data, base, {1})[0] == {}
    data["sections"][1]["chot"] = {"tuFile": True}
    assert 1 not in repair_imported_conflicts(data, base, {0})[0]


def test_generated_hours_only_used_in_tester_mode():
    data = fixture_data()
    data["teachers"][0]["availability_source"] = "generated"
    base = occupancy(data)
    assert repair_imported_conflicts(data, base, set(base))[0] == {}
    assert repair_imported_conflicts(data, base, set(base), test_mode=True)[0] == {1: ((0,), 4)}


def test_independent_unsolvable_conflict_does_not_prevent_other_repair():
    data = fixture_data()
    data["manual_teacher_windows"][1] = []
    for sid in (3, 4):
        data["sections"][sid] = {**data["sections"][0], "id": sid, "teacher_id": 1, "teacher_ids": [1]}
    base = occupancy(data)
    changes, info = repair_imported_conflicts(data, base, set(base))
    assert changes == {1: ((0,), 4)}
    assert _conflicts(data, {**base, **changes}) == {(3, 4)}


def test_approved_replacement_only_when_enabled():
    data = fixture_data()
    data["manual_teacher_windows"][0] = []
    data["sections"][1]["replacement_teacher_ids"] = [1]
    base = occupancy(data)
    assert repair_imported_conflicts(data, base, set(base))[0] == {}
    changes, _ = repair_imported_conflicts(data, base, set(base), allow_replace=True)
    assert changes[1][0] == (1,)
    assert not _conflicts(data, {**base, **changes})


def test_room_conflicts_prevent_unsafe_moves():
    data = fixture_data()
    data["sections"][3] = {**data["sections"][0], "id": 3, "teacher_id": 1, "teacher_ids": [1], "original_slot": 4,
                           "chot": {"by": "manual"}}
    data["params"]["ltPool"] = 2
    data["sections"][4] = {**data["sections"][3], "id": 4}
    base = occupancy(data)
    assert repair_imported_conflicts(data, base, set(base))[0] == {}


def test_new_student_conflict_prevents_unsafe_move():
    data = fixture_data()
    for section in data["sections"].values():
        section["cohort"] = "VJU2026"
    data["sections"][3] = {**data["sections"][0], "id": 3, "teacher_id": 1, "teacher_ids": [1],
                           "original_slot": 4, "course_id": 3, "chot": {"by": "manual"}}
    base = occupancy(data)
    assert repair_imported_conflicts(data, base, set(base))[0] == {}


@pytest.fixture
def setup_api(assistant_client):
    saved = copy.deepcopy(STATE)
    data = fixture_data()
    STATE.update(data=data, guestResult=None, residentResult=None, extra=None, bo_ghim=set(), pham_vi=None,
                 teacher_replacement_draft=None, overrides={sid: {"slot": section["original_slot"], "reason": "Giờ đã chốt trong file"}
                 for sid, section in data["sections"].items()})
    yield assistant_client, data
    STATE.clear()
    STATE.update(saved)


def test_api_default_off_preview_discard_and_save_new_imported_time(setup_api):
    from database import load_data_from_db

    client, original = setup_api
    assert client.post("/api/solve-guest", json={}).status_code == 200
    off = client.post("/api/solve-resident", json={})
    assert off.status_code == 200 and "teacherRepair" not in off.get_json()
    assert len(off.json["lessons"]) == 2
    on = client.post("/api/solve-resident", json={"autoRepairImportedConflicts": True})
    assert on.status_code == 200, on.get_json()
    report = on.get_json()["teacherRepair"]
    assert report["pending"] and report["beforeTeacherConflicts"] == 2 and report["afterTeacherConflicts"] == 0
    assert report["importedMovedCount"] == 1 and report["afterPlaced"] == 3
    assert original["sections"][1]["original_slot"] == 1
    assert STATE["overrides"][1]["slot"] == 1
    assert client.post("/api/teacher-replacement/discard", json={}).status_code == 200
    assert client.get("/api/results").json["residentResult"]["placedCount"] == 2
    assert client.post("/api/solve-resident", json={"autoRepairImportedConflicts": True, "autoReplaceTeachers": True}).status_code == 200
    saved = client.post("/api/manual/save-schedule", json={})
    assert saved.status_code == 200, saved.get_json()
    assert saved.get_json()["importedRepairSavedCount"] == 1
    section = STATE["data"]["sections"][1]
    assert section["original_slot"] == 4 and not section["chot"].get("tuFile")
    assert STATE["overrides"][1]["slot"] == 4
    assert STATE["data"]["sections"][0]["chot"]["tuFile"] is True
    with client.application.app_context():
        persisted = load_data_from_db()["data"]
    assert persisted["sections"]["1"]["original_slot"] == 4
    from domain.luoi import dat_lich_ban_dau
    dat_lich_ban_dau(STATE["data"])
    assert STATE["overrides"][1]["slot"] == 4
    assert STATE["overrides"][1]["reason"] == "Đã chốt lịch lớp học phần"


def test_failed_save_keeps_original_import_lock_and_preview(setup_api, monkeypatch):
    import api.schedule as schedule

    client, data = setup_api
    assert client.post("/api/solve-guest", json={}).status_code == 200
    assert client.post("/api/solve-resident", json={"autoRepairImportedConflicts": True}).status_code == 200
    monkeypatch.setattr(schedule, "save_snapshot", lambda **kwargs: False)
    result = client.post("/api/manual/save-schedule", json={})
    assert result.status_code == 409
    assert STATE["data"] is data
    assert STATE["overrides"][1]["slot"] == 1
    assert data["sections"][1]["chot"]["tuFile"] is True
    assert STATE["teacher_replacement_draft"] is None
    assert client.get("/api/results").json["residentResult"]["teacherRepair"]["pending"]
