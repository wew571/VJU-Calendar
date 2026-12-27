import copy

from state import STATE
from test_automatic_schedule import automatic_api
from test_strict_resident_merge import api_data


def test_compare_once_per_section_including_slot_zero():
    from domain.schedule_comparison import compare_schedule
    before = {0: ((1,), 0), 1: ((2,), 3), 2: ((3,), 4), 3: ((4,), 5), 6: ((7,), 1)}
    after = {1: ((2,), 0), 2: ((5,), 4), 3: ((4,), 5), 4: ((6,), 2)}
    report = compare_schedule(before, after, set(range(6)))
    assert report["beforePlaced"] == report["placed"] == 4
    assert report["waiting"] == [0, 5] and report["lost"] == [0]
    assert report["moved"] == [1] and report["replaced"] == [2]
    assert report["unchanged"] == [3] and report["added"] == [4]
    assert report["total"] == 6 and report["placed"] + len(report["waiting"]) == 6
    assert compare_schedule({}, {}, set())["total"] == 0


def test_auto_partial_scope_and_tester(automatic_api):
    client, data = automatic_api
    data["teachers"][1]["placeholder"] = True
    original = copy.deepcopy(data)
    report = client.post("/api/solve-automatic", json={"testerMode": True}).json["residentResult"]["comparison"]
    # Placeholder section with an existing Excel time is kept in place (not dropped into lost),
    # yet still flagged in missingTeachers so it cannot be saved as finalized.
    assert report["lost"] == [] and report["missingTeachers"] == [1]
    assert not report["canSave"] and report["testerMode"]
    assert report["changes"][0]["reason"] == "MISSING_TEACHER"
    assert data == original
    assert client.get("/api/results").json["residentResult"]["comparison"] == report
    assert client.post("/api/teacher-replacement/discard").json["residentResult"].get("comparison") is None


def test_two_phases_compare_the_same_scope_with_previous_grid(api_data):
    client, data = api_data
    body = {"phamVi": {"programs": ["CT"], "cohorts": []}}
    original = copy.deepcopy(data)
    guest = client.post("/api/solve-guest", json=body).json["comparison"]
    assert guest["phase"] == "guest" and guest["placed"] == 1
    resident = client.post("/api/solve-resident", json=body).json["comparison"]
    assert resident["beforePlaced"] == 1 and resident["placed"] == 3
    assert guest["total"] == resident["total"] == 3
    strict = client.post("/api/solve-resident", json={**body, "strictResidentMerge": True}).json["comparison"]
    assert strict["lost"] == [1] and strict["waiting"] == [1]
    assert strict["placed"] == 2 and strict["scope"] == body["phamVi"]
    assert data["sections"] == original["sections"]


def test_outside_conflicts_do_not_block_partial_save(automatic_api):
    client, data = automatic_api
    data["sections"][2]["cohort"] = "OTHER"
    report = client.post("/api/solve-automatic", json={"phamVi": {"cohorts": ["OTHER"]}}).json["residentResult"]["comparison"]
    assert report["total"] == report["placed"] == 1
    assert report["outsideConflicts"]["students"] == 1
    assert report["conflicts"]["students"] == 0 and report["canSave"]
    assert client.post("/api/manual/save-schedule").json["residentResult"].get("comparison") is None


def test_automatic_rerun_compares_visible_preview_not_official_schedule(automatic_api):
    client, _ = automatic_api
    first = client.post("/api/solve-automatic", json={}).json["residentResult"]["comparison"]
    second = client.post("/api/solve-automatic", json={}).json["residentResult"]["comparison"]
    assert second["beforePlaced"] == first["placed"] == 3
    assert not second["added"] and not second["moved"]


def test_newly_placed_meeting_can_also_change_teacher(automatic_api):
    from domain.schedule_comparison import build_comparison
    _, data = automatic_api
    result = {"lessons": [{"id": 2, "slot": 0, "teacherId": 1}]}
    report = build_comparison(data, {}, None, result, {2}, None, "resident")
    assert report["added"] == report["replaced"] == [2]
