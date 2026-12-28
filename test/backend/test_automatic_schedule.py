import copy

import pytest

from database import load_data_from_db
from domain.automatic_schedule import plan_automatic_schedule
from domain.luoi import dat_lich_ban_dau
from domain.sections import empty_manual_data
from state import STATE


def scenario():
    data = empty_manual_data()
    data["program_names_reverse"][0] = "CT"
    data["program_faculty"][0] = 0
    for sid, kind, slot, lock, windows in (
        (0, "GUEST", 1, {"by": "manual"}, [1, 2]),
        (1, "RESIDENT", 1, {"tuFile": True}, [4, 5]),
        (2, "RESIDENT", None, None, [8, 9]),
    ):
        data["teachers"][sid] = {"id": sid, "name": f"GV {sid}", "type": kind,
                                 "availability_source": "declared"}
        data["courses"][sid] = {"id": sid, "name": f"Mon {sid}", "code": f"M{sid}"}
        data["sections"][sid] = {
            "id": sid, "teacher_id": sid, "teacher_ids": [sid], "teacher_type": kind,
            "course_id": sid, "course_name": f"Mon {sid}", "program": 0, "cohort": "VJU2026",
            "duration": 2, "room_type": "LT", "class_code": f"M{sid}", "chot": lock,
            "time_assumed": slot is None, "original_slot": slot, "day": None if slot is None else 0,
            "period_start": None if slot is None else slot + 1, "period_end": None if slot is None else slot + 2,
        }
        data["manual_teacher_windows"][sid] = windows
        data["submissions"][sid] = [] if slot is None else [slot]
    return data


@pytest.fixture
def automatic_api(assistant_client):
    previous = copy.deepcopy(STATE)
    data = scenario()
    STATE.update(data=data, extra=None, teacher_replacement_draft=None, pham_vi=None, bo_ghim=set())
    dat_lich_ban_dau(data)
    yield assistant_client, data
    STATE.clear()
    STATE.update(previous)


def _report(response):
    assert response.status_code == 200, response.get_json()
    return response.get_json()["residentResult"]["automaticSchedule"]


def test_automatic_api_previews_then_saves_without_promoting_excel_to_manual_lock(automatic_api):
    client, data = automatic_api
    manual = copy.deepcopy(data["sections"][0])
    original = copy.deepcopy(data)
    report = _report(client.post("/api/solve-automatic", json={"phamVi": None}))
    assert report["beforePlaced"] == 2 and report["placed"] == 3 and report["canSave"]
    assert report["beforeConflicts"]["students"] == 1 and report["conflicts"]["students"] == 0
    assert report["excelKept"] == 0 and report["moved"] == 1
    preview = client.get("/api/results").get_json()
    assert {l["id"]: l["slot"] for l in preview["residentResult"]["lessons"]} == {1: 4, 2: 8}
    assert "1" not in preview["residentResult"]["overrides"]
    assert STATE["data"] == original
    assert client.post("/api/teacher-replacement/discard").status_code == 200
    assert STATE["residentResult"]["lessons"][0]["slot"] == 1

    _report(client.post("/api/solve-automatic", json={}))
    assert client.post("/api/manual/save-schedule").status_code == 200
    saved = STATE["data"]
    assert saved["sections"][0] == manual
    assert saved["sections"][1]["original_slot"] == 4
    assert saved["sections"][1]["excel_preferred_slot"] == 1
    with client.application.app_context():
        persisted = load_data_from_db()["data"]
    assert persisted["sections"]["1"]["excel_preferred_slot"] == 1
    dat_lich_ban_dau(saved)
    assert not saved["sections"][1].get("chot") and 1 not in STATE["overrides"]


def test_generated_windows_are_preview_only(automatic_api):
    client, data = automatic_api
    data["teachers"][1]["availability_source"] = "generated"
    normal = _report(client.post("/api/solve-automatic", json={}))
    assert normal["placed"] == 2 and not normal["canSave"]
    assert normal["waiting"][0]["detail"] and normal["waiting"][0]["fix"] and normal["waiting"][0]["focusFields"]
    tester = _report(client.post("/api/solve-automatic", json={"testerMode": True}))
    assert tester["placed"] == 3 and not tester["canSave"]
    assert client.post("/api/manual/save-schedule").status_code == 409
    assert STATE["data"]["sections"][1]["original_slot"] == 1


def test_failed_save_keeps_preview_and_official_data(automatic_api, monkeypatch):
    client, data = automatic_api
    original = copy.deepcopy(data)
    _report(client.post("/api/solve-automatic", json={}))
    monkeypatch.setattr("api.schedule.save_snapshot", lambda **kwargs: False)
    assert client.post("/api/manual/save-schedule").status_code == 409
    assert STATE["data"] == original
    assert STATE["teacher_replacement_draft"] is None
    assert client.get("/api/results").json["residentResult"]["automaticSchedule"]["pending"]


