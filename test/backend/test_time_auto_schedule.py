# -*- coding: utf-8 -*-
import copy

import pytest

from domain.sections import empty_manual_data
from domain.time_auto_schedule import (
    auto_schedule_times,
    is_section_slot_valid,
    unscheduled_sections,
)


def _base_data():
    data = empty_manual_data()
    data["params"].update({"numDays": 7, "slotsPerDay": 12, "ltPool": 2, "labPool": 1})
    data["programs"] = ["BCSE", "FTH"]
    data["program_faculty"] = {0: 0, 1: 0}
    data["program_names_reverse"] = {0: "BCSE", 1: "FTH"}
    data["num_programs"] = 2
    data["courses"] = {
        0: {"id": 0, "code": "M0", "name": "Mon 0", "credits": 2},
        1: {"id": 1, "code": "M1", "name": "Mon 1", "credits": 2},
        2: {"id": 2, "code": "M2", "name": "Mon 2", "credits": 2},
    }
    data["teachers"] = {
        0: {"id": 0, "name": "Chưa phân công", "type": "GUEST", "placeholder": True},
        1: {"id": 1, "name": "GV Co Huu A", "type": "RESIDENT", "availability_source": "declared"},
        2: {"id": 2, "name": "GV Co Huu B", "type": "RESIDENT", "availability_source": "generated"},
        3: {"id": 3, "name": "GV Thinh Giang C", "type": "GUEST", "availability_source": "declared"},
        4: {"id": 4, "name": "GV Chua Khai D", "type": "RESIDENT"},
    }
    data["manual_teacher_windows"] = {
        1: [1, 2, 3, 4, 13, 14],         # Mon p2-5, Tue p2-3
        2: [1, 2, 3, 4, 60, 61, 62],     # Mon p2-5, Sat p1-3 (day 5)
        3: [1, 2, 3, 4, 60, 61],         # Mon p2-5, Sat p1-2 (day 5)
        4: [],
    }
    return data


def _add_section(
    data,
    sid,
    *,
    teacher_ids,
    course_id=0,
    program=0,
    cohort="K68",
    duration=2,
    room_type="LT",
    slot=None,
    time_assumed=True,
    location="Hòa Lạc",
    teaching_mode="Trực tiếp",
    chot=None,
    bo_qua=False,
    excel_preferred_slot=None,
):
    spd = data["params"]["slotsPerDay"]
    first_tid = teacher_ids[0]
    teacher_type = (
        "GUEST"
        if any(data["teachers"][t]["type"] == "GUEST" for t in teacher_ids)
        else "RESIDENT"
    )
    day = p_start = p_end = None
    if slot is not None and not time_assumed:
        day, p0 = divmod(slot, spd)
        p_start, p_end = p0 + 1, p0 + duration
    sec = {
        "id": sid,
        "teacher_id": first_tid,
        "teacher_ids": list(teacher_ids),
        "teacher_type": teacher_type,
        "course_id": course_id,
        "course_name": f"Mon {course_id}",
        "class_code": f"M{course_id}-{sid}",
        "program": program,
        "program_ids": [program],
        "cohort": cohort,
        "duration": duration,
        "room_type": room_type,
        "day": day,
        "period_start": p_start,
        "period_end": p_end,
        "original_slot": None if time_assumed else slot,
        "time_assumed": time_assumed,
        "time_source": "auto" if time_assumed else "fixed",
        "location": location,
        "teaching_mode": teaching_mode,
        "bo_qua": bo_qua,
    }
    if chot is not None:
        sec["chot"] = chot
    if excel_preferred_slot is not None:
        sec["excel_preferred_slot"] = excel_preferred_slot
    data["sections"][sid] = sec
    data["submissions"][sid] = [] if time_assumed else [slot]
    return sec


