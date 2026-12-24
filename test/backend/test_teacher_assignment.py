import copy

import pytest

from domain.sections import empty_manual_data
from domain.teacher_assignment import assign_unassigned, unassigned_sections
from state import STATE


def fixture_data():
    data = empty_manual_data()
    data["teachers"] = {
        0: {"id": 0, "name": "Chua phan cong", "type": "GUEST", "placeholder": True},
        1: {"id": 1, "name": "GV A", "type": "RESIDENT", "availability_source": "declared"},
        2: {"id": 2, "name": "GV B", "type": "GUEST", "availability_source": "generated", "programs": ["CT"]},
        3: {"id": 3, "name": "Chua phan cong 2", "type": "GUEST", "placeholder": True},
    }
    data["manual_teacher_windows"] = {1: [0, 1, 2, 3], 2: [0, 1, 2, 3, 4, 5]}
    data["program_faculty"][0] = 0
    data["program_names_reverse"][0] = "CT"
    data["courses"][0] = {"id": 0, "name": "Mon 0", "code": "M0"}
    data["courses"][1] = {"id": 1, "name": "Mon 1", "code": "M1"}
    for sid, tid, course in ((0, 0, 0), (1, 1, 0), (2, 3, 1)):
        data["sections"][sid] = {"id": sid, "teacher_id": tid, "teacher_ids": [tid],
            "teacher_type": data["teachers"][tid]["type"], "course_id": course, "course_name": f"Mon {course}",
            "class_code": f"M{course}-{sid}", "program": 0, "program_ids": [0], "duration": 2,
            "room_type": "LT", "time_assumed": sid == 2, "original_slot": None if sid == 2 else 2 * sid,
            "replacement_teacher_ids": [1] if sid == 0 else []}
        data["submissions"][sid] = [] if sid == 2 else [2 * sid]
    data["sections"][0]["chot"] = {"by": "file"}
    return data


def test_confirmed_assigns_approved_across_placeholder_types_and_preserves_fixed_slot():
    data = fixture_data()
    before = copy.deepcopy(data)
    result = assign_unassigned(data, {0: 0, 1: 2}, {0: 0, 1: 2})
    assert result["total"] == 2 and result["assignedCount"] == 1
    assert result["assignments"][0]["teacherId"] == 1
    assert result["assignments"][0]["slot"] == 0
    assert result["assignments"][0]["fixed"]
    assert data == before


def test_tester_mode_allows_program_fallback_and_synthetic_windows():
    data = fixture_data()
    result = assign_unassigned(data, {0: 0, 1: 2}, {0: 0, 1: 2}, mode="test")
    assert result["assignedCount"] == 2
    assignment = {a["sectionId"]: a for a in result["assignments"]}
    assert assignment[0]["teacherId"] == 1 and assignment[0]["tier"] == 0
    assert assignment[2]["tier"] == 2


def test_unapproved_generated_and_busy_teacher_rejected_in_confirmed_mode():
    data = fixture_data()
    data["teachers"][1]["availability_source"] = "generated"
    assert assign_unassigned(data, {0: 0, 1: 2}, {0: 0, 1: 2})["assignedCount"] == 0
    data["teachers"][1]["availability_source"] = "declared"
    assert assign_unassigned(data, {0: 0, 1: 0}, {0: 0, 1: 0})["assignedCount"] == 0
    data["manual_teacher_windows"][1] = [0]
    assert assign_unassigned(data, {0: 0, 1: 2}, {0: 0, 1: 2})["assignedCount"] == 0


def test_two_fixed_empty_classes_cannot_share_same_teacher_at_same_time():
    data = fixture_data()
    data["sections"][2]["replacement_teacher_ids"] = [1]
    data["sections"][2]["original_slot"] = 0
    data["sections"][2]["time_assumed"] = False
    result = assign_unassigned(data, {0: 0, 1: 2, 2: 0}, {0: 0, 1: 2, 2: 0})
    assert result["assignedCount"] == 1


def test_skip_shared_external_and_already_assigned_classes():
    data = fixture_data()
    data["sections"][2]["bo_qua"] = True
    data["hoc_chung"] = [{"sectionIds": [0, 1]}]
    assert unassigned_sections(data) == [0]
    result = assign_unassigned(data, {0: 0, 1: 2}, {0: 0, 1: 2}, mode="test")
    assert result["assignedCount"] == 0
    assert result["unresolved"][0]["reason"] == "HOC_CHUNG"


@pytest.fixture
def setup_api(assistant_client):
    old = copy.deepcopy(STATE)
    data = fixture_data()
    STATE.update(data=data, guestResult=None, residentResult=None, overrides={}, bo_ghim=set(),
                 extra=None, pham_vi=None, teacher_replacement_draft=None)
    yield assistant_client, data
    STATE.clear()
    STATE.update(old)


def test_api_saves_assignments_preserves_chot_and_auto_time(setup_api):
    from database import load_data_from_db

    client, old_data = setup_api
    res = client.post("/api/manual/sections/assign-unassigned", json={"mode": "test"})
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["autoAssignment"]["assignedCount"] == 2
    data = STATE["data"]
    assert data["sections"][0]["teacher_id"] == 1
    assert data["sections"][0]["teacher_type"] == "RESIDENT"
    assert data["sections"][0]["chot"] == old_data["sections"][0]["chot"]
    assert data["sections"][0]["original_slot"] == 0
    assert data["sections"][2]["time_assumed"] and data["sections"][2]["original_slot"] is None
    assert not unassigned_sections(data)
    with client.application.app_context():
        saved = load_data_from_db()["data"]
    assert saved["sections"]["0"]["teacher_id"] == 1
    assert len(saved["teacher_assignment_history"]) == 2
    again = client.post("/api/manual/sections/assign-unassigned", json={"mode": "test"})
    assert again.get_json()["autoAssignment"]["total"] == 0


def test_api_failed_save_restores_state(setup_api, monkeypatch):
    import api.manual_section as api

    client, data = setup_api
    monkeypatch.setattr(api, "save_snapshot", lambda **kwargs: False)
    res = client.post("/api/manual/sections/assign-unassigned", json={"mode": "test"})
    assert res.status_code == 409
    assert STATE["data"] is data and len(unassigned_sections(data)) == 2
    assert STATE["guestResult"] is None and STATE["residentResult"] is None
