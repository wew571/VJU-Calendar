# -*- coding: utf-8 -*-
import copy

import pytest

from database import create_user, load_data_from_db
from domain.sections import empty_manual_data
from state import STATE


def _make_api_data():
    data = empty_manual_data()
    data["params"].update({"numDays": 7, "slotsPerDay": 12, "ltPool": 2, "labPool": 1})
    data["programs"] = ["BCSE", "FTH"]
    data["program_faculty"] = {0: 0, 1: 0}
    data["program_names_reverse"] = {0: "BCSE", 1: "FTH"}
    data["coordinator_names"] = {0: "", 1: ""}
    data["num_programs"] = 2
    data["num_resident"] = 2
    data["num_guest"] = 2
    data["courses"] = {
        0: {"id": 0, "code": "M0", "name": "Mon 0", "credits": 2},
        1: {"id": 1, "code": "M1", "name": "Mon 1", "credits": 2},
        2: {"id": 2, "code": "M2", "name": "Mon 2", "credits": 2},
    }
    data["teachers"] = {
        0: {"id": 0, "name": "Chua phan cong", "type": "GUEST", "placeholder": True},
        1: {"id": 1, "name": "GV A", "type": "RESIDENT", "availability_source": "declared", "programs": ["BCSE"]},
        2: {"id": 2, "name": "GV B", "type": "RESIDENT", "availability_source": "generated", "programs": ["FTH"]},
        3: {"id": 3, "name": "GV C", "type": "RESIDENT"},
    }
    data["manual_teacher_windows"] = {
        1: [1, 2, 3, 4, 13, 14],
        2: [1, 2, 3, 4, 13, 14],
        3: [],
    }
    data["sections"] = {
        0: {
            "id": 0, "teacher_id": 0, "teacher_ids": [0], "teacher_type": "GUEST",
            "course_id": 0, "course_name": "Mon 0", "class_code": "M0-1",
            "program": 0, "program_ids": [0], "program_raw": "BCSE", "cohort": "K68",
            "duration": 2, "room_type": "LT", "day": None, "period_start": None, "period_end": None,
            "original_slot": None, "time_assumed": True, "time_source": "auto",
            "location": "Hòa Lạc", "teaching_mode": "Trực tiếp", "replacement_teacher_ids": [],
        },
        1: {
            "id": 1, "teacher_id": 1, "teacher_ids": [1], "teacher_type": "RESIDENT",
            "course_id": 1, "course_name": "Mon 1", "class_code": "M1-1",
            "program": 0, "program_ids": [0], "program_raw": "BCSE", "cohort": "K68",
            "duration": 2, "room_type": "LT", "day": None, "period_start": None, "period_end": None,
            "original_slot": None, "time_assumed": True, "time_source": "auto",
            "location": "Hòa Lạc", "teaching_mode": "Trực tiếp", "replacement_teacher_ids": [],
        },
        2: {
            "id": 2, "teacher_id": 1, "teacher_ids": [1], "teacher_type": "RESIDENT",
            "course_id": 2, "course_name": "Mon 2", "class_code": "M2-1",
            "program": 1, "program_ids": [1], "program_raw": "FTH", "cohort": "K69",
            "duration": 2, "room_type": "LT", "day": None, "period_start": None, "period_end": None,
            "original_slot": None, "time_assumed": True, "time_source": "auto",
            "location": "Hòa Lạc", "teaching_mode": "Trực tiếp", "replacement_teacher_ids": [],
        },
    }
    data["submissions"] = {0: [], 1: [1, 2, 3, 13], 2: [1, 2, 3, 13]}
    return data


@pytest.fixture
def setup_api(assistant_client):
    old = copy.deepcopy(STATE)
    data = _make_api_data()
    STATE.update(
        data=data, guestResult=None, residentResult=None,
        overrides={}, bo_ghim=set(), extra=None, pham_vi=None,
        teacher_replacement_draft=None,
    )
    yield assistant_client, data
    STATE.clear()
    STATE.update(old)


