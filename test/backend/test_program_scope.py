# -*- coding: utf-8 -*-
"""GV thinh giang tach theo CTDT + chong ghi de khi nhieu CTDT cung sua
(TC-S2-BS-15, TC-S2-BS-22, QA-S2-BS-02/04) va DPCT duoc gan CTDT.
Chay: python -m pytest test/backend/test_program_scope.py -q"""

import sqlite3

import pytest

import api.manual_teacher as manual_teacher_api
from app import app
from client_helpers import AuthenticatedTestClient
from database import create_user, initialize_database, list_users
from domain.sections import empty_manual_data
from domain.teachers import chuong_trinh_theo_gv, gv_thuoc_ctdt
from state import STATE

PASSWORD = "scope-test-password"


def get_user_by_username(username, path):
    return next(u for u in list_users(path=path) if u["username"] == username)


def _lop(sid, program, teacher_id):
    return {
        "id": sid, "course_id": None, "course_name": f"Mon {sid}", "teacher_id": teacher_id,
        "teacher_ids": [teacher_id], "teacher_type": "GUEST", "duration": 2,
        "time_assumed": True, "original_slot": None, "room_type": "LT", "program": program,
        "program_ids": [program], "class_code": f"L{sid}", "cohort": "VJU2025",
    }


def _gv(tid, **extra):
    return {"id": tid, "name": f"GV {tid}", "type": "GUEST", "org": "", "title": "",
            "email": "", "phone": "", **extra}


