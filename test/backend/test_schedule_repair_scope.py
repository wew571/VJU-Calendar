import copy
from test_time_auto_schedule import _base_data, _add_section
from test_api_auto_schedule_times import setup_api
from domain.time_auto_schedule import auto_schedule_times
from state import STATE


def scenario(data):
    data["sections"] = {}
    data["submissions"] = {1: [1], 2: []}
    data["teachers"][3]["availability_source"] = "declared"
    data["manual_teacher_windows"].update({1: [3, 4], 3: [1, 2]})
    _add_section(data, 1, teacher_ids=[1], course_id=0, program=0, cohort="K68", slot=1, time_assumed=False)
    data["sections"][1]["chot"] = {"tuFile": True}
    _add_section(data, 2, teacher_ids=[3], course_id=1, program=0, cohort="K68", time_assumed=True)
    return data


def test_opt_in_only_and_protected_scope():
    d = scenario(_base_data())
    before = copy.deepcopy(d)
    assert not auto_schedule_times(d, {1: 1})["scheduled"]
    report = auto_schedule_times(d, {1: 1}, allow_excel_moves=True)
    assert report["scheduledCount"] == 1 and report["rearranged"][0]["slot"] == 3
    assert d == before
    for kw in ({"section_ids": [2]}, {"overrides": {1: {"slot": 1}}}):
        assert not auto_schedule_times(d, {1: 1}, allow_excel_moves=True, **kw)["rearranged"]
    d["sections"][1]["chot"] = {"by": "manual"}
    assert not auto_schedule_times(d, {1: 1}, allow_excel_moves=True)["rearranged"]


def test_preview_and_confirm(setup_api):
    client, data = setup_api
    scenario(data)
    before = copy.deepcopy(data)
    url = "/api/manual/sections/auto-schedule-times"
    response = client.post(url, json={"previewExcelMoves": True})
    assert response.status_code == 200
    token = response.json["excelPreview"]["id"]
    assert STATE["data"] == before
    data["manual_teacher_windows"][1] = []
    assert client.post(url, json={"confirmExcelMoves": token}).status_code == 409
    data["manual_teacher_windows"][1] = [3, 4]
    token = client.post(url, json={"previewExcelMoves": True}).json["excelPreview"]["id"]
    assert client.post(url, json={"confirmExcelMoves": token}).status_code == 200
    assert STATE["data"]["sections"][1]["original_slot"] == 3
    assert STATE["data"]["sections"][2]["original_slot"] == 1
    assert STATE["overrides"][1]["slot"] == 3
    assert not STATE["data"]["sections"][1]["chot"].get("tuFile")
    assert client.post(url, json={"confirmExcelMoves": token}).status_code == 409


def test_discard_keeps_data_and_invalidates_token(setup_api):
    client, data = setup_api
    scenario(data)
    before = copy.deepcopy(data)
    url = "/api/manual/sections/auto-schedule-times"
    token = client.post(url, json={"previewExcelMoves": True}).json["excelPreview"]["id"]
    assert client.post(url, json={"discardExcelMoves": token}).json["discarded"]
    assert client.post(url, json={"confirmExcelMoves": token}).status_code == 409
    assert STATE["data"] == before


def test_ambiguous_duplicate_code_at_same_time_is_protected():
    d = scenario(_base_data())
    d["sections"][4] = dict(d["sections"][1], id=4)
    assert not auto_schedule_times(d, {1: 1, 4: 1}, allow_excel_moves=True)["rearranged"]


def test_import_mirror_pin_can_move_and_preview_reserves_time(monkeypatch):
    from ortools.sat.python import cp_model
    d = scenario(_base_data())
    times = []
    solve = cp_model.CpSolver.Solve

    def timed(self, model):
        times.append(self.parameters.max_time_in_seconds)
        return solve(self, model)

    monkeypatch.setattr(cp_model.CpSolver, "Solve", timed)
    mirror = {1: {"slot": 1, "reason": "Giờ đã chốt trong file"}}
    result = auto_schedule_times(d, {1: 1}, overrides=mirror, allow_excel_moves=True)
    assert result["scheduledCount"] == 1
    assert len(times) >= 2 and times[0] <= 5