def _section_body(**overrides):
    body = {
        "teacherIds": [1], "courseId": 1, "classCode": "M1-9",
        "program": "BCSE", "duration": 2, "ltCredits": 2, "thCredits": 0,
        "cohort": "K68", "location": "Hòa Lạc", "teachingMode": "Trực tiếp",
        "autoSchedule": True,
    }
    body.update(overrides)
    return body


def test_auto_schedule_times_confirmed_scopes_to_section_ids_and_persists(setup_api):
    client, _ = setup_api
    res = client.post(
        "/api/manual/sections/auto-schedule-times",
        json={"mode": "confirmed", "sectionIds": [1]},
    )
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    report = body["autoSchedule"]
    assert report["total"] == 1
    assert report["scheduledCount"] == 1
    assert report["scheduled"][0]["sectionId"] == 1
    assert report["scheduled"][0]["slot"] == 1

    sec1 = STATE["data"]["sections"][1]
    sec2 = STATE["data"]["sections"][2]
    assert sec1["time_assumed"] is False
    assert sec1["time_source"] == "auto"
    assert sec1["original_slot"] == 1
    assert "chot" not in sec1
    assert 1 not in STATE["overrides"]
    assert sec2["time_assumed"] is True
    assert sec2["original_slot"] is None
    assert STATE["residentResult"]["placedCount"] == 1

    with client.application.app_context():
        saved = load_data_from_db()["data"]
    assert saved["sections"]["1"]["original_slot"] == 1
    assert saved["sections"]["1"]["time_source"] == "auto"
    assert saved["sections"]["2"]["original_slot"] is None


def test_auto_schedule_times_with_assign_teachers_commits_both_atomically(setup_api):
    client, _ = setup_api
    res = client.post(
        "/api/manual/sections/auto-schedule-times",
        json={"mode": "test", "assignTeachers": True},
    )
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    assert body["autoAssignment"]["assignedCount"] == 1
    assert body["autoAssignment"]["assignments"][0]["sectionId"] == 0
    assert body["autoAssignment"]["assignments"][0]["teacherId"] == 1
    assert body["autoSchedule"]["total"] == 3
    assert body["autoSchedule"]["scheduledCount"] == 3

    for sid in (0, 1, 2):
        sec = STATE["data"]["sections"][sid]
        assert sec["time_assumed"] is False
        assert sec["time_source"] == "auto"
        assert sec["original_slot"] is not None

    with client.application.app_context():
        saved = load_data_from_db()["data"]
    assert saved["sections"]["0"]["teacher_id"] == 1
    assert saved["sections"]["0"]["original_slot"] is not None
    assert saved["sections"]["1"]["original_slot"] is not None
    assert saved["sections"]["2"]["original_slot"] is not None


def test_auto_schedule_times_rolls_back_both_steps_on_save_error(setup_api, monkeypatch):
    import api.manual_section as api

    client, original_data = setup_api
    STATE["teacher_replacement_draft"] = {"kind": "automatic"}
    monkeypatch.setattr(api, "save_snapshot", lambda **kwargs: False)

    res = client.post(
        "/api/manual/sections/auto-schedule-times",
        json={"mode": "test", "assignTeachers": True},
    )
    assert res.status_code == 409
    assert STATE["data"] is original_data
    assert STATE["data"]["sections"][0]["teacher_id"] == 0
    assert STATE["data"]["sections"][0]["original_slot"] is None
    assert STATE["data"]["sections"][1]["original_slot"] is None
    assert STATE["guestResult"] is None and STATE["residentResult"] is None
    assert STATE["teacher_replacement_draft"] == {"kind": "automatic"}


