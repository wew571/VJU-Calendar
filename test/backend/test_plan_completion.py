from test_plan_isolation import second


def seed(client, programs):
    assert client.post("/api/manual/init").status_code == 200
    for i, (program, kind) in enumerate(programs):
        for path, body in [
            ("teacher", dict(name=f"GV {i}", teacherType=kind, programs=[program],
                             availability=[1+i*3, 2+i*3])),
            ("course", dict(name=f"Mon {i}", code=f"C{i}", credits=2)),
            ("section", dict(teacherIds=[i], courseId=i, duration=2, classCode=f"C{i}-1",
                             program=program, cohort="VJU2026", autoSchedule=True)),
        ]:
            assert client.post("/api/manual/" + path, json=body).status_code == 200


def test_incomplete_step_is_a_draft_only(assistant_client):
    a = assistant_client
    seed(a, [("CT", "GUEST"), ("CT", "RESIDENT")])
    d = second(a, "gdct", "CT")
    for actor in (a, d):
        result = actor.post("/api/solve-guest", json={}).json
        path = "/api/plans/" + result["plan"]["planId"]
        url = path + ("/apply" if actor is a else "/submit")
        response = actor.post(url, json={"assistantId": 1}, headers={"X-Plan-Version": "1"})
        assert response.status_code == 409
        assert "chưa" in response.json["error"]
        assert not result["comparison"]["canSave"]
        assert actor.get(path).json["plan"]["status"] == "draft"
    assert a.get("/api/data").json["classes"][1]["day"] is None


def test_complete_guest_only_program_can_submit(assistant_client):
    a = assistant_client
    seed(a, [("CT", "GUEST"), ("OTHER", "RESIDENT")])
    d = second(a, "gdct", "CT")
    result = d.post("/api/solve-guest", json={}).json
    path = "/api/plans/" + result["plan"]["planId"]
    assert result["comparison"]["canSave"]
    assert d.post(path + "/submit", json={"assistantId": 1}, headers={"X-Plan-Version": "1"}).status_code == 200
