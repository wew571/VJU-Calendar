# -*- coding: utf-8 -*-
"""BL08 / TC-13: quy tac ky tu cho Ma/Ten hoc phan (them moi va sua).
Chay: python -m pytest test/backend/test_course_input_rules.py -q"""

import pytest

import api.manual_course as manual_course_api
from domain.sections import empty_manual_data
from state import STATE


@pytest.fixture(autouse=True)
def _khong_ghi_snapshot(monkeypatch):
    monkeypatch.setattr(manual_course_api, "save_snapshot", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def _du_lieu():
    d = empty_manual_data()
    d["courses"][1] = {"id": 1, "code": "VJU2022", "name": "Mon", "credits": 3}
    STATE["data"] = d
    STATE["extra"] = None
    STATE["guestResult"] = None
    STATE["residentResult"] = None
    yield
    STATE["data"] = None


@pytest.mark.parametrize("name", ["@@@", "<test>", "Lập trình <b>", "   ", "---"])
def test_them_hoc_phan_ten_khong_hop_le_tra_400(assistant_client, name):
    truoc = len(STATE["data"]["courses"])
    res = assistant_client.post("/api/manual/course", json={"code": "CSE1", "name": name, "credits": 3})
    assert res.status_code == 400
    assert len(STATE["data"]["courses"]) == truoc


@pytest.mark.parametrize("code", ["@@@", "<CSE>", "CSE#1"])
def test_them_hoc_phan_ma_khong_hop_le_tra_400(assistant_client, code):
    res = assistant_client.post("/api/manual/course", json={"code": code, "name": "Mon hop le", "credits": 3})
    assert res.status_code == 400


@pytest.mark.parametrize("code,name", [
    ("CSE3077", "Đảm bảo chất lượng phần mềm"),
    ("JPN 101-A", "Tiếng Nhật cơ sở 1 (Lớp A)"),
    ("", "Kỹ thuật phần mềm & Kiểm thử"),
])
def test_them_hoc_phan_tieng_viet_hop_le(assistant_client, code, name):
    res = assistant_client.post("/api/manual/course", json={"code": code, "name": name, "credits": 3})
    assert res.status_code == 200
    assert any(c["name"] == name for c in STATE["data"]["courses"].values())


def test_sua_hoc_phan_ap_dung_cung_quy_tac(assistant_client):
    assert assistant_client.patch("/api/manual/course/1", json={"name": "<script>"}).status_code == 400
    assert assistant_client.patch("/api/manual/course/1", json={"code": "@@@"}).status_code == 400
    assert STATE["data"]["courses"][1]["name"] == "Mon"
    assert assistant_client.patch("/api/manual/course/1", json={"name": "Môn mới"}).status_code == 200
