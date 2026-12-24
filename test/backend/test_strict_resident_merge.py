import copy

import pytest

import scheduler_core as sc
from domain.nhom_sinh_vien import cac_cap_can_ne
from domain.resident_merge import protected_lessons
from domain.sections import empty_manual_data
from state import STATE


def scenario():
    data = empty_manual_data()
    data["program_faculty"][0] = 0
    data["program_names_reverse"][0] = "CT"
    for sid, (kind, cohort, slots) in enumerate((
        ("GUEST", "2026", [0]), ("RESIDENT", "2026", [0]), ("RESIDENT", "2025", [2]),
    )):
        data["teachers"][sid] = {"id": sid, "name": f"GV {sid}", "type": kind}
        data["courses"][sid] = {"id": sid, "name": f"Mon {sid}", "code": str(sid)}
        data["sections"][sid] = {"id": sid, "teacher_id": sid, "teacher_ids": [sid], "teacher_type": kind,
            "course_id": sid, "course_name": f"Mon {sid}", "program": 0, "duration": 2, "room_type": "LT",
            "cohort": cohort, "time_assumed": True}
        data["submissions"][sid] = slots
    return data


def test_strict_uses_safe_alternative_or_leaves_conflicting_resident_waiting():
    data = scenario()
    scope = set(data["sections"])
    pairs = cac_cap_can_ne(data)
    fixed, _ = protected_lessons(data, {0: 0}, scope, {}, set(), None, pairs)
    off = sc.solve_resident_phase(data, fixed, cap_can_ne=pairs)
    assert {l["id"] for l in off["lessons"]} == {1, 2}
    strict = sc.solve_resident_phase(data, fixed, cap_can_ne=pairs, strict_fixed_lessons=fixed, strict_scope=scope)
    assert [l["id"] for l in strict["lessons"]] == [2]
    assert strict["unplaced"][0]["id"] == 1
    assert strict["unplaced"][0]["blockers"][0]["reason"] == "STUDENT_CONFLICT"
    data["submissions"][1].append(4)
    strict = sc.solve_resident_phase(data, fixed, cap_can_ne=pairs, strict_fixed_lessons=fixed, strict_scope=scope)
    assert {l["id"]: l["slot"] for l in strict["lessons"]} == {1: 4, 2: 2}


def test_legacy_protected_overbooking_does_not_make_strict_solve_infeasible():
    data = scenario()
    data["params"]["ltPool"] = 1
    section = data["sections"][1]
    section.update(teacher_id=0, teacher_ids=[0], time_assumed=False, original_slot=0)
    data["submissions"][2] = [0, 2]
    scope = set(data["sections"])
    pairs = cac_cap_can_ne(data)
    fixed, _ = protected_lessons(data, {0: 0, 1: 0}, scope, {}, set(), None, pairs)
    result = sc.solve_resident_phase(data, fixed[:1], cap_can_ne=pairs, strict_fixed_lessons=fixed, strict_scope=scope)
    assert result["status"] == "OPTIMAL"
    assert [(l["id"], l["slot"]) for l in result["lessons"]] == [(2, 2)]


@pytest.fixture
def api_data(assistant_client):
    previous = copy.deepcopy(STATE)
    data = scenario()
    STATE.update(data=data, guestResult=None, residentResult=None, overrides={}, bo_ghim=set(),
                 teacher_replacement_draft=None, pham_vi=None, extra=None)
    yield assistant_client, data
    STATE.clear()
    STATE.update(previous)


def test_api_preserves_guest_and_clean_resident_on_switching_on_and_rerun(api_data):
    client, data = api_data
    assert client.post("/api/solve-guest", json={}).status_code == 200
    guest = client.get("/api/results").json["guestResult"]
    off = client.post("/api/solve-resident", json={}).get_json()
    assert off["placedCount"] == 2 and "strictResidentMerge" not in off
    on = client.post("/api/solve-resident", json={"strictResidentMerge": True}).get_json()
    assert {l["id"]: l["slot"] for l in on["lessons"]} == {2: 2}
    assert on["strictResidentMerge"]["waitingCount"] == 1
    assert on["strictResidentMerge"]["studentConflicts"] == 0
    assert client.get("/api/results").json["guestResult"] == guest
    data["submissions"][1].append(4)
    data["submissions"][2].append(4)
    again = client.post("/api/solve-resident", json={"strictResidentMerge": True}).get_json()
    assert {l["id"]: l["slot"] for l in again["lessons"]} == {1: 4, 2: 2}
    assert again["strictResidentMerge"]["keptResidentCount"] == 1
    assert again["strictResidentMerge"]["waitingCount"] == 0
    assert client.get("/api/results").json["guestResult"] == guest
