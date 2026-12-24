import copy

import pytest
from sqlalchemy import event

from database import get_engine, load_data_from_db, load_meta_json
from domain.hoan_tac import nap_moc
from snapshot import load_snapshot
from state import STATE
from test_automatic_schedule import automatic_api


@pytest.mark.parametrize("automatic", [False, True])
@pytest.mark.parametrize("failure", ["false", "exception", "checkpoint"])
def test_failed_write_is_retryable(automatic_api, monkeypatch, automatic, failure):
    client, _ = automatic_api
    save = "/api/manual/save-schedule"
    assert client.post(save).status_code == 200
    if automatic:
        assert client.post("/api/solve-automatic", json={}).status_code == 200
    STATE["extra"] = {"sourceLabel": "unsaved"}
    before = copy.deepcopy(STATE)
    with client.application.app_context():
        persisted = load_data_from_db(), load_meta_json("moc_hoan_tac")
        engine = get_engine()

    def fail_checkpoint(conn, cursor, statement, parameters, context, many):
        if "INSERT INTO system_metadata" in statement and parameters[0] == "moc_hoan_tac":
            raise RuntimeError("simulated checkpoint failure")

    def fail_save(*args, **kwargs):
        if failure == "exception":
            raise RuntimeError("simulated database failure")
        return False

    with monkeypatch.context() as patch:
        if failure == "checkpoint":
            event.listen(engine, "before_cursor_execute", fail_checkpoint)
        else:
            patch.setattr("snapshot.save_data_to_db", fail_save)
        try:
            response = client.post(save)
        finally:
            if failure == "checkpoint":
                event.remove(engine, "before_cursor_execute", fail_checkpoint)
    assert response.status_code == 500
    assert response.json["code"] == "PERSIST_FAILED"
    assert STATE == before
    with client.application.app_context():
        assert persisted == (load_data_from_db(), load_meta_json("moc_hoan_tac"))
    assert client.post(save).status_code == 200
    with client.application.app_context():
        assert load_data_from_db()["extra"] == STATE["extra"]


def test_restore_scope_and_lecturers_after_restart(automatic_api, monkeypatch):
    client, _ = automatic_api
    scope = {"programs": ["CT"], "cohorts": []}
    STATE.update(co_huu={"byKey": {}, "count": 0}, pham_vi=scope)
    assert client.post("/api/manual/save-schedule").status_code == 200
    STATE.update(moc_hoan_tac=None, co_huu=None, pham_vi=None)
    with client.application.app_context():
        nap_moc()
    before = copy.deepcopy(STATE)
    with monkeypatch.context() as patch:
        patch.setattr("snapshot.save_data_to_db", lambda *a, **kw: False)
        assert client.post("/api/manual/hoan-tac").status_code == 500
    assert STATE == before
    assert client.post("/api/manual/hoan-tac").status_code == 200
    assert STATE["co_huu"]["count"] == 0 and STATE["pham_vi"] == scope


def test_edit_failure_restores_memory(automatic_api, monkeypatch):
    client, _ = automatic_api
    before = copy.deepcopy(STATE)
    monkeypatch.setattr("snapshot.save_data_to_db", lambda *a, **kw: False)
    response = client.post("/api/manual/course", json={"code": "NEW", "name": "New", "credits": 3})
    assert response.status_code == 500
    assert STATE == before


def test_lecturers_before_courses_and_optional_backup(automatic_api, monkeypatch, tmp_path):
    client, _ = automatic_api
    from snapshot import save_snapshot

    STATE.update(data=None, co_huu={"count": 1, "byKey": {"test": {"name": "test"}}})
    with client.application.app_context():
        assert save_snapshot()
        STATE["co_huu"] = None
        load_snapshot()
        assert STATE["co_huu"]["count"] == 1
        monkeypatch.setenv("VJU_JSON_BACKUP", "true")
        monkeypatch.setattr("snapshot.SNAPSHOT_PATH", str(tmp_path / "missing" / "backup.json"))
        assert client.post("/api/manual/init").status_code == 200
        assert load_data_from_db()["co_huu"]["count"] == 1
