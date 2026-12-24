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
    assert assistant.post(path + "/apply", headers=headers).status_code == 200
    assert assistant.get(path).json["plan"]["appliedBy"] == target


def test_preview_only(automatic_api):
    client, _ = automatic_api
    path = make(client, testerMode=True)
    assert client.post(path + "/apply", headers={"X-Plan-Version": "1"}).status_code == 409
