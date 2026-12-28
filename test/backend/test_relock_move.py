import pytest

from app import app
from client_helpers import AuthenticatedTestClient
from database import create_user, initialize_database
from domain.chot import chot_lop_hoc_phan
from domain.hoan_tac import hoan_tac
from domain.hoc_chung import tao_nhom
from domain.luoi import dong_bo_ket_qua
from snapshot import save_snapshot
from state import STATE


def _client_as(db_path, role, username, program=None):
    app.config["DATABASE_PATH"] = str(db_path)
    app.config["TESTING"] = True
    initialize_database(db_path)
    create_user(username, "test-password-long", role, program=program, path=db_path)
    app.test_client_class = AuthenticatedTestClient
    c = app.test_client()
    r = c.post("/api/auth/login", json={"username": username, "password": "test-password-long"})
    assert r.status_code == 200
    c.csrf_token = r.get_json()["csrfToken"]
    return c


def _seed_two_sections(assistant):
    """Initialize manual dataset with 2 sections so lock/relock-move tests are self-contained."""
    r = assistant.post("/api/manual/init", json={"numDays": 7, "slotsPerDay": 12, "ltPool": 5, "labPool": 5})
    assert r.status_code == 200

    rt1 = assistant.post("/api/manual/teacher", json={"name": "Nguyễn Tiến Dũng", "teacherType": "GUEST"})
    assert rt1.status_code == 200
    t1 = rt1.get_json()["teachers"][-1]["id"]
    rt2 = assistant.post("/api/manual/teacher", json={"name": "Trần Văn Bình", "teacherType": "GUEST"})
    assert rt2.status_code == 200
    t2 = rt2.get_json()["teachers"][-1]["id"]

    rc1 = assistant.post("/api/manual/course", json={"code": "ECE2006", "name": "Thủy lực công trình"})
    assert rc1.status_code == 200
    c1 = rc1.get_json()["courses"][-1]["id"]
    rc2 = assistant.post("/api/manual/course", json={"code": "ECE2007", "name": "Cơ học đất"})
    assert rc2.status_code == 200
    c2 = rc2.get_json()["courses"][-1]["id"]

    rs1 = assistant.post("/api/manual/section", json={
        "courseId": c1, "classCode": "ECE2006", "teacherId": t1,
        "roomType": "LAB", "duration": 2, "program": "ECE", "cohort": "K23",
        "day": 5, "periodStart": 1, "periodEnd": 2,
    })
    assert rs1.status_code == 200, rs1.get_json()
    s1 = next(c["sectionId"] for c in rs1.get_json()["classes"] if c["classCode"] == "ECE2006")

    rs2 = assistant.post("/api/manual/section", json={
        "courseId": c2, "classCode": "ECE2007", "teacherId": t2,
        "roomType": "LAB", "duration": 2, "program": "ECE", "cohort": "K24",
        "day": 1, "periodStart": 1, "periodEnd": 2,
    })
    assert rs2.status_code == 200, rs2.get_json()
    s2 = next(c["sectionId"] for c in rs2.get_json()["classes"] if c["classCode"] == "ECE2007")
    return s1, s2, t1, t2


def test_relock_move_excel_import_lock_runs_directly_and_supports_undo(tmp_path):
    assistant = _client_as(tmp_path / "relock1.sqlite3", role="assistant", username="tlk1")
    s1, _, _, _ = _seed_two_sections(assistant)

    # Giả lập lớp chốt tự động từ Nhập từ Excel (tuFile=True) tại Thứ 7 tiết 1-2 (slot=60)
    data = STATE["data"]
    data["sections"][s1]["chot"] = {
        "at": "2026-12-28T19:48:00",
        "by": "Nhập từ Excel",
        "note": "Giờ đã chốt trong file",
        "tuFile": True,
        "truoc": {"day": 5, "periodStart": 1, "periodEnd": 2, "timeAssumed": False},
    }
    dong_bo_ket_qua(data, [s1])
    save_snapshot()

    # Dời sang Thứ 2 tiết 3-4 (day=0, period=2 -> slot=2) không cần confirmManualLock
    res = assistant.post(f"/api/manual/section/{s1}/relock-move", json={"slot": 2})
    assert res.status_code == 200
    body = res.get_json()
    assert body["day"] == 0
    assert body["period"] == 2
    assert s1 in body["relockedSectionIds"]

    sec = STATE["data"]["sections"][s1]
    assert sec["day"] == 0
    assert sec["period_start"] == 3
    assert sec["period_end"] == 4
    assert sec["original_slot"] == 2
    # Đã chốt lại ngay sau khi dời và ghi nhận người thực hiện
    assert sec.get("chot") is not None
    assert not sec["chot"].get("tuFile")
    assert sec["chot"]["by"] == "tlk1"

    # Lưới guestResult cũng cập nhật tức thì sang slot mới
    moved_lesson = next(l for l in body["guestResult"]["lessons"] if l["id"] == s1)
    assert moved_lesson["slot"] == 2
    assert moved_lesson["day"] == 0
    assert moved_lesson["period"] == 2

    # Hoàn tác phải khôi phục lại đúng giờ cũ (Thứ 7 tiết 1-2) và trạng thái chốt cũ
    info, err = hoan_tac()
    assert err is None
    assert info is not None
    restored = STATE["data"]["sections"][s1]
    assert restored["day"] == 5
    assert restored["period_start"] == 1
    assert restored["chot"]["tuFile"] is True


