import copy

import pytest

from domain.sections import empty_manual_data
from domain.teacher_replacement import repair_schedule
from state import STATE


def fixture_data(expand=False):
    data = empty_manual_data()
    data["teachers"] = {i: {"id": i, "name": f"GV {i}", "type": "GUEST", "availability_source": "declared"}
                        for i in range(3)}
    data["manual_teacher_windows"] = {0: [0, 1], 1: [2, 3] if expand else [0, 1], 2: [0, 1]}
    data["program_faculty"][0] = 0
    data["program_names_reverse"][0] = "CT"
    for sid in (0, 1):
        data["sections"][sid] = {"id": sid, "teacher_id": 0, "teacher_ids": [0],
                                 "teacher_type": "GUEST", "duration": 2, "room_type": "LT",
                                 "course_id": sid, "course_name": f"Mon {sid}", "program": 0,
                                 "time_assumed": True, "replacement_teacher_ids":
                                     ([1] if sid == (0 if expand else 1) else [])}
        data["submissions"][sid] = [0]
        data["courses"][sid] = {"id": sid, "name": f"Mon {sid}", "code": f"M{sid}"}
    results = ({"lessons": [{"id": 0, "slot": 0}], "unplaced": [{"id": 1}]}, {"lessons": []})
    return data, results


def test_same_slot_repair_keeps_existing_time_and_input():
    data, results = fixture_data()
    before = copy.deepcopy(data)
    assignment, metrics = repair_schedule(data, results, {0, 1}, {})
    assert assignment == {0: ((0,), 0), 1: ((1,), 0)}
    assert (metrics["beforePlaced"], metrics["afterPlaced"], metrics["replacementCount"], metrics["movedCount"]) == (1, 2, 1, 0)
    assert not metrics["expanded"]
    assert data == before


def test_expand_can_move_related_auto_class_to_free_original_teacher():
    data, results = fixture_data(expand=True)
    assignment, metrics = repair_schedule(data, results, {0, 1}, {})
    assert assignment == {0: ((1,), 2), 1: ((0,), 0)}
    assert metrics["expanded"] and metrics["movedCount"] == 1


def test_expand_can_move_another_class_of_candidate():
    data, results = fixture_data()
    data["manual_teacher_windows"][1] = [0, 1, 2, 3]
    data["sections"][2] = {**data["sections"][0], "id": 2, "teacher_id": 1,
                            "teacher_ids": [1], "replacement_teacher_ids": []}
    data["submissions"][2] = [0, 2]
    results[0]["lessons"].append({"id": 2, "slot": 0})
    assignment, metrics = repair_schedule(data, results, {0, 1, 2}, {1: 0})
    assert assignment == {0: ((0,), 0), 1: ((1,), 0), 2: ((1,), 2)}
    assert metrics["expanded"] and metrics["movedCount"] == 1


def test_expand_avoids_unnecessary_replacement_when_moving_is_enough():
    data, results = fixture_data(expand=True)
    data["manual_teacher_windows"][0] = [0, 1, 2, 3]
    data["manual_teacher_windows"][1] = [4, 5]
    assignment, metrics = repair_schedule(data, results, {0, 1}, {1: 0})
    assert assignment == {0: ((0,), 2), 1: ((0,), 0)}
    assert metrics["expanded"] and metrics["replacementCount"] == 0


@pytest.mark.parametrize("condition", ["unapproved", "generated", "short", "other_phase", "locked", "outside_scope", "shared", "pinned", "co_teacher"])
def test_ineligible_replacement_or_movement_is_rejected(condition):
    data, results = fixture_data(expand=condition == "pinned")
    scope, pinned = {0, 1}, {}
    if condition == "unapproved":
        data["sections"][1]["replacement_teacher_ids"] = []
    elif condition == "generated":
        data["teachers"][1]["availability_source"] = "generated"
    elif condition == "short":
        data["manual_teacher_windows"][1] = [0]
    elif condition == "other_phase":
        data["teachers"][1]["type"] = "RESIDENT"
    elif condition == "locked":
        data["sections"][1]["chot"] = {"by": "teacher"}
    elif condition == "outside_scope":
        scope = {0}
    elif condition == "shared":
        data["hoc_chung"] = [{"sectionIds": [0, 1]}]
    elif condition == "pinned":
        pinned = {0: 0}
    elif condition == "co_teacher":
        data["sections"][1]["teacher_ids"] = [0, 2]
    assignment, metrics = repair_schedule(data, results, scope, pinned)
    assert assignment is None
    assert metrics["afterPlaced"] == 1


