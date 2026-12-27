from copy import deepcopy

import pytest
from test_api_auto_schedule_times import setup_api
from test_time_auto_schedule import _add_section, _base_data
from domain.schedule_diagnostics import explain_waiting, validate_proposal
from state import STATE

URL = "/api/manual/sections/auto-schedule-times"


@pytest.mark.parametrize("status,extra,expected", [
    ("OPTIMAL", {"teams": 0}, "NO_ELIGIBLE_TEACHER"),
    ("OPTIMAL", {"common": 0}, "NO_COMMON_WINDOW"),
    ("OPTIMAL", {"consecutive": 0}, "NO_CONSECUTIVE_PERIODS"),
    ("OPTIMAL", {"free": 0, "fixedIds": [8]}, "FIXED_CONFLICT"),
    ("OPTIMAL", {"competingIds": [3]}, "RESOURCE_COMPETITION"),
    ("OPTIMAL", {}, "UNRESOLVED"),
    ("UNKNOWN", {"competingIds": [3]}, "SEARCH_LIMIT"),
])
def test_waiting(status, extra, expected):
    trace = dict(teams=1, common=4, consecutive=3, valid=2, free=1)
    result = explain_waiting(1, trace | extra, status)
    assert result["code"] == expected
    assert result["message"] and result["suggestion"]


def test_reject_changed_conflict_even_if_total_unchanged():
    d = _base_data()
    for i, slot in enumerate([1, 1, 3]):
        _add_section(d, i, teacher_ids=[1], slot=slot, time_assumed=False)
    after = deepcopy(d)
    after["sections"][1].update(original_slot=3, period_start=4, period_end=5)
    assert "NEW_CONFLICT" in validate_proposal(d, after, {1})["errors"]


def test_protect_scope_duration_and_coteaching():
    d = _base_data()
    _add_section(d, 0, teacher_ids=[1, 3], slot=1, time_assumed=False)
    after = deepcopy(d)
    after["sections"][0].update(teacher_ids=[1], duration=1, original_slot=None)
    errors = validate_proposal(d, after, set())["errors"]
    assert {"OUT_OF_SCOPE", "DURATION", "TEACHER", "LOST_MEETING"} <= set(errors)


def test_preview_rollback_and_retry(setup_api, monkeypatch):
    client, _ = setup_api
    draft = client.post(URL, json=dict(mode="test", assignTeachers=True, previewExcelMoves=True)).json["excelPreview"]
    before = deepcopy(STATE["data"])
    with monkeypatch.context() as m:
        m.setattr("snapshot.save_data_to_db", lambda *a, **kw: False)
        assert client.post(URL, json={"confirmExcelMoves": draft["id"]}).status_code == 500
    assert STATE["data"] == before
    assert client.post(URL, json={"confirmExcelMoves": draft["id"]}).status_code == 200


def test_recheck_before_confirm(setup_api):
    client, data = setup_api
    draft = client.post(URL, json=dict(mode="test", assignTeachers=True, previewExcelMoves=True)).json["excelPreview"]
    STATE["excel_time_draft"]["working"]["sections"][1]["duration"] += 1
    assert client.post(URL, json={"confirmExcelMoves": draft["id"]}).status_code == 409
    assert STATE["data"] == data


def test_fixed_blocker(setup_api):
    client, d = setup_api
    d["manual_teacher_windows"][1] = [1, 2]
    d["sections"][1].update(original_slot=1, day=0, period_start=2, period_end=3,
                             time_assumed=False, chot={"by": "manual"})
    report = client.post(URL, json={"sectionIds": [2]}).json["autoSchedule"]
    detail = report["unresolved"][0]["diagnostic"]
    assert detail["code"] == "FIXED_CONFLICT"
    assert detail["trace"]["fixedIds"] == [1]
    assert detail["trace"]["valid"] == 1 and detail["trace"]["free"] == 0
    assert report["summary"]["waiting"] == 1 and not report["summary"]["simulation"]


def test_new_classes_compete_for_only_window(setup_api):
    client, d = setup_api
    d["manual_teacher_windows"][1] = [1, 2]
    report = client.post(URL, json={"sectionIds": [1, 2]}).json["autoSchedule"]
    assert report["status"] == "OPTIMAL" and report["scheduledCount"] == 1
    detail = report["unresolved"][0]["diagnostic"]
    assert detail["code"] == "RESOURCE_COMPETITION"
    assert detail["trace"]["competingIds"] == [report["scheduled"][0]["sectionId"]]


def test_reject_change_during_solve(setup_api, monkeypatch):
    import api.manual_section as api
    client, d = setup_api
    original = api.plan_joint

    def edited(*args, **kwargs):
        result = original(*args, **kwargs)
        d["sections"][1]["class_code"] = "edited"
        return result

    monkeypatch.setattr(api, "plan_joint", edited)
    assert client.post(URL, json={"mode": "test", "assignTeachers": True}).status_code == 409
    assert STATE["data"]["sections"][1]["class_code"] == "edited"
    assert STATE["data"]["sections"][0]["teacher_id"] == 0