@pytest.fixture(autouse=True)
def _khong_ghi_snapshot(monkeypatch):
    monkeypatch.setattr(manual_teacher_api, "save_snapshot", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def _du_lieu():
    d = empty_manual_data()
    d["programs"] = ["FTH", "BCSE"]
    d["program_names_reverse"] = {0: "FTH", 1: "BCSE"}
    d["program_faculty"] = {0: 0, 1: 0}
    d["teachers"] = {
        1: _gv(1),                          # day lop FTH
        2: _gv(2),                          # day lop BCSE
        3: _gv(3),                          # chua thuoc CTDT nao -> dung chung
        4: _gv(4, programs=["BCSE"]),       # khai bao tay BCSE, chua co lop
    }
    d["sections"] = {1: _lop(1, 0, 1), 2: _lop(2, 1, 2)}
    STATE["data"] = d
    STATE["extra"] = None
    STATE["guestResult"] = None
    STATE["residentResult"] = None
    yield
    STATE["data"] = None


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "scope.sqlite3"
    initialize_database(path)
    create_user("assistant", PASSWORD, "assistant", path=path)
    create_user("gdct-fth", PASSWORD, "gdct", program="FTH", path=path)
    create_user("dpct-bcse", PASSWORD, "dpct", program="BCSE", path=path)
    create_user("dpct-all", PASSWORD, "dpct", path=path)
    return path


def _client(db_path, username):
    app.config["DATABASE_PATH"] = str(db_path)
    app.config["TESTING"] = True
    app.test_client_class = AuthenticatedTestClient
    client = app.test_client()
    res = client.post("/api/auth/login", json={"username": username, "password": PASSWORD})
    assert res.status_code == 200, res.get_json()
    client.csrf_token = res.get_json()["csrfToken"]
    return client


def _sua_ten(client, tid, **extra):
    return client.patch(f"/api/manual/teacher/{tid}", json={"name": f"Ten moi {tid}", **extra})


def test_ctdt_cua_gv_gom_khai_bao_va_lop_dang_day():
    m = chuong_trinh_theo_gv(STATE["data"])
    assert m[1] == ["FTH"] and m[2] == ["BCSE"] and m[3] == [] and m[4] == ["BCSE"]
    assert gv_thuoc_ctdt(STATE["data"], 3, "FTH") is True  # dung chung
    assert gv_thuoc_ctdt(STATE["data"], 2, "fth") is False


def test_gdct_chi_sua_gv_thinh_giang_cua_ctdt_minh_va_gv_dung_chung(db_path):
    c = _client(db_path, "gdct-fth")
    assert _sua_ten(c, 1).status_code == 200
    assert _sua_ten(c, 3).status_code == 200
    assert _sua_ten(c, 2).status_code == 403
    assert _sua_ten(c, 4).status_code == 403
    assert c.post("/api/manual/teacher/2/generate-availability").status_code == 403
    assert STATE["data"]["teachers"][2]["name"] == "GV 2"


def test_dpct_duoc_gan_ctdt_va_bi_gioi_han_theo_ctdt(db_path):
    assert get_user_by_username("dpct-bcse", path=db_path)["program"] == "BCSE"
    c = _client(db_path, "dpct-bcse")
    assert _sua_ten(c, 2).status_code == 200
    assert _sua_ten(c, 4).status_code == 200
    assert _sua_ten(c, 1).status_code == 403
    tat_ca = _client(db_path, "dpct-all")
    assert _sua_ten(tat_ca, 1).status_code == 200  # DPCT khong gan CTDT: dung chung nhu cu


def test_gv_moi_do_gdct_tao_tu_gan_ctdt_va_khong_tu_chon_ctdt(db_path):
    c = _client(db_path, "gdct-fth")
    res = c.post("/api/manual/teacher", json={"name": "GV moi", "teacherType": "GUEST"})
    assert res.status_code == 200
    moi = max(STATE["data"]["teachers"].values(), key=lambda t: t["id"])
    assert moi["programs"] == ["FTH"]
    bi_chan = c.post("/api/manual/teacher", json={"name": "GV X", "teacherType": "GUEST", "programs": ["BCSE"]})
    assert bi_chan.status_code == 403
    assert _sua_ten(c, 1, programs=["BCSE"]).status_code == 403


def test_tro_ly_gan_ctdt_va_phan_hoi_tra_ve_programs_version(db_path):
    c = _client(db_path, "assistant")
    res = c.patch("/api/manual/teacher/3", json={"programs": ["FTH", " BCSE ", "FTH"]})
    assert res.status_code == 200
    gv3 = next(t for t in res.get_json()["teachers"] if t["id"] == 3)
    assert gv3["declaredPrograms"] == ["FTH", "BCSE"]
    assert set(gv3["programs"]) == {"FTH", "BCSE"}
    assert gv3["version"] == 1
    assert c.patch("/api/manual/teacher/3", json={"programs": "FTH"}).status_code == 400


def test_hai_ctdt_cung_sua_mot_gv_nguoi_sau_nhan_409(db_path):
    """TC-S2-BS-22: hai nguoi cung doc version 0; nguoi dau luu thanh cong,
    nguoi sau gui version cu bi tu choi 409 va du lieu cua nguoi dau giu nguyen."""
    gdct = _client(db_path, "gdct-fth")
    dpct = _client(db_path, "dpct-all")
    assert _sua_ten(gdct, 1, version=0).status_code == 200
    res = dpct.patch("/api/manual/teacher/1", json={"name": "Ghi de", "version": 0})
    assert res.status_code == 409
    assert res.get_json()["currentVersion"] == 1
    assert STATE["data"]["teachers"][1]["name"] == "Ten moi 1"
    assert dpct.patch("/api/manual/teacher/1", json={"name": "Sau khi tai lai", "version": 1}).status_code == 200
    assert STATE["data"]["teachers"][1]["version"] == 2


def test_csdl_cu_duoc_nang_cap_de_dpct_giu_ctdt(tmp_path):
    path = tmp_path / "old.sqlite3"
    con = sqlite3.connect(path)
    con.execute("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            username TEXT NOT NULL COLLATE NOCASE UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('gdct', 'dpct', 'assistant', 'resident', 'viewer')),
            program TEXT,
            teacher_id INTEGER,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CHECK ((role = 'gdct' AND program IS NOT NULL AND length(trim(program)) > 0)
                   OR (role != 'gdct' AND program IS NULL)),
            CHECK ((role = 'resident' AND teacher_id IS NOT NULL AND teacher_id > 0)
                   OR (role != 'resident' AND teacher_id IS NULL))
        )""")
    con.execute("INSERT INTO users (username, password_hash, role, program) VALUES ('old-gdct', 'x', 'gdct', 'FTH')")
    con.commit()
    con.close()

    initialize_database(path)
    create_user("new-dpct", PASSWORD, "dpct", program="MJM", path=path)
    assert get_user_by_username("old-gdct", path=path)["program"] == "FTH"
    assert get_user_by_username("new-dpct", path=path)["program"] == "MJM"
    with pytest.raises(ValueError):
        create_user("bad-viewer", PASSWORD, "viewer", program="FTH", path=path)