def test_candidate_busy_outside_scope_or_room_full():
    data, results = fixture_data()
    data["sections"][2] = {**data["sections"][0], "id": 2, "teacher_id": 1, "teacher_ids": [1]}
    results[1]["lessons"].append({"id": 2, "slot": 0})
    assert repair_schedule(data, results, {0, 1}, {})[0] is None
    del data["sections"][2]
    results[1]["lessons"].clear()
    data["params"]["ltPool"] = 1
    assert repair_schedule(data, results, {0, 1}, {})[0] is None


def test_no_new_student_overlap():
    data, results = fixture_data()
    for section in data["sections"].values():
        section["cohort"] = "VJU2026"
    assert repair_schedule(data, results, {0, 1}, {})[0] is None


@pytest.fixture
def setup_api(assistant_client):
    saved = copy.deepcopy(STATE)
    data, _ = fixture_data()
    STATE.update(data=data, guestResult=None, residentResult=None, extra=None,
                 overrides={}, bo_ghim=set(), pham_vi=None, teacher_replacement_draft=None)
    yield assistant_client, data
    STATE.clear()
    STATE.update(saved)


def test_api_off_on_preview_discard_save_and_db_roundtrip(setup_api):
    from database import get_engine, load_data_from_db
    from sqlalchemy import text

    client, data = setup_api
    assert client.post("/api/solve-guest", json={}).status_code == 200
    off = client.post("/api/solve-resident", json={}).get_json()
    assert "teacherRepair" not in off
    assert len(client.get("/api/results").json["guestResult"]["lessons"]) == 1
    on_response = client.post("/api/solve-resident", json={"autoReplaceTeachers": True})
    assert on_response.status_code == 200, on_response.get_json()
    on = on_response.get_json()
    assert on["teacherRepair"]["pending"]
    assert on["teacherRepair"]["afterPlaced"] == 2
    assert data["sections"][1]["teacher_id"] == 0
    assert client.post("/api/move-lesson", json={"sectionId": 1, "slot": 2}).status_code == 409
    assert client.post("/api/teacher-replacement/discard", json={}).status_code == 200
    assert STATE["teacher_replacement_draft"] is None
    assert len(client.get("/api/results").json["guestResult"]["lessons"]) == 1
    assert client.post("/api/solve-resident", json={"autoReplaceTeachers": True}).status_code == 200
    response = client.post("/api/manual/save-schedule", json={})
    assert response.status_code == 200, response.get_json()
    assert STATE["data"]["sections"][1]["teacher_id"] == 1
    assert STATE["teacher_replacement_draft"] is None
    with client.application.app_context():
        persisted = load_data_from_db()["data"]
        with get_engine().connect() as conn:
            actual_lecturer = conn.execute(text("SELECT l.lecturer_code FROM classes c JOIN lecturers l ON c.lecturer_id = l.id WHERE c.class_code = 'LOP_1'")).scalar_one()
            schedule_lecturer = conn.execute(text("SELECT l.lecturer_code FROM schedules s JOIN classes c ON s.class_id = c.id JOIN lecturers l ON s.lecturer_id = l.id WHERE c.class_code = 'LOP_1'")).scalar_one()
    assert persisted["sections"]["1"]["teacher_id"] == 1
    assert actual_lecturer == schedule_lecturer == "GV_1"
    assert any(item["fromTeacherId"] != item["toTeacherId"] == 1
               for item in persisted["teacher_replacement_history"])


def test_turning_off_restores_baseline_and_failed_save_keeps_preview(setup_api, monkeypatch):
    import api.schedule as schedule

    client, data = setup_api
    assert client.post("/api/solve-guest", json={}).status_code == 200
    assert client.post("/api/solve-resident", json={"autoReplaceTeachers": True}).status_code == 200
    assert STATE["teacher_replacement_draft"] is None
    assert client.get("/api/results").json["residentResult"]["teacherRepair"]["pending"]
    response = client.post("/api/solve-resident", json={"autoReplaceTeachers": False})
    assert response.status_code == 200
    assert len(response.get_json()["guestResult"]["lessons"]) == 1
    assert STATE["teacher_replacement_draft"] is None
    assert client.post("/api/solve-resident", json={"autoReplaceTeachers": True}).status_code == 200
    monkeypatch.setattr(schedule, "save_snapshot", lambda **kwargs: False)
    response = client.post("/api/manual/save-schedule", json={})
    assert response.status_code == 409
    assert STATE["data"] is data
    assert all(s["teacher_id"] == 0 for s in data["sections"].values())
    assert STATE["teacher_replacement_draft"] is None
    assert client.get("/api/results").json["residentResult"]["teacherRepair"]["pending"]
    assert len(client.get("/api/results").get_json()["guestResult"]["lessons"]) == 2
    assert client.post("/api/teacher-replacement/discard", json={}).status_code == 200