def test_campus_and_rooms_are_reserved_by_fixed_sections():
    data = scenario()
    data["params"]["ltPool"] = 1
    data["sections"][0].update(location="Hòa Lạc")
    data["sections"][1].update(teacher_id=0, teacher_ids=[0], location="Mỹ Đình")
    data["manual_teacher_windows"][0] = [1, 2, 4, 5]
    data["manual_teacher_windows"][2] = [1, 2, 8, 9]
    assignments, report = plan_automatic_schedule(data, {1, 2}, {0: 1, 1: 1, 2: None})
    assert assignments == {0: ((0,), 1), 2: ((2,), 8)}
    assert report["conflicts"] == dict.fromkeys(("teachers", "students", "rooms", "campuses"), 0)


def test_shared_session_uses_one_room_and_can_complete_a_manually_fixed_group():
    data = scenario()
    data["params"]["ltPool"] = 1
    data["hoc_chung"] = [{"id": 1, "sectionIds": [0, 1]}]
    data["sections"][1]["teacher_type"] = "GUEST"
    assignments, report = plan_automatic_schedule(data, {0, 1, 2}, {0: 1, 1: 1, 2: None})
    assert assignments == {0: ((0,), 1), 1: ((1,), 1), 2: ((2,), 8)}
    assert report["canSave"]


def test_unconfirmed_excel_teachers_move_in_tester_mode_and_keep_placeholder_time():
    data = scenario()
    # Simulate Excel import: teacher 1 has NO availability_source, teacher 0 is PĐT placeholder.
    data["teachers"][0].update(name="Phòng Đào tạo điều phối", placeholder=True, availability_source=None)
    data["teachers"][1].update(availability_source=None)
    data["teachers"][2].update(availability_source=None)
    data["manual_teacher_windows"] = {0: [], 1: [], 2: []}
    data["sections"][0].update(chot={"tuFile": True}, don_vi_dieu_phoi=True)
    data["sections"][1].update(original_slot=1, chot={"tuFile": True})
    assignments, report = plan_automatic_schedule(data, {0, 1, 2}, {0: 1, 1: 1, 2: None}, tester_mode=True)
    assert assignments[0] == ((0,), 1)
    assert report["placed"] == 3 and report["moved"] == 1
    assert report["usedFallbackWindows"] is True
    assert report["conflicts"]["students"] == 0
    assert report["canSave"] is False
    # Non-tester mode stays strict and does not invent fallback windows.
    _, normal = plan_automatic_schedule(data, {0, 1, 2}, {0: 1, 1: 1, 2: None}, tester_mode=False)
    assert normal["moved"] == 0 and normal["canSave"] is False
    assert any(w["reason"] == "CONSTRAINTS" and "M0" in w["detail"] for w in normal["waiting"])


def test_one_solve_preserves_parallel_classes_and_avoids_partial_overlap():
    data = scenario()
    # Two parallel sections can coincide. The third course must avoid both.
    data["sections"][0]["chot"] = None
    data["sections"][1]["course_id"] = 0
    data["manual_teacher_windows"][1] = [1, 2]
    data["manual_teacher_windows"][2] = [2, 3, 4, 5]
    assignments, report = plan_automatic_schedule(data, {0, 1, 2}, {0: 1, 1: 1, 2: None})
    assert assignments[0][1] == assignments[1][1] == 1
    assert assignments[2][1] >= 3
    assert report["placed"] == 3 and report["canSave"]


def test_shared_session_respects_fixed_conflict_of_second_member():
    data = scenario()
    data["sections"][0]["course_id"] = 1
    data["hoc_chung"] = [{"id": 1, "sectionIds": [1, 2]}]
    data["manual_teacher_windows"][2] = [1, 2, 4, 5]
    assignments, report = plan_automatic_schedule(data, {1, 2}, {0: 1, 1: 1, 2: None})
    assert assignments[1][1] == assignments[2][1] == 4
    assert report["conflicts"]["students"] == 0


def test_student_cliques_cover_exactly_conflicting_pairs():
    from itertools import combinations
    from domain.automatic_schedule import _student_cliques

    pairs = {(0, 1), (0, 2), (1, 2), (1, 3), (2, 3), (3, 4)}
    groups = list(_student_cliques(pairs, {0, 1, 2, 3}))
    assert {pair for group in groups for pair in combinations(sorted(group), 2)} == pairs - {(3, 4)}