def test_confirmed_schedules_declared_only_and_preserves_input_data():
    data = _base_data()
    _add_section(data, 1, teacher_ids=[1], course_id=0, slot=1, time_assumed=False)
    _add_section(data, 2, teacher_ids=[1], course_id=1, time_assumed=True)
    _add_section(data, 3, teacher_ids=[2], course_id=2, time_assumed=True)  # generated only
    before = copy.deepcopy(data)

    report = auto_schedule_times(data, {1: 1}, mode="confirmed")

    assert data == before
    assert report["mode"] == "confirmed"
    assert report["total"] == 2
    assert report["scheduledCount"] == 1
    scheduled = {item["sectionId"]: item for item in report["scheduled"]}
    assert 2 in scheduled
    assert scheduled[2]["slot"] == 3  # Mon p4-5 (p2-3 busy by section 1)
    assert (scheduled[2]["day"], scheduled[2]["periodStart"], scheduled[2]["periodEnd"]) == (0, 4, 5)
    assert scheduled[2]["timeLabel"] == "Thứ 2, tiết 4-5"
    unresolved = {item["sectionId"]: item["reason"] for item in report["unresolved"]}
    assert unresolved == {3: "NO_CONFIRMED_WINDOW"}


def test_tester_mode_allows_generated_windows_and_enforces_day_cap():
    data = _base_data()
    # Teacher 2 (RESIDENT, generated): only Saturday slots (day 5) available -> blocked by day cap (max Mon-Fri = 4)
    data["manual_teacher_windows"][2] = [60, 61, 62]
    # Teacher 3 (GUEST, generated): Saturday slots allowed (max Sat = 5)
    data["teachers"][3]["availability_source"] = "generated"
    data["manual_teacher_windows"][3] = [61, 62]  # Sat p2-3 (valid Hoa Lac block 2-5)
    _add_section(data, 1, teacher_ids=[2], course_id=0, time_assumed=True)
    _add_section(data, 2, teacher_ids=[3], course_id=1, time_assumed=True)

    report = auto_schedule_times(data, {}, mode="test")

    assert report["scheduledCount"] == 1
    assert report["scheduled"][0]["sectionId"] == 2
    assert report["scheduled"][0]["slot"] == 61
    assert report["unresolved"] == [
        {"sectionId": 1, "classCode": "M0-1", "courseName": "Mon 0", "reason": "NO_VALID_WINDOW"}
    ]


def test_coteaching_requires_all_teachers_confirmed_and_window_intersection():
    data = _base_data()
    # Teacher 1 declared, Teacher 4 undeclared -> NO_CONFIRMED_WINDOW
    _add_section(data, 1, teacher_ids=[1, 4], course_id=0, time_assumed=True)
    # Teacher 1 and Teacher 3 both declared, no overlapping 2-period slot -> NO_VALID_WINDOW
    data["manual_teacher_windows"][3] = [13, 14]  # Tue p2-3
    data["manual_teacher_windows"][1] = [1, 2]    # Mon p2-3 only
    _add_section(data, 2, teacher_ids=[1, 3], course_id=1, time_assumed=True)

    first = auto_schedule_times(data, {}, mode="confirmed")
    reasons = {item["sectionId"]: item["reason"] for item in first["unresolved"]}
    assert first["scheduledCount"] == 0
    assert reasons == {1: "NO_CONFIRMED_WINDOW", 2: "NO_VALID_WINDOW"}

    # Give teacher 1 Tue p2-3 too -> intersection [13, 14] works
    data["manual_teacher_windows"][1] = [1, 2, 13, 14]
    second = auto_schedule_times(data, {}, mode="confirmed", section_ids=[2])
    assert second["scheduledCount"] == 1
    assert second["scheduled"][0]["slot"] == 13


