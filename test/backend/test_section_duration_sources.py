from domain.excel_rows import resolve_duration


def row(**kwargs):
    return dict(courseCode="A", courseName="Toán", **kwargs)


def test_fixed_duration_beats_conflicting_count():
    result = resolve_duration(row(duration=4, soTiet=3), {})
    assert result["duration"] == 4 and result["needsReview"]
    assert not result["durationAssumed"]


def test_estimates_and_multi_session_ambiguity():
    assert resolve_duration(row(soTiet=3), {})["durationSource"] == "explicit"
    assert resolve_duration(row(teachingHoursLt=60), {})["duration"] == 4
    r = row(teachingHoursLt=60, timeSourceInfo={"count": 2})
    assert resolve_duration(r, {})["durationSource"] == "default"
    r = row(timeSourceInfo={"hints": [(1, 7, 9)]})
    result = resolve_duration(r, {("a", "toán", False): [4, 4]})
    assert result["duration"] == 4 and result["durationAssumed"]
    assert result["needsReview"] and result["durationSource"] == "peer"
