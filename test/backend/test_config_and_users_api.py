# -*- coding: utf-8 -*-
"""Tests for dynamic parameter config API, VJU user/role management API,
and unified SQLite database persistence (7 ERD tables + metadata + undo checkpoint).
"""

import copy
import os
import sqlite3

import pytest
from flask.testing import FlaskClient

import app_config
import scheduler_core
from app import app
from client_helpers import authenticated_test_client
from database import create_user, initialize_database, load_data_from_db, load_meta_json
from domain.hoan_tac import dat_moc, nap_moc
from domain.system_config import reset_system_config, sync_dependent_globals
from snapshot import SNAPSHOT_PATH, load_snapshot, save_snapshot
from state import STATE, reset_ket_qua


@pytest.fixture(autouse=True)
def restore_config_after_test():
    original = copy.deepcopy(app_config.CONFIG)
    yield
    app_config.apply_config_in_place(original)
    sync_dependent_globals()


def _login_as(tmp_path, username, password, role, program=None, teacher_id=None, email=None):
    db_path = tmp_path / "rbac.sqlite3"
    app.config["DATABASE_PATH"] = str(db_path)
    app.config["TESTING"] = True
    initialize_database(db_path)
    create_user(username, password, role, program=program, teacher_id=teacher_id, path=db_path, email=email)
    app.test_client_class = FlaskClient
    client = app.test_client()
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    token = res.get_json()["csrfToken"]
    return client, token, db_path


def test_dynamic_config_get_put_reset_and_runtime_sync(tmp_path):
    client = authenticated_test_client(app, tmp_path / "cfg.sqlite3")
    assert client.post("/api/manual/init").status_code == 200

    res = client.get("/api/config")
    assert res.status_code == 200
    cfg = res.get_json()["config"]
    assert cfg["rooms"]["ltPool"] >= 0

    updated = copy.deepcopy(cfg)
    updated["rooms"]["ltPool"] = 75
    updated["rooms"]["labPool"] = 45
    updated["teacherDayLimits"]["RESIDENT"] = 5
    updated["solver"]["timeLimitSeconds"] = 42
    updated["availabilityGenerator"]["selectionGroupWeights"] = {"daytime": 80, "evening": 20}

    put_res = client.put("/api/config", json={"config": updated})
    assert put_res.status_code == 200
    saved = put_res.get_json()["config"]
    assert saved["rooms"]["ltPool"] == 75
    assert app_config.CONFIG["solver"]["timeLimitSeconds"] == 42
    assert scheduler_core.MAX_DAY_INDEX["RESIDENT"] == 5
    assert STATE["data"]["params"]["ltPool"] == 75
    assert STATE["data"]["params"]["labPool"] == 45

    # Verify config persisted to DB
    db_cfg = load_meta_json("app_config", path=tmp_path / "cfg.sqlite3")
    assert db_cfg["rooms"]["ltPool"] == 75
    assert db_cfg["availabilityGenerator"]["selectionGroupWeights"]["evening"] == 20

    # Invalid config (weights sum != 100) rejected with 400
    bad = copy.deepcopy(saved)
    bad["availabilityGenerator"]["selectionGroupWeights"]["daytime"] = 95
    bad_res = client.put("/api/config", json={"config": bad})
    assert bad_res.status_code == 400

    # Reset restores baseline/example values
    reset_res = client.post("/api/config/reset", json={})
    assert reset_res.status_code == 200
    assert reset_res.get_json()["config"]["rooms"]["ltPool"] == 60


def test_non_assistant_cannot_update_config_or_manage_users(tmp_path):
    client, token, _ = _login_as(
        tmp_path,
        "gdct_user",
        "long-gdct-password",
        "gdct",
        program="BCSE",
        email="gdct.bcse@vju.ac.vn",
    )
    assert client.get("/api/config").status_code == 200
    assert client.put(
        "/api/config",
        json={"config": app_config.CONFIG},
        headers={"X-CSRF-Token": token},
    ).status_code == 403
    assert client.get("/api/users").status_code == 403
    assert client.post(
        "/api/users",
        json={"username": "other", "password": "long-other-password", "role": "viewer"},
        headers={"X-CSRF-Token": token},
    ).status_code == 403