def test_respects_room_pool_student_pairs_campus_and_session_blocks():
    data = _base_data()
    data["params"]["ltPool"] = 1
    data["params"]["labPool"] = 1
    # Teacher 1 has Mon p1-2 (slot 0 -> invalid for Hoa Lac!), Mon p2-3 (1), Mon p4-5 (3), Mon p5-6 (4 -> crosses lunch), Tue p2-3 (13)
    data["manual_teacher_windows"][1] = [0, 1, 2, 3, 4, 5, 13, 14]
    data["manual_teacher_windows"][3] = [0, 1, 2, 3, 4, 5, 13, 14]

    # Fixed external (bo_qua) section at Mon p2-3 (slot 1) for same student group (BCSE, K68):
    # blocks students at slot 1, does NOT consume faculty LT room!
    _add_section(
        data, 10, teacher_ids=[0], course_id=0, program=0, cohort="K68",
        slot=1, time_assumed=False, bo_qua=True, location="Hòa Lạc",
    )
    # Fixed faculty LT section by teacher 3 at Mon p4-5 (slot 3) in Mỹ Đình -> occupies LT pool=1 at slot 3
    # AND fixes teacher 3 to Mỹ Đình on Monday (day 0)
    _add_section(
        data, 11, teacher_ids=[3], course_id=1, program=1, cohort="K69",
        slot=3, time_assumed=False, location="Mỹ Đình",
    )
    # Target section 12: teacher 1, BCSE/K68, Hòa Lạc, LT.
    # - slot 0 blocked by Hòa Lạc session block (starts at p2)
    # - slot 1 blocked by student clash with external section 10 (even though room is free)
    # - slot 2 overlaps slot 1 & 3 (student clash with 10 and LT pool full at 3)
    # - slot 3 blocked by LT pool=1 (section 11)
    # - slot 4 crosses lunch 5->6
    # => MUST land on Tue p2-3 (slot 13)!
    _add_section(
        data, 12, teacher_ids=[1], course_id=2, program=0, cohort="K68",
        time_assumed=True, location="Hòa Lạc",
    )
    # Target section 13: teacher 3, Hòa Lạc, LAB, FTH/K67.
    # Teacher 3 already teaches in Mỹ Đình on day 0 -> cannot teach in Hòa Lạc on day 0!
    # => MUST land on Tue p2-3 (slot 13) using LAB pool (doesn't clash with section 12's LT room or teacher 1).
    _add_section(
        data, 13, teacher_ids=[3], course_id=2, program=1, cohort="K67",
        room_type="LAB", time_assumed=True, location="Hòa Lạc",
    )

    report = auto_schedule_times(data, {10: 1, 11: 3}, mode="confirmed")
    assert report["scheduledCount"] == 2
    by_id = {item["sectionId"]: item["slot"] for item in report["scheduled"]}
    assert by_id == {12: 13, 13: 13}


def test_shared_session_schedules_together_and_aligns_to_fixed_anchor():
    # Part A: two unscheduled hoc_chung members share 1 room when ltPool=1
    data = _base_data()
    data["params"]["ltPool"] = 1
    data["manual_teacher_windows"][1] = [1, 2]
    data["manual_teacher_windows"][3] = [1, 2]
    _add_section(data, 1, teacher_ids=[1], course_id=0, program=0, cohort="K68", time_assumed=True)
    _add_section(data, 2, teacher_ids=[3], course_id=1, program=1, cohort="K68", time_assumed=True)
    data["hoc_chung"] = [{"id": 1, "sectionIds": [1, 2]}]

    report = auto_schedule_times(data, {}, mode="confirmed", section_ids=[1])
    # Passing only [1] automatically expands to include its hoc_chung peer [2]
    assert report["total"] == 2
    assert report["scheduledCount"] == 2
    assert {item["sectionId"]: item["slot"] for item in report["scheduled"]} == {1: 1, 2: 1}

    # Part B: fixed-anchor hoc_chung with same teacher T whose free windows exclude anchor slot S
    data2 = _base_data()
    data2["params"]["ltPool"] = 1
    # Teacher 1's free windows exclude slot 1 (VJU invariant: teaching slot excluded from free windows)
    data2["teachers"][1]["availability_source"] = None
    data2["manual_teacher_windows"][1] = []
    _add_section(data2, 10, teacher_ids=[1], course_id=0, program=0, cohort="K68", slot=1, time_assumed=False)
    _add_section(data2, 11, teacher_ids=[1], course_id=1, program=1, cohort="K69", time_assumed=True)
    data2["hoc_chung"] = [{"id": 1, "sectionIds": [10, 11]}]

    anchored = auto_schedule_times(data2, {10: 1}, mode="confirmed")
    assert anchored["total"] == 1
    assert anchored["scheduledCount"] == 1
    assert anchored["scheduled"][0]["sectionId"] == 11
    assert anchored["scheduled"][0]["slot"] == 1

    # Part C: conflicting campuses in hoc_chung -> SHARED_SESSION
    data2["sections"][11]["location"] = "Mỹ Đình"
    conflict = auto_schedule_times(data2, {10: 1}, mode="confirmed")
    assert conflict["scheduledCount"] == 0
    assert conflict["unresolved"][0]["reason"] == "SHARED_SESSION"


