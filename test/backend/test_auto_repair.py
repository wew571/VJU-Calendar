# -*- coding: utf-8 -*-
import copy

import pytest

from database import create_user, load_data_from_db
from domain.sections import empty_manual_data
from state import STATE


def _make_conflict_data():
    data = empty_manual_data()
    data["params"].update({"numDays": 7, "slotsPerDay": 12, "ltPool": 4, "labPool": 2})
    data["programs"] = ["ECE"]
    data["program_faculty"] = {0: 0}
    data["program_names_reverse"] = {0: "ECE"}
    data["coordinator_names"] = {0: ""}
    data["num_programs"] = 1
    data["num_resident"] = 1
    data["num_guest"] = 0
    data["courses"] = {
        0: {"id": 0, "code": "ECE101", "name": "Course 1", "credits": 2},
        1: {"id": 1, "code": "ECE102", "name": "Course 2", "credits": 2},
        2: {"id": 2, "code": "ECE103", "name": "Course 3", "credits": 2},
    }
    data["teachers"] = {
        1: {"id": 1, "name": "GV A", "type": "RESIDENT", "availability_source": "declared", "programs": ["ECE"]},
    }
    # GV A is free Monday periods 2-3 (slot 1) and Tuesday periods 2-3 (slot 13)
    data["manual_teacher_windows"] = {1: [1, 2, 13, 14]}
    data["sections"] = {
        # Section 1: manually pinned via real override -> must be SKIPPED
        1: {
            "id": 1, "teacher_id": 1, "teacher_ids": [1], "teacher_type": "RESIDENT",
            "course_id": 0, "course_name": "Course 1", "class_code": "ECE101-1",
            "program": 0, "program_ids": [0], "program_raw": "ECE", "cohort": "K68",
            "duration": 2, "room_type": "LT", "day": 0, "period_start": 1, "period_end": 2,
            "original_slot": 1, "time_assumed": False, "time_source": "manual",
            "location": "Hòa Lạc", "teaching_mode": "Trực tiếp", "replacement_teacher_ids": [],
        },
        # Section 2: imported lock (chot.tuFile) clashing at slot 1 -> MOVABLE to slot 13
        2: {
            "id": 2, "teacher_id": 1, "teacher_ids": [1], "teacher_type": "RESIDENT",
            "course_id": 1, "course_name": "Course 2", "class_code": "ECE102-1",
            "program": 0, "program_ids": [0], "program_raw": "ECE", "cohort": "K68",
            "duration": 2, "room_type": "LT", "day": 0, "period_start": 1, "period_end": 2,
            "original_slot": 1, "time_assumed": False, "time_source": "manual",
            "chot": {"tuFile": True},
            "location": "Hòa Lạc", "teaching_mode": "Trực tiếp", "replacement_teacher_ids": [],
        },
        # Section 3: imported lock clashing at slot 1 with NO 3rd free slot -> waiting (wasPlaced=True)
        3: {
            "id": 3, "teacher_id": 1, "teacher_ids": [1], "teacher_type": "RESIDENT",
            "course_id": 2, "course_name": "Course 3", "class_code": "ECE103-1",
            "program": 0, "program_ids": [0], "program_raw": "ECE", "cohort": "K68",
            "duration": 2, "room_type": "LT", "day": 0, "period_start": 1, "period_end": 2,
            "original_slot": 1, "time_assumed": False, "time_source": "manual",
            "chot": {"tuFile": True},
            "location": "Hòa Lạc", "teaching_mode": "Trực tiếp", "replacement_teacher_ids": [],
        },
    }
    data["submissions"] = {1: [1], 2: [1], 3: [1]}
    return data


@pytest.fixture
def repair_env(assistant_client):
    old = copy.deepcopy(STATE)
    data = _make_conflict_data()
    overrides = {
        1: {"slot": 1, "reason": "Chỉnh tay bởi giáo vụ"},
        2: {"slot": 1, "reason": "Giờ đã chốt trong file"},
        3: {"slot": 1, "reason": "Giờ đã chốt trong file"},
    }
    STATE.update(
        data=data, guestResult=None, residentResult=None,
        overrides=overrides, bo_ghim=set(), extra=None, pham_vi=None,
        teacher_replacement_draft=None, auto_repair_draft=None,
    )
    yield assistant_client, data
    STATE.clear()
    STATE.update(old)