def test_auto_schedule_times_rejects_invalid_payload_and_unauthorized_role(setup_api):
    client, _ = setup_api
    assert client.post("/api/manual/sections/auto-schedule-times", json={"mode": "bad"}).status_code == 400
    assert client.post("/api/manual/sections/auto-schedule-times", json={"assignTeachers": "yes"}).status_code == 400
    assert client.post("/api/manual/sections/auto-schedule-times", json={"sectionIds": "abc"}).status_code == 400

    db_path = client.application.config["DATABASE_PATH"]
    create_user("viewer-user", "viewer-password-long", "viewer", path=db_path)
    viewer_client = client.application.test_client()
    login = viewer_client.post(
        "/api/auth/login",
        json={"username": "viewer-user", "password": "viewer-password-long"},
    )
    assert login.status_code == 200
    viewer_client.csrf_token = login.get_json()["csrfToken"]
    denied = viewer_client.post("/api/manual/sections/auto-schedule-times", json={"mode": "confirmed"})
    assert denied.status_code == 403


def test_post_and_patch_section_schedule_now_schedules_or_saves_waiting_with_reason(setup_api):
    client, _ = setup_api
    # 1. POST with scheduleNow=True on declared teacher -> scheduled immediately
    created = client.post(
        "/api/manual/section",
        json=_section_body(teacherIds=[1], scheduleNow=True, scheduleMode="confirmed"),
    )
    assert created.status_code == 200, created.get_json()
    c_body = created.get_json()
    assert c_body["autoSchedule"]["scheduledCount"] == 1
    new_sid = c_body["autoSchedule"]["scheduled"][0]["sectionId"]
    new_cls = next(c for c in c_body["classes"] if c["sectionId"] == new_sid)
    assert new_cls["timeAssumed"] is False
    assert new_cls["timeSource"] == "auto"
    assert new_cls["day"] is not None

    # 2. POST with scheduleNow=True on undeclared teacher -> still saved as waiting + explicit reason
    waiting = client.post(
        "/api/manual/section",
        json=_section_body(teacherIds=[3], classCode="M1-10", scheduleNow=True, scheduleMode="confirmed"),
    )
    assert waiting.status_code == 200, waiting.get_json()
    w_body = waiting.get_json()
    assert w_body["autoSchedule"]["scheduledCount"] == 0
    assert w_body["autoSchedule"]["unresolved"][0]["reason"] == "NO_CONFIRMED_WINDOW"
    w_sid = w_body["autoSchedule"]["unresolved"][0]["sectionId"]
    w_cls = next(c for c in w_body["classes"] if c["sectionId"] == w_sid)
    assert w_cls["timeAssumed"] is True
    assert w_cls["day"] is None

    # 3. PATCH switching manual section to auto with scheduleNow=True -> scheduled immediately
    manual_post = client.post(
        "/api/manual/section",
        json=_section_body(
            teacherIds=[1], classCode="M1-11", autoSchedule=False,
            day=0, periodStart=2, periodEnd=3,
        ),
    )
    assert manual_post.status_code == 200
    m_sid = max(c["sectionId"] for c in manual_post.get_json()["classes"])
    switched = client.patch(
        f"/api/manual/section/{m_sid}",
        json=_section_body(
            teacherIds=[1], classCode="M1-11", autoSchedule=True,
            scheduleNow=True, scheduleMode="confirmed",
        ),
    )
    assert switched.status_code == 200, switched.get_json()
    s_body = switched.get_json()
    assert s_body["autoSchedule"]["scheduledCount"] == 1
    assert s_body["autoSchedule"]["scheduled"][0]["sectionId"] == m_sid
    assert STATE["data"]["sections"][m_sid]["time_source"] == "auto"
    assert STATE["data"]["sections"][m_sid]["time_assumed"] is False


