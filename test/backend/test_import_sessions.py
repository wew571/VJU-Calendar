import copy
import io

import openpyxl
import pytest

from database import create_user
from state import STATE


@pytest.fixture
def clients(assistant_client):
    previous = copy.deepcopy(STATE)
    STATE["teacher_replacement_draft"] = None
    app = assistant_client.application
    create_user("second", "test-password-long", "assistant", path=app.config["DATABASE_PATH"])
    other = app.test_client()
    other.csrf_token = other.post("/api/auth/login", json={
        "username": "second", "password": "test-password-long"}).json["csrfToken"]
    yield assistant_client, other
    STATE.clear()
    STATE.update(previous)


def workbook(client, kind, name):
    if kind == "lecturers":
        book = openpyxl.Workbook()
        book.active.append(["Full Name"])
        book.active.append([name])
        stream = io.BytesIO()
        book.save(stream)
        return stream.getvalue()
    assert client.post("/api/manual/init").status_code == 200
    for path, payload in [
        ("teacher", {"name": "Teacher", "teacherType": "GUEST", "availability": [0, 1, 2]}),
        ("course", {"code": name, "name": "Course " + name, "credits": 3}),
        ("section", {"teacherIds": [0], "courseId": 0, "duration": 3, "classCode": name + "-1",
                     "program": "CSE", "cohort": "K2025", "autoSchedule": True}),
    ]:
        assert client.post("/api/manual/" + path, json=payload).status_code == 200
    return client.get("/api/manual/export").data


def preview(client, kind, name, content):
    res = client.post(f"/api/manual/{kind}/preview", data={"file": (io.BytesIO(content), name + ".xlsx")})
    assert res.status_code == 200, res.json
    return res.json["importId"]


@pytest.mark.parametrize("kind", ["import", "lecturers"])
@pytest.mark.parametrize("same_user", [False, True])
def test_preview_identity_and_retry(clients, monkeypatch, kind, same_user):
    a, b = clients
    if same_user:
        b = a
    first, second = (workbook(a, kind, name) for name in ("Alpha", "Bravo"))
    x = preview(a, kind, "Alpha", first)
    y = preview(b, kind, "Bravo", second)
    assert x != y
    url = f"/api/manual/{kind}/commit"
    body = {"mode": "replace", "importId": x}
    assert a.post(url, json={"mode": "replace"}).status_code == 400
    if not same_user:
        assert b.post(url, json=body).status_code == 403
    if kind == "import":
        assert a.post(url, json={"importId": x}).status_code == 400
        report = "/api/manual/import/issues.xlsx?importId=" + x
        assert "Alpha" in a.get(report).headers["Content-Disposition"]
        if not same_user:
            assert b.get(report).status_code == 403
        assert a.post("/api/manual/lecturers/commit", json=body).status_code == 409
    before = copy.deepcopy(STATE)
    with monkeypatch.context() as patch:
        patch.setattr("snapshot.save_data_to_db", lambda *a, **kw: False)
        patch.setattr("snapshot.save_meta_json", lambda *a, **kw: False)
        assert a.post(url, json=body).status_code == 500
    assert STATE == before
    assert a.post(url, json=body).status_code == 200
    if kind == "import":
        assert {v["code"] for v in STATE["data"]["courses"].values()} == {"Alpha"}
    else:
        assert next(iter(STATE["co_huu"]["byKey"].values()))["name"] == "Alpha"
    assert a.post(url, json=body).status_code == 409
    assert b.post(url, json={**body, "importId": y}).status_code == 409


def test_expiry_and_merge(clients, monkeypatch):
    a, _ = clients
    content = workbook(a, "import", "Alpha")
    workbook(a, "import", "Bravo")
    url = "/api/manual/import/commit"
    x = preview(a, "import", "Alpha", content)
    with monkeypatch.context() as patch:
        patch.setattr("domain.import_sessions.now", lambda: 10**12)
        assert a.post(url, json={"mode": "merge", "importId": x}).status_code == 409
    y = preview(a, "import", "Alpha", content)
    body = {"mode": "merge", "importId": y}
    assert a.post(url, json=body).status_code == 200
    assert a.post(url, json=body).status_code == 409
    assert len(STATE["data"]["sections"]) == 2
