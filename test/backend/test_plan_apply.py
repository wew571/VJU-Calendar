from copy import deepcopy

from database import get_engine
from state import STATE
from test_automatic_schedule import automatic_api
from test_plan_isolation import second


def make(client, **body):
    plan = client.post("/api/solve-automatic", json=body).json["plan"]
    return "/api/plans/" + plan["planId"]


def test_restart_clone_apply_once(automatic_api, monkeypatch):
    client, _ = automatic_api
    path = make(client)
    headers = {"X-Plan-Version": "1"}
    with client.application.app_context():
        get_engine().dispose()
    assert client.get(path).json["lessons"]
    clone = client.post(path + "/clone", headers=headers, json={"name": "Đợt 2"}).json["plan"]
    assert clone["name"] == "Đợt 2"
    assert len(client.get("/api/plans").json["plans"]) == 2
    apply = "/api/plans/" + clone["planId"] + "/apply"
    before = deepcopy(STATE)
    with monkeypatch.context() as patch:
        patch.setattr("snapshot.save_data_to_db", lambda *a, **kw: False)
        assert client.post(apply, headers=headers).status_code == 500
    assert STATE == before
    assert client.post(apply, headers=headers).status_code == 200
    assert client.post(apply, headers=headers).status_code == 409
    assert client.post(path + "/apply", headers=headers).status_code == 409
    assert client.get(path).json["plan"]["stale"]
    assert STATE["data"]["sections"][0]["chot"] == {"by": "manual"}


def test_director_shares_only_with_designated_assistant(automatic_api):
    assistant, _ = automatic_api
    director = second(assistant, "gdct", "CT")
    path = make(director)
    headers = {"X-Plan-Version": "1"}
    assert assistant.get(path).status_code == 403
    assert director.post(path + "/apply", headers=headers).status_code == 403
    target = director.get("/api/plans").json["assistants"][0]["id"]
    assert director.post(path + "/share", headers=headers, json={"assistantId": target}).status_code == 200
    assert assistant.get(path).status_code == 200
    headers["X-Plan-Version"] = "2"
    assert assistant.post(path + "/clone", headers=headers).status_code == 403
    # M5 read grants alone can no longer bypass submission and approval.
    assert assistant.post(path + "/apply", headers=headers).status_code == 403
    assert assistant.get(path).json["plan"]["appliedBy"] is None


def test_preview_only(automatic_api):
    client, _ = automatic_api
    path = make(client, testerMode=True)
    assert client.post(path + "/apply", headers={"X-Plan-Version": "1"}).status_code == 409


def test_restore_applied_history_without_overwriting_or_reusing_ids(automatic_api):
    client, _ = automatic_api
    path = make(client)
    assert client.post(path + "/apply", headers={"X-Plan-Version": "1"}).status_code == 200
    before = deepcopy(STATE)
    headers = {"X-Plan-Version": "2"}
    restored = client.post(path + "/clone", headers=headers, json={})
    assert restored.status_code == 201, restored.json
    assert not restored.json["plan"]["stale"]
    assert STATE == before
    assert client.get(path).json["plan"]["status"] == "applied"
    assert client.post("/api/manual/init").status_code == 200
    assert client.post(path + "/clone", headers=headers, json={}).status_code == 409


def test_manual_move_is_scoped_and_conflicts_are_checked_on_apply(automatic_api):
    client, data = automatic_api
    data["sections"][2]["cohort"] = "OTHER"
    scope = {"cohorts": ["OTHER"], "programs": []}
    move = client.post("/api/move-lesson", json={"sectionId": 2, "slot": 8, "phamVi": scope})
    assert move.json["plan"]["scope"] == scope
    assert any(row["id"] == 2 and row["slot"] == 8 for row in move.json["residentResult"]["lessons"])
    assert client.post("/api/clear-override", json={"sectionId": 0}).status_code == 403
    assert client.post("/api/manual/save-schedule").status_code == 200
    assert STATE["data"]["sections"][2]["original_slot"] == 8
    assert STATE["data"]["sections"][0] == data["sections"][0]
    before = deepcopy(STATE)
    assert client.post("/api/move-lesson", json={"sectionId": 2, "slot": 5}).status_code == 200
    assert client.post("/api/manual/save-schedule").status_code == 409
    assert STATE == before