def test_patch_unscheduled_hoc_chung_member_schedule_now_aligns_without_wiping_fixed_peer(setup_api):
    client, data = setup_api
    # Section 1 is fixed and chot at slot 1 (Mon p2-3) by teacher 1; teacher 1 free windows exclude slot 1
    data["teachers"][1]["availability_source"] = None
    data["manual_teacher_windows"][1] = []
    sec1 = data["sections"][1]
    sec1.update(day=0, period_start=2, period_end=3, original_slot=1, time_assumed=False, time_source="fixed")
    sec1["chot"] = {"by": "TK", "at": "2026-12-24T10:00:00"}
    data["submissions"][1] = [1]
    # Section 2 is unscheduled, same teacher 1, shared session with section 1
    data["hoc_chung"] = [{"id": 1, "sectionIds": [1, 2]}]

    res = client.patch(
        "/api/manual/section/2",
        json=_section_body(
            teacherIds=[1], courseId=2, classCode="M2-1", program="FTH", cohort="K69",
            autoSchedule=True, scheduleNow=True, scheduleMode="confirmed",
        ),
    )
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    # Peer 1 must stay chot at slot 1 untouched
    assert STATE["data"]["sections"][1]["chot"] == {"by": "TK", "at": "2026-12-24T10:00:00"}
    assert STATE["data"]["sections"][1]["original_slot"] == 1
    # Section 2 aligns to anchor slot 1
    assert body["autoSchedule"]["scheduledCount"] == 1
    assert body["autoSchedule"]["scheduled"][0]["sectionId"] == 2
    assert body["autoSchedule"]["scheduled"][0]["slot"] == 1
    assert STATE["data"]["sections"][2]["original_slot"] == 1
    assert STATE["data"]["sections"][2]["time_source"] == "auto"


def test_patch_revalidate_auto_schedule_keeps_valid_slot_and_moves_conflicting_slot(setup_api):
    client, data = setup_api
    # Schedule section 1 at slot 1 (Mon p2-3, Hòa Lạc, BCSE, K68)
    first = client.post(
        "/api/manual/sections/auto-schedule-times",
        json={"mode": "confirmed", "sectionIds": [1]},
    )
    assert first.status_code == 200
    assert STATE["data"]["sections"][1]["original_slot"] == 1

    # 1. Benign scheduling-field edit (program BCSE -> FTH, still no conflict at slot 1) -> keeps slot 1!
    keep = client.patch(
        "/api/manual/section/1",
        json=_section_body(
            teacherIds=[1], courseId=1, classCode="M1-1", program="FTH", cohort="K68",
            autoSchedule=False, day=0, periodStart=2, periodEnd=3, timeSource="auto",
            revalidateAutoSchedule=True, scheduleMode="confirmed",
        ),
    )
    assert keep.status_code == 200, keep.get_json()
    assert "autoSchedule" not in keep.get_json()
    assert STATE["data"]["sections"][1]["original_slot"] == 1
    assert STATE["data"]["sections"][1]["time_source"] == "auto"

    # 2. Add a fixed section at slot 1 for teacher 1? Better: make section 2 fixed at slot 1 in FTH/K68 (student conflict!)
    sec2 = STATE["data"]["sections"][2]
    sec2.update(
        teacher_id=2, teacher_ids=[2], program=1, program_ids=[1], program_raw="FTH", cohort="K68",
        day=0, period_start=2, period_end=3, original_slot=1, time_assumed=False, time_source="fixed",
    )
    STATE["data"]["submissions"][2] = [1]

    # Now edit section 1 with revalidateAutoSchedule=True (program=FTH, cohort=K68 conflicts with sec2 at slot 1!)
    moved = client.patch(
        "/api/manual/section/1",
        json=_section_body(
            teacherIds=[1], courseId=1, classCode="M1-1", program="FTH", cohort="K68",
            autoSchedule=False, day=0, periodStart=2, periodEnd=3, timeSource="auto",
            revalidateAutoSchedule=True, scheduleMode="confirmed",
        ),
    )
    assert moved.status_code == 200, moved.get_json()
    m_body = moved.get_json()
    assert m_body["autoSchedule"]["scheduledCount"] == 1
    new_slot = m_body["autoSchedule"]["scheduled"][0]["slot"]
    assert new_slot != 1
    assert STATE["data"]["sections"][1]["original_slot"] == new_slot
    assert STATE["data"]["sections"][1]["time_source"] == "auto"
    assert STATE["data"]["sections"][1]["time_assumed"] is False


