from copy import deepcopy

from test_api_auto_schedule_times import setup_api
from test_schedule_repair_scope import scenario
from state import STATE

URL = "/api/manual/sections/auto-schedule-times"


def test_choose_closer_move_without_losing_staff_or_teaching_periods(setup_api):
    client, data = setup_api
    scenario(data)
    data["sections"][1].update(day=0, original_slot=7, period_start=8, period_end=9)
    data["submissions"][1] = [7]
    data["manual_teacher_windows"].update({1: [9, 10, 13, 14], 3: [7, 8]})
    before = deepcopy(data)
    response = client.post(URL, json=dict(assignTeachers=True, mode="test", previewExcelMoves=True))
    assert response.status_code == 200, response.json
    first = response.json["excelPreview"]
    closer = first["alternative"]
    assert STATE["data"] == before
    assert first["autoSchedule"]["rearranged"][0]["slot"] == 13
    assert closer["autoSchedule"]["rearranged"][0]["slot"] == 9
    assert closer["autoSchedule"]["impact"]["distance"] < first["autoSchedule"]["impact"]["distance"]
    assert closer["autoSchedule"]["summary"] == first["autoSchedule"]["summary"]
    saved = client.post(URL, json={"confirmExcelMoves": closer["id"]})
    assert saved.status_code == 200, saved.json
    assert saved.json["autoSchedule"] == closer["autoSchedule"]
    assert STATE["data"]["sections"][1]["original_slot"] == 9
    assert STATE["data"]["sections"][2]["original_slot"] == 7
    assert client.post(URL, json={"confirmExcelMoves": first["id"]}).status_code == 409


def test_do_not_offer_duplicate_alternative(setup_api):
    client, data = setup_api
    scenario(data)
    response = client.post(URL, json=dict(assignTeachers=True, mode="test", previewExcelMoves=True))
    first = response.json["excelPreview"]
    assert first["autoSchedule"]["rearrangedCount"] == 1
    assert "alternative" not in first
    assert client.post(URL, json={"confirmExcelMoves": None}).status_code == 409
    assert client.post(URL, json={"discardExcelMoves": first["id"]}).status_code == 200