def test_relock_move_manual_lock_requires_confirmation_then_succeeds(tmp_path):
    assistant = _client_as(tmp_path / "relock2.sqlite3", role="assistant", username="tlk2")
    s1, _, _, _ = _seed_two_sections(assistant)

    # Chốt tay bởi Trợ lý khoa
    r_chot = assistant.post(f"/api/manual/section/{s1}/chot", json={"by": "Trợ lý khoa A", "note": "GV đã chốt"})
    assert r_chot.status_code == 200

    # Gọi lần đầu chưa có confirmManualLock -> 409 đòi xác nhận 1 bước, dữ liệu không đổi
    r_need = assistant.post(f"/api/manual/section/{s1}/relock-move", json={"slot": 4})
    assert r_need.status_code == 409
    err_body = r_need.get_json()
    assert err_body["needsManualLockConfirm"] is True
    assert err_body["lockedSections"][0]["classCode"] == "ECE2006"
    assert err_body["lockedSections"][0]["by"] == "Trợ lý khoa A"
    assert STATE["data"]["sections"][s1]["day"] == 5

    # Xác nhận 1 bước -> thành công và khóa chốt lại ở ô mới
    r_ok = assistant.post(
        f"/api/manual/section/{s1}/relock-move",
        json={"slot": 4, "confirmManualLock": True},
    )
    assert r_ok.status_code == 200
    sec = STATE["data"]["sections"][s1]
    assert sec["day"] == 0
    assert sec["period_start"] == 5
    assert sec["period_end"] == 6
    assert sec.get("chot") is not None
    assert "GV đã chốt" in (sec["chot"].get("note") or "")


def test_relock_move_shared_hoc_chung_group_syncs_locked_peers(tmp_path):
    assistant = _client_as(tmp_path / "relock3.sqlite3", role="assistant", username="tlk3")
    s1, s2, _, _ = _seed_two_sections(assistant)

    # Đưa s2 về cùng slot với s1 rồi gộp học chung, chốt s2 (chốt từ Excel)
    data = STATE["data"]
    tao_nhom(data, [s1, s2], note="Học chung")
    data["sections"][s2]["chot"] = {
        "at": "2026-12-28T19:50:00",
        "by": "Nhập từ Excel",
        "note": "",
        "tuFile": True,
        "truoc": {"day": 5, "periodStart": 1, "periodEnd": 2, "timeAssumed": False},
    }
    dong_bo_ket_qua(data, [s1, s2])
    save_snapshot()

    # Dời s1 sang Thứ 4 tiết 1-2 (day=2, period=0 -> slot=24) -> cả s1 và s2 cùng dời, s2 chốt lại
    res = assistant.post(f"/api/manual/section/{s1}/relock-move", json={"slot": 24})
    assert res.status_code == 200
    body = res.get_json()
    assert set(body["movedSectionIds"]) == {s1, s2}
    assert body["relockedSectionIds"] == [s2]
    assert STATE["data"]["sections"][s1]["original_slot"] == 24
    assert STATE["data"]["sections"][s2]["original_slot"] == 24
    assert STATE["data"]["sections"][s1].get("chot") is None
    assert STATE["data"]["sections"][s2].get("chot") is not None


def test_relock_move_blocks_gdct_and_preserves_lock_on_conflict(tmp_path):
    db_path = tmp_path / "relock4.sqlite3"
    assistant = _client_as(db_path, role="assistant", username="tlk4")
    s1, s2, t1, _ = _seed_two_sections(assistant)

    # Cho s2 dùng cùng GV t1 ở Thứ 3 tiết 1-2 (slot=12) để tạo xung đột GV khi dời s1 vào slot=12
    data = STATE["data"]
    data["sections"][s2]["teacher_id"] = t1
    data["sections"][s2]["teacher_ids"] = [t1]
    data["sections"][s1]["chot"] = {
        "at": "2026-12-28T19:48:00",
        "by": "Nhập từ Excel",
        "note": "",
        "tuFile": True,
        "truoc": {"day": 5, "periodStart": 1, "periodEnd": 2, "timeAssumed": False},
    }
    dong_bo_ket_qua(data, [s1, s2])
    save_snapshot()

    # Dời s1 sang đúng slot của s2 (trùng GV) không kèm lý do -> 409 conflict & giữ nguyên chốt cũ
    clash_slot = STATE["data"]["sections"][s2]["original_slot"]
    r_clash = assistant.post(f"/api/manual/section/{s1}/relock-move", json={"slot": clash_slot})
    assert r_clash.status_code == 409
    assert r_clash.get_json().get("conflict") is not None
    assert STATE["data"]["sections"][s1]["day"] == 5
    assert STATE["data"]["sections"][s1]["chot"]["tuFile"] is True

    # GĐCT không có quyền manage_data -> 403
    gdct = _client_as(db_path, role="gdct", username="gdct_ece", program="ECE")
    r_forbid = gdct.post(f"/api/manual/section/{s1}/relock-move", json={"slot": 2})
    assert r_forbid.status_code == 403