def test_patch_revalidate_preserves_manual_override_pin_and_overridden_peers(setup_api):
    client, _ = setup_api
    # Auto-schedule section 1 to slot 1, then manually pin it via override
    assert client.post(
        "/api/manual/sections/auto-schedule-times",
        json={"mode": "confirmed", "sectionIds": [1]},
    ).status_code == 200
    STATE["overrides"][1] = {"slot": 1, "reason": "Giáo vụ ghim tay", "problem": None}

    # Add conflicting fixed section 2 at slot 1 (same FTH/K68)
    sec2 = STATE["data"]["sections"][2]
    sec2.update(
        teacher_id=2, teacher_ids=[2], program=1, program_ids=[1], program_raw="FTH", cohort="K68",
        day=0, period_start=2, period_end=3, original_slot=1, time_assumed=False, time_source="fixed",
    )
    STATE["data"]["submissions"][2] = [1]

    # Even if a client sends revalidateAutoSchedule=True, the manual override pin must not be moved or dropped
    res = client.patch(
        "/api/manual/section/1",
        json=_section_body(
            teacherIds=[1], courseId=1, classCode="M1-1", program="FTH", cohort="K68",
            autoSchedule=False, day=0, periodStart=2, periodEnd=3, timeSource="auto",
            revalidateAutoSchedule=True, scheduleMode="confirmed",
        ),
    )
    assert res.status_code == 200, res.get_json()
    assert "autoSchedule" not in res.get_json()
    assert STATE["data"]["sections"][1]["original_slot"] == 1
    assert STATE["overrides"][1]["slot"] == 1
    assert STATE["overrides"][1]["reason"] == "Giáo vụ ghim tay"


def test_auto_schedule_times_persists_rearranged_auto_section_atomically(setup_api):
    client, data = setup_api
    # Teacher 1: Mon p2-3 (1) & Mon p4-5 (3); Teacher 2 declared: Mon p2-3 (1) ONLY
    data["manual_teacher_windows"][1] = [1, 2, 3, 4]
    data["teachers"][2]["availability_source"] = "declared"
    data["manual_teacher_windows"][2] = [1, 2]

    # Place section 1 (auto, unlocked, BCSE/K68) at slot 1
    sec1 = data["sections"][1]
    sec1.update(
        teacher_id=1, teacher_ids=[1], program=0, program_ids=[0], program_raw="BCSE", cohort="K68",
        day=0, period_start=2, period_end=3, original_slot=1, time_assumed=False, time_source="auto",
    )
    data["submissions"][1] = [1]

    # Section 2 (teacher 2, BCSE/K68) is unscheduled and ONLY fits at slot 1
    sec2 = data["sections"][2]
    sec2.update(
        teacher_id=2, teacher_ids=[2], program=0, program_ids=[0], program_raw="BCSE", cohort="K68",
        day=None, period_start=None, period_end=None, original_slot=None, time_assumed=True, time_source="auto",
    )
    data["submissions"][2] = [1]

    res = client.post(
        "/api/manual/sections/auto-schedule-times",
        json={"mode": "confirmed", "sectionIds": [2]},
    )
    assert res.status_code == 200, res.get_json()
    rep = res.get_json()["autoSchedule"]
    assert rep["scheduledCount"] == 1
    assert rep["scheduled"][0]["sectionId"] == 2
    assert rep["scheduled"][0]["slot"] == 1
    assert rep["rearrangedCount"] == 1
    assert rep["rearranged"][0]["sectionId"] == 1
    assert rep["rearranged"][0]["slot"] == 3

    with client.application.app_context():
        saved = load_data_from_db()["data"]
    assert saved["sections"]["1"]["original_slot"] == 3
    assert saved["sections"]["1"]["time_source"] == "auto"
    assert saved["sections"]["2"]["original_slot"] == 1
    assert saved["sections"]["2"]["time_source"] == "auto"
