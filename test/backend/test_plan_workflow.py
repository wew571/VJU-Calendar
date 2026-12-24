from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from io import BytesIO

from openpyxl import load_workbook
import pytest

from database import create_user, get_engine
from state import STATE
from test_automatic_schedule import automatic_api
from test_plan_isolation import second


def account(client, username, role):
    with client.application.app_context():
        create_user(username, "test-password-long", role)
    session = client.application.test_client()
    login = session.post("/api/auth/login", json={"username": username, "password": "test-password-long"})
    session.csrf_token = login.json["csrfToken"]
    return session


@pytest.fixture
def flow(automatic_api):
    assistant, _ = automatic_api
    director = second(assistant, "gdct", "CT")
    reviewer = director.get("/api/plans").json["assistants"][0]["id"]
    plan = director.post("/api/solve-automatic", json={}).json["plan"]
    return director, assistant, "/api/plans/" + plan["planId"], reviewer


def post(client, path, version, **body):
    return client.post(path, headers={"X-Plan-Version": str(version)}, json=body)


def approve(flow):
    director, assistant, path, reviewer = flow
    assert post(director, path + "/submit", 1, assistantId=reviewer).status_code == 200
    assert post(assistant, path + "/approve", 2).status_code == 200


def test_review_return_resubmit_and_authorization(flow):
    d, a, path, uid = flow
    other = account(a, "second-reviewer", "assistant")
    assert post(a, path + "/submit", 1, assistantId=uid).status_code == 403
    assert post(d, path + "/submit", 1, assistantId=uid).status_code == 200
    assert post(d, path + "/approve", 2).status_code == 403
    assert post(other, path + "/approve", 2).status_code == 403
    assert post(a, path + "/publish", 2).status_code == 409
    assert post(d, path + "/share", 2, assistantId=None).status_code == 409
    assert post(a, path + "/return", 2, reason=" ").status_code == 400
    assert post(a, path + "/return", 2, reason="Kiểm tra giờ").json["plan"]["status"] == "draft"
    assert a.get(path).status_code == 403
    assert post(d, path + "/submit", 3, assistantId=uid).status_code == 200
    assert post(a, path + "/approve", 4).status_code == 200
    assert post(other, path + "/publish", 5).status_code == 403
    assert post(a, path + "/apply", 5).status_code != 200
    events = d.get(path).json["events"]
    assert [e["action"] for e in events] == ["submit", "return", "submit", "approve"]
    assert events[1]["reason"] == "Kiểm tra giờ"


def test_stale_after_approval(flow):
    d, a, path, _ = flow
    approve(flow)
    assert a.post("/api/manual/init").status_code == 200
    assert post(a, path + "/publish", 3).json["code"] == "STALE_REVISION"
    assert not STATE["data"]["sections"]


def test_atomic_publish_and_stable_viewer(flow, monkeypatch):
    d, a, path, _ = flow
    viewer = account(a, "reader", "viewer")
    before = deepcopy(STATE)
    approve(flow)
    assert STATE == before
    assert viewer.get("/api/data").status_code == 400
    with monkeypatch.context() as patch:
        patch.setattr("snapshot.save_data_to_db", lambda *args, **kw: False)
        assert post(a, path + "/publish", 3).status_code == 500
    assert a.get(path).json["plan"]["status"] == "approved"
    assert STATE == before
    assert viewer.get("/api/manual/export").status_code != 200
    clone = a.application.test_client()
    login = clone.post("/api/auth/login", json={"username": "test-assistant", "password": "test-password-long"})
    clone.csrf_token = login.json["csrfToken"]
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(lambda c: post(c, path + "/publish", 3).status_code, [a, clone])) == [200, 409]
    assert [e["action"] for e in d.get(path).json["events"]].count("publish") == 1
    public = viewer.get("/api/data").json
    assert len(public["classes"]) == 3
    assert public["guestResult"] == viewer.get("/api/results").json["guestResult"]
    assert a.post("/api/manual/init").status_code == 200
    with a.application.app_context():
        get_engine().dispose()
    assert viewer.get("/api/data").json == public
    assert viewer.get("/api/results").json["residentResult"] == public["residentResult"]
    monkeypatch.setitem(STATE, "data", None)
    assert viewer.get("/api/data").json == public
    assert viewer.post("/api/manual/export", json={"sectionIds": [public["classes"][0]["sectionId"]]}).status_code == 200
    exported = viewer.get("/api/manual/export")
    assert load_workbook(BytesIO(exported.data)).active.max_row >= 8
    assert viewer.get(path).status_code == 403


def test_replaces_publication_only_on_next_publish(flow):
    director, assistant, path, uid = flow
    viewer = account(assistant, "public-reader", "viewer")
    approve(flow)
    assert post(assistant, path + "/publish", 3).status_code == 200
    first = viewer.get("/api/data").json
    assert "teacherEmail" not in first["classes"][0]
    assert viewer.get("/api/manual/hoc-chung").status_code == 403
    assert viewer.get("/api/manual/lecturers").status_code == 403
    assert assistant.patch("/api/manual/teacher/2", json={"name": "Updated"}).status_code == 200
    director.plan = None
    trial = director.post("/api/solve-automatic", json={}).json["plan"]
    next_path = "/api/plans/" + trial["planId"]
    approve((director, assistant, next_path, uid))
    assert viewer.get("/api/data").json == first
    assert post(assistant, next_path + "/publish", 3).status_code == 200
    changed = viewer.get("/api/data").json
    assert changed["publishedPlanId"] == trial["planId"]
    for url in ("/api/manual/export", "/api/manual/export-luoi"):
        stale = viewer.post(url, json={}, headers={"X-Published-Plan": first["publishedPlanId"]})
        assert stale.status_code == 409
    assert viewer.post("/api/manual/export", json={}, headers={
        "X-Published-Plan": changed["publishedPlanId"]}).status_code == 200
    assert changed["teachers"][2]["nameRaw"] == "Updated"


def test_joint_classes_never_written_by_director(automatic_api):
    assistant, data = automatic_api
    director = second(assistant, "gdct", "CT")
    uid = director.get("/api/plans").json["assistants"][0]["id"]
    data["program_names_reverse"][1] = "OTHER"
    data["program_faculty"][1] = 0
    data["sections"][2]["program"] = 1
    data["hoc_chung"] = [{"id": 1, "sectionIds": [1, 2]}]
    # Give both members an identical existing slot and avoid unrelated conflicts.
    for sid in (1, 2):
        data["sections"][sid].update(day=0, period_start=5, period_end=6,
                                     original_slot=4, time_assumed=False)
    from domain.luoi import dat_lich_ban_dau
    dat_lich_ban_dau(data)
    before = deepcopy(data["sections"])
    result = director.post("/api/solve-automatic", json={})
    path = "/api/plans/" + result.json["plan"]["planId"]
    approve((director, assistant, path, uid))
    assert post(assistant, path + "/publish", 3).status_code == 200
    for sid in (1, 2):
        assert STATE["data"]["sections"][sid] == before[sid]
