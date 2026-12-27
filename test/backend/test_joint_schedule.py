"""P4 tests for the combined tester action."""
from copy import deepcopy

from test_api_auto_schedule_times import setup_api
from test_time_auto_schedule import _base_data, _add_section
from domain.joint_schedule import plan_joint
from state import STATE


def test_joint_reassigns_flexible_teacher_and_preserves_input():
    d = _base_data()
    d["manual_teacher_windows"].update({1: [1, 2], 3: [1, 2]})
    a = _add_section(d, 0, teacher_ids=[0], course_id=0)
    a["replacement_teacher_ids"] = [1, 3]
    _add_section(d, 1, teacher_ids=[1], course_id=1, program=1)
    before = deepcopy(d)
    plan = plan_joint(d, {}, mode="confirmed")
    assert plan["autoSchedule"]["scheduledCount"] == 2
    assert plan["autoAssignment"]["assignments"][0]["teacherId"] == 3
    assert before == d


def test_joint_cp_sat_repairs_dsatur_dead_end():
    d = _base_data()
    d["manual_teacher_windows"].update({1: [1, 2], 3: [1, 2, 3, 4]})
    a = _add_section(d, 0, teacher_ids=[0], course_id=0)
    a["replacement_teacher_ids"] = [1, 3]
    _add_section(d, 1, teacher_ids=[1], course_id=1, program=1)
    _add_section(d, 2, teacher_ids=[3], course_id=2)
    result = plan_joint(d, {}, mode="confirmed")
    assert result["jointStats"]["dsaturPlaced"] == 2
    assert result["jointStats"]["cpCalls"] == 1
    assert result["autoSchedule"]["scheduledCount"] == 3
    assert result["autoAssignment"]["assignments"][0]["teacherId"] == 3


def test_shared_anchor_and_coteaching_reserve_one_room():
    d = _base_data()
    d["params"]["ltPool"] = 1
    _add_section(d, 0, teacher_ids=[1], slot=1, time_assumed=False)
    _add_section(d, 1, teacher_ids=[1, 3], program=1)
    d["manual_teacher_windows"][1] = []
    d["hoc_chung"] = [{"id": 1, "sectionIds": [0, 1]}]
    result = plan_joint(d, {0: 1}, mode="confirmed")
    assert result["autoSchedule"]["scheduled"][0]["slot"] == 1
    d["manual_teacher_windows"][3] = [3, 4]
    assert not plan_joint(d, {0: 1}, mode="confirmed")["autoSchedule"]["scheduled"]


def test_fixed_only_assignment_and_no_partial_promotion():
    d = _base_data()
    x = _add_section(d, 0, teacher_ids=[0], slot=1, time_assumed=False)
    x["replacement_teacher_ids"] = [1]
    y = _add_section(d, 1, teacher_ids=[0], course_id=1)
    y["replacement_teacher_ids"] = [1]
    d["manual_teacher_windows"][1] = [1, 2]
    result = plan_joint(d, {0: 1}, mode="confirmed")
    assert result["autoAssignment"]["assignedCount"] == 1
    assert result["autoAssignment"]["assignments"][0]["fixed"]
    assert not result["autoSchedule"]["scheduled"]


def test_combined_api_saves_exact_selected_pairs(setup_api):
    client, _ = setup_api
    res = client.post("/api/manual/sections/auto-schedule-times",
                      json={"mode": "test", "assignTeachers": True})
    assert res.status_code == 200
    assert res.json["jointStats"]["completed"] == 3
    for a in res.json["autoAssignment"]["assignments"]:
        section = STATE["data"]["sections"][a["sectionId"]]
        assert (section["teacher_id"], section["original_slot"]) == (a["teacherId"], a["slot"])



def test_generated_shared_anchor_stays_busy_after_save():
    from domain.availability_plan import build_test_domains, finish_simulation
    d = _base_data()
    _add_section(d, 0, teacher_ids=[2], slot=1, time_assumed=False)
    _add_section(d, 1, teacher_ids=[2], program=1)
    d["hoc_chung"] = [{"id": 1, "sectionIds": [0, 1]}]
    working = deepcopy(d)
    domains = build_test_domains(working, {0: 1}, [2])
    working["manual_teacher_windows"].update(domains)
    result = plan_joint(working, {0: 1})
    assert result["autoSchedule"]["scheduled"][0]["slot"] == 1
    finish_simulation(d, working, domains, [1], {0: 1, 1: 1})
    assert {1, 2}.isdisjoint(working["manual_teacher_windows"][2])


def test_parallel_sections_share_a_time_but_need_two_rooms():
    d = _base_data()
    for i, tid in enumerate([1, 3]):
        _add_section(d, i, teacher_ids=[tid])
        d["manual_teacher_windows"][tid] = [1, 2]
    assert plan_joint(d, {})["autoSchedule"]["scheduledCount"] == 2
    d["params"]["ltPool"] = 1
    assert plan_joint(d, {})["autoSchedule"]["scheduledCount"] == 1


def test_excel_program_hint_only_for_unambiguous_test_meeting():
    d = _base_data()
    d["program_names_reverse"][1] = "Chung"
    d["teachers"][3]["programs"] = ["BCSE"]
    primary = _add_section(d, 0, teacher_ids=[1], slot=1, time_assumed=False)
    primary.update(program_raw="BCSE", excel_time_info={"sheet": "A", "row": 10})
    extra = _add_section(d, 1, teacher_ids=[0], program=1, slot=1, time_assumed=False, location="")
    extra.update(class_code=primary["class_code"], program_raw="Chung",
                 excel_time_info={"sheet": "A", "row": 11, "missingClassAndProgram": True})
    before = deepcopy(d)
    result = plan_joint(d, {})["autoAssignment"]["assignments"]
    assert len(result) == 1 and result[0]["teacherId"] == 3
    assert result[0]["needsExpertiseReview"] and result[0]["programSourceRow"] == 10
    assert result[0]["programHint"] == ["BCSE"] and d == before
    assert not plan_joint(d, {}, mode="confirmed")["autoAssignment"]["assignments"]
    changed = plan_joint(d, {1: 3})["autoAssignment"]["assignments"]
    assert changed[0]["teacherId"] == 1 and "programHint" not in changed[0]
    extra["excel_time_info"]["missingClassAndProgram"] = False
    assert not plan_joint(d, {})["autoAssignment"]["assignments"]
    extra["excel_time_info"]["missingClassAndProgram"] = True
    d["sections"][2] = dict(primary, id=2)
    assert not plan_joint(d, {})["autoAssignment"]["assignments"]