def test_vju_user_lifecycle_email_login_and_role_update(tmp_path):
    db_path = tmp_path / "users_api.sqlite3"
    client = authenticated_test_client(app, db_path)

    # Reject non-VJU email domain
    bad_email = client.post(
        "/api/users",
        json={
            "username": "outsider",
            "email": "user@gmail.com",
            "password": "valid-long-password",
            "role": "dpct",
        },
    )
    assert bad_email.status_code == 400

    # Create user with @vju.ac.vn email
    created_res = client.post(
        "/api/users",
        json={
            "username": "dpct_cse",
            "email": "dpct.cse@vju.ac.vn",
            "password": "valid-long-password",
            "role": "dpct",
        },
    )
    assert created_res.status_code == 201
    created = created_res.get_json()["user"]
    assert created["email"] == "dpct.cse@vju.ac.vn"
    assert "password_hash" not in created

    # List users returns safe payloads
    listed = client.get("/api/users").get_json()["users"]
    assert any(u["username"] == "dpct_cse" and "password_hash" not in u for u in listed)

    # Login directly using VJU email on a separate Flask test client
    app.test_client_class = FlaskClient
    vju_client = app.test_client()
    login_res = vju_client.post(
        "/api/auth/login",
        json={"username": "dpct.cse@vju.ac.vn", "password": "valid-long-password"},
    )
    assert login_res.status_code == 200
    assert login_res.get_json()["user"]["role"] == "dpct"

    # Promote dpct -> gdct with program scope
    patch_res = client.patch(
        f"/api/users/{created['id']}",
        json={"role": "gdct", "program": "BCSE"},
    )
    assert patch_res.status_code == 200
    assert patch_res.get_json()["user"]["role"] == "gdct"
    assert patch_res.get_json()["user"]["program"] == "BCSE"

    # Disable user -> revokes their active session immediately
    disable_res = client.patch(
        f"/api/users/{created['id']}",
        json={"isActive": False},
    )
    assert disable_res.status_code == 200
    assert vju_client.get("/api/state").status_code == 401

    # Self-lockout guard
    me = client.get("/api/auth/session").get_json()["user"]
    self_lock = client.patch(f"/api/users/{me['id']}", json={"isActive": False})
    assert self_lock.status_code == 400


def test_db_primary_persistence_without_json_files(tmp_path, monkeypatch):
    db_path = tmp_path / "full_db.sqlite3"
    json_snap = tmp_path / "should_not_exist.json"
    monkeypatch.setenv("VJU_JSON_BACKUP", "false")
    monkeypatch.setattr("snapshot.SNAPSHOT_PATH", str(json_snap))

    client = authenticated_test_client(app, db_path)
    assert client.post("/api/manual/init").status_code == 200
    t_res = client.post(
        "/api/manual/teacher",
        json={"name": "GV DB Test", "org": "VJU", "teacherType": "GUEST", "availability": [0, 1, 2]},
    )
    assert t_res.status_code == 200
    c_res = client.post(
        "/api/manual/course",
        json={"code": "DB101", "name": "Co so du lieu", "credits": 3},
    )
    assert c_res.status_code == 200

    # Save checkpoint inside app context so it writes to the test DB (not default DB)
    with app.app_context():
        dat_moc("test-checkpoint")
    assert not json_snap.exists()

    # Verify all 7 ERD tables exist and hold persisted records
    with sqlite3.connect(db_path) as conn:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert {
            "users",
            "coordinators",
            "lecturers",
            "lecturer_availabilities",
            "courses",
            "classes",
            "rooms",
            "schedules",
            "system_metadata",
        }.issubset(tables)
        lec_count = conn.execute("SELECT COUNT(*) FROM lecturers").fetchone()[0]
        course_count = conn.execute("SELECT COUNT(*) FROM courses").fetchone()[0]
        assert lec_count == 1
        assert course_count == 1

    # Clear memory STATE completely and reload purely from DB
    STATE["data"] = None
    STATE["extra"] = None
    STATE["moc_hoan_tac"] = None
    reset_ket_qua()

    with app.app_context():
        load_snapshot()
        nap_moc()

    assert STATE["data"] is not None
    assert len(STATE["data"]["teachers"]) == 1
    assert len(STATE["data"]["courses"]) == 1
    assert STATE["moc_hoan_tac"] is not None
    assert STATE["moc_hoan_tac"]["nhan"] == "test-checkpoint"
