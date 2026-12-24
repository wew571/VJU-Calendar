from copy import deepcopy

import pytest

from database import create_user
from state import STATE
from test_plan_completion import seed


def prepare(a, name, program, approve=True):
    with a.application.app_context():
        create_user(name, "test-password-long", "gdct", program=program)
    d = a.application.test_client()
    login = d.post("/api/auth/login", json=dict(username=name, password="test-password-long"))
    d.csrf_token = login.json["csrfToken"]
    trial = d.post("/api/solve-automatic", json={}).json
    assert trial["residentResult"]["automaticSchedule"]["canSave"]
    path = "/api/plans/" + trial["plan"]["planId"]
    assert d.post(path + "/submit", headers={"X-Plan-Version": "1"}, json={"assistantId": 1}).status_code == 200
    if approve:
        assert a.post(path + "/approve", headers={"X-Plan-Version": "2"}).status_code == 200
    return path


def publish(a, path, **headers):
    return a.post(path + "/publish", headers={"X-Plan-Version": "3", **headers})


@pytest.mark.parametrize("approve_first", [True, False])
def test_independent_programs_keep_both_publications(assistant_client, approve_first):
    a = assistant_client
    seed(a, [("CT", "GUEST"), ("OTHER", "GUEST")])
    first = prepare(a, "first", "CT")
    other = prepare(a, "second", "OTHER", approve_first)
    initial = a.get("/api/data").headers
    headers = {k: initial[k] for k in ("X-Dataset-Id", "X-Revision")}
    assert publish(a, first).status_code == 200
    old = deepcopy(STATE["data"]["sections"][0])
    assert a.get(other).json["plan"]["canMerge"]
    if not approve_first:
        assert a.post(other + "/approve", headers={**headers, "X-Plan-Version": "2"}).status_code == 200
    assert publish(a, other, **headers).status_code == 200
    assert STATE["data"]["sections"][0] == old
    assert [s["periodStart"] for s in a.get("/api/data").json["classes"]] == [2, 5]
    assert publish(a, other).status_code == 409


@pytest.mark.parametrize("case", ["same", "teacher", "manual"])
def test_merge_refuses_conflicts_or_untracked_edits(assistant_client, case):
    a = assistant_client
    seed(a, [("CT", "GUEST"), ("OTHER", "GUEST")])
    if case == "teacher":
        STATE["data"]["sections"][1].update(teacher_id=0, teacher_ids=[0])
    first = prepare(a, "first", "CT")
    other = prepare(a, "second", "CT" if case == "same" else "OTHER")
    assert publish(a, first).status_code == 200
    if case == "manual":
        assert a.patch("/api/manual/teacher/1", json={"name": "Changed"}).status_code == 200
    before = deepcopy(STATE)
    rejected = publish(a, other)
    assert rejected.status_code == 409
    if case == "teacher":
        assert "xung đột" in rejected.json["error"]
    assert STATE == before
    assert a.get(other).json["plan"]["status"] == "approved"
