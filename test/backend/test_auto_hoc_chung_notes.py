# -*- coding: utf-8 -*-
import os

import pytest

import fate_import
from domain.auto_repair import summarize_conflicts
from domain.excel_rows import build_manual_data_from_rows
from domain.hoc_chung import auto_group_hoc_chung_from_notes
from domain.sections import empty_manual_data

ECE_FILE = r"C:\Users\24110\Downloads\Nga TKB ECE HK2 2026-2027 - ke hoach da co gio.xlsx"


def test_auto_group_hoc_chung_requires_note_and_exact_match():
    data = empty_manual_data()
    data["teachers"][1] = {"id": 1, "name": "GV A", "type": "GUEST"}
    base = {
        "teacher_id": 1, "teacher_ids": [1], "teacher_type": "GUEST",
        "course_id": 1, "course_name": "Máy xây dựng", "duration": 3,
        "room_type": "LT", "day": 4, "period_start": 1, "period_end": 3,
        "original_slot": 48, "time_assumed": False, "location": "Mỹ Đình",
    }
    data["sections"] = {
        0: {**base, "id": 0, "class_code": "ECE3007", "notes": "Học ghép cùng với BCE3007"},
        1: {**base, "id": 1, "class_code": "BCE3007", "notes": "Học ghép cùng với ECE3007"},
        2: {**base, "id": 2, "class_code": "OTHER-1", "notes": ""},
    }
    groups = auto_group_hoc_chung_from_notes(data)
    assert len(groups) == 1
    assert groups[0]["sectionIds"] == [0, 1]
    # Idempotent on repeated calls
    assert auto_group_hoc_chung_from_notes(data) == []


@pytest.mark.skipif(not os.path.exists(ECE_FILE), reason="ECE Excel fixture not present")
def test_ece_may_xay_dung_auto_grouped_eliminates_false_teacher_clash():
    parsed, err = fate_import.read_rows(ECE_FILE)
    assert err is None, err
    data, loi, canh_bao = build_manual_data_from_rows(parsed["rows"])
    assert not loi
    hc_groups = data.get("hoc_chung") or []
    may_xd = [
        g for g in hc_groups
        if {"ECE3007", "BCE3007"}.issubset(set(g.get("classCodes") or []))
    ]
    assert len(may_xd) == 1, f"Expected ECE3007+BCE3007 auto-grouped, got {hc_groups}"
    assert any(w["kind"] == "tu_dong_hoc_chung" for w in canh_bao)
    # No false teacher clash between ECE3007 and BCE3007!
    summary = summarize_conflicts(data)
    assert summary["teachers"] == 0, summary
