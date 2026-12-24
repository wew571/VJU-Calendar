from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
import pytest

from database import create_user
from state import STATE, isolated_state
from test_automatic_schedule import automatic_api


def test_solver_copy_never_leaks():
    before = deepcopy(STATE)
    for fail in (True, False):
        with pytest.raises(ValueError) if fail else nullcontext():
            with isolated_state() as work:
                STATE["data"] = {"sections": {}}
                STATE["bo_ghim"].add(999)
                assert work["bo_ghim"] == STATE["bo_ghim"]
                if fail:
                    raise ValueError
        assert STATE == before


def second(client, role="assistant", program=None):
    app = client.application
    with app.app_context():
        create_user("other", "test-password-long", role, program=program)
    other = app.test_client()
    r = other.post("/api/auth/login", json={"username": "other", "password": "test-password-long"})
    other.csrf_token = r.json["csrfToken"]
    return other


def test_two_assistants(automatic_api):
    client, data = automatic_api
    other = second(client)
    before = deepcopy(STATE)
    preview = client.post("/api/solve-automatic", json={})
    assert STATE == before
    plan = preview.json["plan"]
    headers = {"X-Plan-Id": plan["planId"], "X-Plan-Version": "1"}
    assert other.get("/api/results", headers=headers).status_code == 403
    assert other.post("/api/teacher-replacement/discard", headers=headers).status_code == 403
    assert other.patch("/api/manual/teacher/2", json={"availability": [9, 10]}).status_code == 200
    assert other.get("/api/manual/export").status_code == 200
    assert client.get("/api/results", headers=headers).json["plan"]["stale"]
    assert client.post("/api/manual/save-schedule", headers=headers).json["code"] == "STALE_REVISION"


def test_solver_does_not_block_other_writers(automatic_api, monkeypatch):
    import api.solve as solver
    from threading import Event
    from concurrent.futures import ThreadPoolExecutor

    client, data = automatic_api
    other = second(client)
    started, resume = Event(), Event()
    original = solver.plan_automatic_schedule

    def pause(*args):
        started.set()
        assert resume.wait(10)
        return original(*args)

    monkeypatch.setattr(solver, "plan_automatic_schedule", pause)
    with ThreadPoolExecutor(1) as pool:
        job = pool.submit(client.post, "/api/solve-automatic", json={})
        assert started.wait(5)
        try:
            assert other.post("/api/manual/init").status_code == 200
        finally:
            resume.set()
        assert job.result().json["code"] == "STALE_REVISION"


def test_phase_requires_same_plan_version(automatic_api):
    client, _ = automatic_api
    assert client.post("/api/solve-resident", json={}).status_code == 400
    client.post("/api/solve-guest", json={})
    assert client.post("/api/solve-resident", json={}, headers={"X-Plan-Version": "0"}).status_code == 409
    assert client.post("/api/solve-resident", json={"phamVi": {"programs": ["OTHER"]}}).status_code == 400


def test_director_cannot_move_shared_class(automatic_api):
    client, data = automatic_api
    other = second(client, "gdct", "CT")
    data["program_names_reverse"][1] = "OTHER"
    data["sections"][2]["program"] = 1
    data["hoc_chung"] = [{"id": 1, "sectionIds": [1, 2]}]
    assert other.post("/api/clear-override", json={"sectionId": 1}).status_code == 403
    result = other.post("/api/solve-automatic", json={})
    assert result.status_code == 200
    assert result.json["residentResult"]["automaticSchedule"]["total"] == 1
    assert other.post("/api/solve-guest", json={"phamVi": {"programs": ["OTHER"]}}).status_code == 403


def test_second_process_cannot_overwrite_after_revision_change(automatic_api):
    import subprocess
    import sys
    import database

    client, _ = automatic_api
    with client.application.app_context():
        engine = database.get_engine()
        cached = engine.schedule_base
        script = """
import sys
from database import get_engine
from domain.schedule_versions import advance, current
engine = get_engine(sys.argv[1])
base = current(engine)
with engine.begin() as conn:
    advance(conn, base)
"""
        subprocess.run([sys.executable, "-c", script, client.application.config["DATABASE_PATH"]],
                       cwd=str(Path(database.__file__).parent), check=True)
        assert engine.schedule_base == cached
    assert client.post("/api/manual/init").json["code"] == "STALE_REVISION"