def test_shared_session_does_not_split_when_peer_is_locked_without_time():
    data = _base_data()
    _add_section(data, 1, teacher_ids=[1], course_id=0, time_assumed=True, chot={"by": "TK"})
    _add_section(data, 2, teacher_ids=[3], course_id=1, time_assumed=True)
    data["hoc_chung"] = [{"id": 1, "sectionIds": [1, 2]}]

    report = auto_schedule_times(data, {}, mode="confirmed")
    assert report["scheduledCount"] == 0
    reasons = {item["sectionId"]: item["reason"] for item in report["unresolved"]}
    assert reasons == {1: "LOCKED_WITHOUT_TIME", 2: "SHARED_SESSION"}


def test_scoping_section_ids_and_locked_or_placeholder_reasons():
    data = _base_data()
    _add_section(data, 1, teacher_ids=[0], course_id=0, time_assumed=True)  # placeholder
    _add_section(data, 2, teacher_ids=[1], course_id=1, time_assumed=True, chot={"by": "TK"})  # locked no time
    _add_section(data, 3, teacher_ids=[1], course_id=2, time_assumed=True)  # overridden -> treated as fixed
    _add_section(data, 4, teacher_ids=[1], course_id=2, time_assumed=True)  # schedulable
    _add_section(data, 5, teacher_ids=[3], course_id=1, time_assumed=True)  # excluded by section_ids

    overrides = {3: {"slot": 1, "reason": "ghim tay"}}
    assert unscheduled_sections(data, overrides=overrides) == [1, 2, 4, 5]

    report = auto_schedule_times(data, {3: 1}, overrides=overrides, section_ids=[1, 2, 4], mode="confirmed")
    assert report["total"] == 3
    assert report["scheduledCount"] == 1
    assert report["scheduled"][0]["sectionId"] == 4
    assert report["scheduled"][0]["slot"] == 3  # avoids override slot 1
    reasons = {item["sectionId"]: item["reason"] for item in report["unresolved"]}
    assert reasons == {1: "MISSING_TEACHER", 2: "LOCKED_WITHOUT_TIME"}


def test_is_section_slot_valid_detects_conflicts_and_valid_slots():
    data = _base_data()
    data["params"]["labPool"] = 0
    _add_section(data, 1, teacher_ids=[1], course_id=0, program=0, cohort="K68", slot=1, time_assumed=False)
    _add_section(data, 2, teacher_ids=[3], course_id=1, program=1, cohort="K68", slot=1, time_assumed=False)
    data["sections"][1]["time_source"] = "auto"

    # Benign metadata / different program -> still valid
    assert is_section_slot_valid(data, 1, 1, {1: 1, 2: 1}, mode="confirmed") is True

    # Change room_type to LAB when labPool=0 -> invalid
    data["sections"][1]["room_type"] = "LAB"
    assert is_section_slot_valid(data, 1, 1, {1: 1, 2: 1}, mode="confirmed") is False
    data["sections"][1]["room_type"] = "LT"

    # Change program to match section 2 (same cohort K68, different course) -> student overlap -> invalid
    data["sections"][1]["program"] = 1
    data["sections"][1]["program_ids"] = [1]
    assert is_section_slot_valid(data, 1, 1, {1: 1, 2: 1}, mode="confirmed") is False
    data["sections"][1]["program"] = 0
    data["sections"][1]["program_ids"] = [0]

    # Invalid session block (slot 0 = p1-2 in Hòa Lạc) -> invalid
    assert is_section_slot_valid(data, 1, 0, {1: 0, 2: 1}, mode="confirmed") is False