def test_preview_is_nondestructive_and_protects_real_override(repair_env):
    client, _ = repair_env
    before_data = copy.deepcopy(STATE["data"])

    c_res = client.get("/api/manual/sections/conflicts")
    assert c_res.status_code == 200
    assert c_res.get_json()["conflicts"]["teachers"] == 3
    assert c_res.get_json()["draft"] is None

    p_res = client.post("/api/manual/sections/auto-repair/preview", json={"mode": "confirmed"})
    assert p_res.status_code == 200
    draft = p_res.get_json()["draft"]
    assert draft["canConfirm"] is True
    assert [x["sectionId"] for x in draft["skipped"]] == [1]
    assert len(draft["moved"]) == 1
    assert len(draft["waiting"]) == 1
    moved_id = draft["moved"][0]["sectionId"]
    waiting_id = draft["waiting"][0]["sectionId"]
    assert {moved_id, waiting_id} == {2, 3}
    assert draft["moved"][0]["slot"] == 13
    assert draft["moved"][0]["wasImportLock"] is True
    assert draft["waiting"][0]["wasPlaced"] is True
    assert draft["afterConflicts"]["teachers"] == 0
    assert draft["afterConflictsKeepPlaced"]["teachers"] == 1

    # Preview must never mutate STATE["data"] or overrides
    assert STATE["data"] == before_data
    assert STATE["overrides"][2]["slot"] == 1

    # GET conflicts exposes the pending draft
    c2 = client.get("/api/manual/sections/conflicts").get_json()
    assert c2["draft"]["draftId"] == draft["draftId"]


def test_discard_and_guards_reject_stale_or_wrong_draft(repair_env):
    client, _ = repair_env
    draft = client.post("/api/manual/sections/auto-repair/preview", json={"mode": "confirmed"}).get_json()["draft"]

    # Wrong draftId -> 409
    bad = client.post("/api/manual/sections/auto-repair/confirm", json={"draftId": "wrong"})
    assert bad.status_code == 409

    # Different user -> 403
    with client.application.app_context():
        create_user("other_assist", "LongPassword123!", "assistant", email="other_assist@vju.ac.vn")
    other_client = client.application.test_client()
    other_csrf = other_client.post("/api/auth/login", json={"username": "other_assist", "password": "LongPassword123!"}).get_json()["csrfToken"]
    forbidden = other_client.post(
        "/api/manual/sections/auto-repair/confirm",
        json={"draftId": draft["draftId"]},
        headers={"X-CSRF-Token": other_csrf},
    )
    assert forbidden.status_code == 403

    # Viewer role -> 403
    with client.application.app_context():
        create_user("viewer_rep", "LongPassword123!", "viewer", email="viewer_rep@vju.ac.vn")
    viewer_client = client.application.test_client()
    viewer_csrf = viewer_client.post("/api/auth/login", json={"username": "viewer_rep", "password": "LongPassword123!"}).get_json()["csrfToken"]
    assert viewer_client.get("/api/manual/sections/conflicts").status_code == 403
    assert viewer_client.post(
        "/api/manual/sections/auto-repair/preview",
        json={},
        headers={"X-CSRF-Token": viewer_csrf},
    ).status_code == 403
    assert client.post(
        "/api/manual/sections/auto-repair/preview",
        data="not-json",
        content_type="application/json",
    ).status_code == 400

    # Discard clears draft without touching section 2 or 3
    assert client.post("/api/manual/sections/auto-repair/discard").status_code == 200
    assert STATE.get("auto_repair_draft") is None
    assert STATE["data"]["sections"][2]["original_slot"] == 1
    assert STATE["data"]["sections"][3]["original_slot"] == 1

    # Stale fingerprint invalidates confirmation
    draft2 = client.post("/api/manual/sections/auto-repair/preview", json={"mode": "confirmed"}).get_json()["draft"]
    STATE["data"]["sections"][2]["original_slot"] = 2
    stale = client.post("/api/manual/sections/auto-repair/confirm", json={"draftId": draft2["draftId"]})
    assert stale.status_code == 409
    assert STATE.get("auto_repair_draft") is None


