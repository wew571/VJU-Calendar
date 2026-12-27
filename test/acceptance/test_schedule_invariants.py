from copy import deepcopy

import pytest
from domain.schedule_diagnostics import validate_proposal
from domain.sections import empty_manual_data


@pytest.fixture
def timetable():
    data = empty_manual_data()
    data["params"].update(numDays=5, slotsPerDay=12, ltPool=5, labPool=1)
    for t in (1, 2):
        data["teachers"][t] = dict(id=t, type="RESIDENT", availability_source="declared")
        data["manual_teacher_windows"][t] = [1, 2, 3, 4]
    for i, q in enumerate([1, 1, 3]):
        data["sections"][i] = dict(id=i, teacher_ids=[1, 2] if i == 0 else [1], teacher_id=1,
                                   course_id=i, program=0, cohort="", room_type="LT", duration=2,
                                   day=0, period_start=q + 1, period_end=q + 2,
                                   original_slot=q, time_assumed=False, time_source="auto")
    return data


@pytest.mark.parametrize("change,expected", [
    (dict(original_slot=3, period_start=4, period_end=5), "NEW_CONFLICT"),
    (dict(teacher_ids=[1]), "TEACHER"),
    (dict(original_slot=None, time_assumed=True), "LOST_MEETING"),
    (dict(duration=1), "DURATION"),
    (dict(class_code="other"), "OUT_OF_SCOPE"),
])
def test_corrupt_meeting(timetable, change, expected):
    proposal = deepcopy(timetable)
    proposal["sections"][0].update(change)
    scope = set() if expected == "OUT_OF_SCOPE" else {0}
    assert expected in validate_proposal(timetable, proposal, scope)["errors"]


def test_simulation_cannot_promote_to_declared(timetable):
    timetable["teachers"][1]["availability_source"] = "generated"
    proposal = deepcopy(timetable)
    proposal["teachers"][1]["availability_source"] = "declared"
    assert "AVAILABILITY" in validate_proposal(timetable, proposal, {0}, mode="test", domains={1: [1]})["errors"]