def test_auto_rearrange_rotates_unlocked_auto_section_to_fit_blocked_target():
    data = _base_data()
    # Teacher 1 can teach Mon p2-3 (1) and Mon p4-5 (3)
    data["manual_teacher_windows"][1] = [1, 2, 3, 4]
    # Teacher 3 can ONLY teach Mon p2-3 (1)
    data["manual_teacher_windows"][3] = [1, 2]

    # Section 1 (teacher 1, BCSE/K68) was previously AUTO-scheduled at slot 1 (unlocked)
    _add_section(data, 1, teacher_ids=[1], course_id=0, program=0, cohort="K68", slot=1, time_assumed=False)
    data["sections"][1]["time_source"] = "auto"

    # Section 2 (teacher 3, BCSE/K68) is unscheduled; its ONLY valid slot (1) clashes with Section 1's students
    _add_section(data, 2, teacher_ids=[3], course_id=1, program=0, cohort="K68", time_assumed=True)

    # Gap-fill alone cannot place Section 2
    no_rot = auto_schedule_times(data, {1: 1}, mode="confirmed", allow_rearrange=False)
    assert no_rot["scheduledCount"] == 0
    assert no_rot["rearrangedCount"] == 0
    assert no_rot["unresolved"][0]["reason"] == "CONFLICT_OR_TIMEOUT"

    # With auto-rearrange enabled: Section 1 rotates 1 -> 3 and Section 2 lands on 1
    rot = auto_schedule_times(data, {1: 1}, mode="confirmed")
    assert rot["scheduledCount"] == 1
    assert rot["scheduled"][0]["sectionId"] == 2
    assert rot["scheduled"][0]["slot"] == 1
    assert rot["rearrangedCount"] == 1
    assert rot["rearranged"][0]["sectionId"] == 1
    assert rot["rearranged"][0]["oldSlot"] == 1
    assert rot["rearranged"][0]["slot"] == 3
    assert rot["unresolved"] == []


def test_auto_rearrange_never_moves_locked_fixed_or_overridden_sections():
    for variant in ("fixed", "chot", "override"):
        data = _base_data()
        data["manual_teacher_windows"][1] = [1, 2, 3, 4]
        data["manual_teacher_windows"][3] = [1, 2]
        _add_section(data, 1, teacher_ids=[1], course_id=0, program=0, cohort="K68", slot=1, time_assumed=False)
        overrides = {}
        if variant == "fixed":
            data["sections"][1]["time_source"] = "fixed"
        elif variant == "chot":
            data["sections"][1]["time_source"] = "auto"
            data["sections"][1]["chot"] = {"by": "TK"}
        else:
            data["sections"][1]["time_source"] = "auto"
            overrides = {1: {"slot": 1, "reason": "ghim tay"}}

        _add_section(data, 2, teacher_ids=[3], course_id=1, program=0, cohort="K68", time_assumed=True)
        report = auto_schedule_times(data, {1: 1}, overrides=overrides, mode="confirmed")
        assert report["scheduledCount"] == 0, variant
        assert report["rearrangedCount"] == 0, variant
        assert report["unresolved"][0]["reason"] == "CONFLICT_OR_TIMEOUT", variant


def test_auto_rearrange_rotates_shared_session_atomically_without_splitting():
    data = _base_data()
    data["params"]["ltPool"] = 1
    # Teacher 1 & 2 (auto hoc_chung pair) both free at Mon p2-3 (1) and Mon p4-5 (3)
    data["manual_teacher_windows"][1] = [1, 2, 3, 4]
    data["teachers"][2]["availability_source"] = "declared"
    data["manual_teacher_windows"][2] = [1, 2, 3, 4]
    # Teacher 3 ONLY free at Mon p2-3 (1)
    data["manual_teacher_windows"][3] = [1, 2]

    _add_section(data, 1, teacher_ids=[1], course_id=0, program=0, cohort="K68", slot=1, time_assumed=False)
    _add_section(data, 2, teacher_ids=[2], course_id=1, program=1, cohort="K68", slot=1, time_assumed=False)
    data["sections"][1]["time_source"] = "auto"
    data["sections"][2]["time_source"] = "auto"
    data["hoc_chung"] = [{"id": 1, "sectionIds": [1, 2]}]

    # Target section 3 needs slot 1 (LT pool=1 is occupied by hoc_chung pair 1+2)
    _add_section(data, 3, teacher_ids=[3], course_id=2, program=0, cohort="K69", time_assumed=True)

    report = auto_schedule_times(data, {1: 1, 2: 1}, mode="confirmed")
    assert report["scheduledCount"] == 1
    assert report["scheduled"][0]["sectionId"] == 3
    assert report["scheduled"][0]["slot"] == 1
    assert report["rearrangedCount"] == 2
    assert {r["sectionId"]: r["slot"] for r in report["rearranged"]} == {1: 3, 2: 3}