@pytest.mark.parametrize("clear_waiting,expected_teachers,wait_cleared", [
    (False, 1, False),
    (True, 0, True),
])
def test_confirm_commits_atomically_to_db(repair_env, clear_waiting, expected_teachers, wait_cleared):
    client, _ = repair_env
    draft = client.post("/api/manual/sections/auto-repair/preview", json={"mode": "confirmed"}).get_json()["draft"]
    moved_id = draft["moved"][0]["sectionId"]
    waiting_id = draft["waiting"][0]["sectionId"]
    res = client.post(
        "/api/manual/sections/auto-repair/confirm",
        json={"draftId": draft["draftId"], "clearWaiting": clear_waiting},
    )
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    assert body["conflicts"]["teachers"] == expected_teachers
    assert STATE.get("auto_repair_draft") is None
    assert STATE["data"]["sections"][1]["original_slot"] == 1
    assert STATE["data"]["sections"][moved_id]["original_slot"] == 13
    assert "chot" not in STATE["data"]["sections"][moved_id]
    expected_w_slot = None if wait_cleared else 1
    assert STATE["data"]["sections"][waiting_id]["original_slot"] == expected_w_slot
    if wait_cleared:
        assert "chot" not in STATE["data"]["sections"][waiting_id]
        assert STATE["data"]["sections"][waiting_id]["time_assumed"] is True

    with client.application.app_context():
        saved = load_data_from_db()["data"]
    assert saved["sections"][str(moved_id)]["original_slot"] == 13
    assert saved["sections"][str(waiting_id)]["original_slot"] == expected_w_slot


def test_full_flow_assign_missing_and_fallback_guest_draft_only(repair_env):
    client, data = repair_env
    # Add placeholder teacher (0), eligible GUEST teacher (2), and missing-teacher section (4)
    data["teachers"][0] = {"id": 0, "name": "Chua phan cong", "type": "GUEST", "placeholder": True}
    data["teachers"][2] = {
        "id": 2, "name": "GV Thinh Giang", "type": "GUEST",
        "availability_source": "declared", "programs": ["ECE"],
    }
    data["manual_teacher_windows"][2] = [1, 2, 13, 14, 25, 26]
    # Approve GV Thinh Giang as fallback for sections 2 & 3 (and course/program for test mode)
    data["sections"][2]["replacement_teacher_ids"] = [2]
    data["sections"][3]["replacement_teacher_ids"] = [2]
    data["sections"][4] = {
        "id": 4, "teacher_id": 0, "teacher_ids": [0], "teacher_type": "GUEST",
        "course_id": 0, "course_name": "Course 1", "class_code": "ECE101-2",
        "program": 0, "program_ids": [0], "program_raw": "ECE", "cohort": "K68",
        "duration": 2, "room_type": "LT", "day": None, "period_start": None, "period_end": None,
        "original_slot": None, "time_assumed": True, "time_source": "auto",
        "replacement_teacher_ids": [2],
        "location": "Hòa Lạc", "teaching_mode": "Trực tiếp",
    }
    data["submissions"][4] = []

    # Invalid timeLimitSeconds rejected
    assert client.post(
        "/api/manual/sections/auto-repair/preview",
        json={"timeLimitSeconds": 2},
    ).status_code == 400

    before = copy.deepcopy(STATE["data"])
    res = client.post(
        "/api/manual/sections/auto-repair/preview",
        json={
            "mode": "confirmed",
            "assignMissingTeachers": True,
            "fallbackGuestTeachers": True,
        },
    )
    assert res.status_code == 200, res.get_json()
    draft = res.get_json()["draft"]
    assert draft["timeLimitSeconds"] == 30
    assert draft["attempts"] >= 1
    assert draft["afterConflicts"]["teachers"] == 0
    assert draft["afterConflicts"]["campuses"] == 0

    reasons = {tc["sectionId"]: tc["reason"] for tc in draft["teacherChanges"]}
    assert reasons.get(4) == "assign_missing"
    assert any(r == "fallback_guest" for r in reasons.values())

    # Preview must NEVER mutate STATE["data"]
    assert STATE["data"] == before

    cf = client.post(
        "/api/manual/sections/auto-repair/confirm",
        json={"draftId": draft["draftId"], "clearWaiting": False},
    )
    assert cf.status_code == 200, cf.get_json()
    assert STATE["data"]["sections"][4]["teacher_id"] == 2
    assert STATE["data"]["sections"][4]["original_slot"] is not None
    assert cf.get_json()["conflicts"]["teachers"] == 0

    with client.application.app_context():
        saved = load_data_from_db()["data"]
    assert saved["sections"]["4"]["teacher_id"] == 2
    assert saved["sections"]["4"]["original_slot"] is not None

