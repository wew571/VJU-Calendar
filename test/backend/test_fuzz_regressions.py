# -*- coding: utf-8 -*-
"""Regression tests for bugs discovered by randomized fuzzing."""

from domain.auto_repair import plan_auto_repair_draft, summarize_conflicts
from domain.merge import gop_manual_data
from domain.sections import empty_manual_data
from domain.time_rules import apply_section_time


def test_summarize_conflicts_counts_unscheduled_from_visible_slots():
    data = empty_manual_data()
    data["params"].update({"numDays": 7, "slotsPerDay": 12, "ltPool": 2, "labPool": 1})
    data["teachers"][1] = {"id": 1, "name": "GV A", "type": "RESIDENT", "availability_source": "declared"}
    data["manual_teacher_windows"][1] = [1, 2, 13, 14]
    data["sections"][0] = {
        "id": 0, "teacher_id": 1, "teacher_ids": [1], "teacher_type": "RESIDENT",
        "course_id": 0, "course_name": "Mon A", "class_code": "A-1",
        "program": 0, "program_ids": [0], "program_raw": "ECE", "cohort": "K68",
        "duration": 2, "room_type": "LT", "day": None, "period_start": None, "period_end": None,
        "original_slot": None, "time_assumed": True, "time_source": "auto",
        "location": "Hòa Lạc",
    }
    # Section is stale-unscheduled in data, yet placed in draft visible_slots
    assert summarize_conflicts(data, {0: 1})["unscheduled"] == 0
    assert summarize_conflicts(data, {0: None})["unscheduled"] == 1

    draft = plan_auto_repair_draft(data, {0: None}, mode="confirmed", time_limit=5)
    assert draft["beforeConflicts"]["unscheduled"] == 1
    assert draft["afterConflicts"]["unscheduled"] == 0


def test_merge_syncs_num_days_so_weekend_slots_stay_in_range():
    cu = empty_manual_data()
    cu["params"].update({"numDays": 5, "slotsPerDay": 12})
    cu["teachers"][1] = {"id": 1, "name": "GV A", "type": "GUEST"}
    cu["programs"] = ["ECE"]
    cu["program_names_reverse"] = {0: "ECE"}

    moi = empty_manual_data()
    moi["params"].update({"numDays": 7, "slotsPerDay": 13})
    moi["teachers"][1] = {"id": 1, "name": "GV B", "type": "GUEST"}
    moi["programs"] = ["ECE"]
    moi["program_names_reverse"] = {0: "ECE"}
    moi["courses"][0] = {"id": 0, "code": "WK1", "name": "Weekend", "credits": 2}
    moi["sections"][0] = {
        "id": 0, "teacher_id": 1, "teacher_ids": [1], "teacher_type": "GUEST",
        "course_id": 0, "course_name": "Weekend", "class_code": "WK1-1",
        "program": 0, "program_ids": [0], "program_raw": "ECE", "cohort": "K68",
        "duration": 2, "room_type": "LT", "location": "Mỹ Đình",
    }
    apply_section_time(moi, 0, moi["teachers"][1], 2, {"day": 5, "period_start": 1, "period_end": 2})

    gop_manual_data(cu, moi)
    assert cu["params"]["numDays"] == 7
    assert cu["params"]["slotsPerDay"] == 13
    slot = cu["sections"][0]["original_slot"]
    assert slot == 5 * 13
    assert 0 <= slot < cu["params"]["numDays"] * cu["params"]["slotsPerDay"]


def test_auto_repair_handles_zero_rooms_and_all_locked_safely():
    data = empty_manual_data()
    data["params"].update({"numDays": 6, "slotsPerDay": 12, "ltPool": 0, "labPool": 0})
    data["teachers"][1] = {"id": 1, "name": "GV A", "type": "RESIDENT", "availability_source": "declared"}
    data["manual_teacher_windows"][1] = [1, 2]
    data["sections"][0] = {
        "id": 0, "teacher_id": 1, "teacher_ids": [1], "teacher_type": "RESIDENT",
        "course_id": 0, "course_name": "Locked", "class_code": "L-1",
        "program": 0, "program_ids": [0], "program_raw": "ECE", "cohort": "K68",
        "duration": 2, "room_type": "LT", "original_slot": 1, "time_assumed": False,
        "time_source": "manual", "chot": {"by": "QA"},
    }
    draft = plan_auto_repair_draft(data, {0: 1}, mode="confirmed", time_limit=5)
    assert draft["status"] == "NO_TARGETS"
    assert draft["canConfirm"] is False
    assert draft["movedCount"] == 0
