from copy import deepcopy

from database import create_user
from state import STATE
from test_automatic_schedule import automatic_api, scenario

URL = "/api/schedule/readiness"


def test_declared_generated_and_existing_slots(automatic_api):
    client, data = automatic_api
    data["teachers"][1].pop("availability_source")  # real Excel time can stay
    data["teachers"][2]["availability_source"] = "generated"
    before = deepcopy(STATE)
    result = client.post(URL, json={"mode": "automatic"}).json
    assert result["total"] == 3 and result["affected"] == 1 and result["canRun"]
    assert result["issues"][0]["reason"] == "NO_CONFIRMED_WINDOW"
    assert result["issues"][0]["teacherId"] == 2
    assert client.post(URL, json={"mode": "automatic", "testerMode": True}).json["affected"] == 0
    assert STATE == before


def test_group_scope_placeholder_and_locked_time():
    from domain.readiness import check_readiness
    data = scenario()
    data["program_names_reverse"][1] = "B"
    data["sections"][0].update(program_ids=[0, 1], time_assumed=True)
    data["sections"][1].update(program_ids=[1])
    data["sections"][2].update(bo_qua=True)
    data["teachers"][0]["placeholder"] = True
    data["hoc_chung"] = [{"sectionIds": [0, 1]}]
    result = check_readiness(data, {"programs": ["CT"], "cohorts": ["VJU2026"]}, "automatic")
    assert result["total"] == 2
    assert result["affected"] == len({i["sectionId"] for i in result["issues"]})
    assert {"MISSING_TEACHER", "INVALID_MANUAL_TIME"} <= {i["reason"] for i in result["issues"]}
    data["sections"][0].update(time_assumed=False, original_slot=7)
    data["teachers"][0].pop("placeholder")
    assert "SHARED_SESSION" in {i["reason"] for i in check_readiness(data, None, "automatic")["issues"]}


def test_steps_match_guest_guard_and_authorization(automatic_api):
    client, data = automatic_api
    data["teachers"][0]["placeholder"] = True
    report = client.post(URL, json={"mode": "steps"}).json
    assert not report["canRun"] and report["affected"] == 1
    assert client.post("/api/solve-guest", json={}).json["missingCount"] == report["affected"]
    assert client.post(URL, json={"mode": "bad"}).status_code == 400
    assert client.post(URL, json={"mode": "automatic", "phamVi": {"cohorts": [2]}}).status_code == 400
    assert not client.post(URL, json={"mode": "automatic", "phamVi": {"cohorts": ["other"]}}).json["canRun"]
    for role in ("gdct", "viewer", "dpct"):
        create_user(role, "test-password-long", role, program="CT" if role == "gdct" else None,
                    path=client.application.config["DATABASE_PATH"])
        other = client.application.test_client()
        other.csrf_token = other.post("/api/auth/login", json={
            "username": role, "password": "test-password-long"}).json["csrfToken"]
        assert other.post(URL, json={"mode": "steps", "phamVi": {"programs": ["B"]}}).status_code == 403
        response = other.post(URL, json={"mode": "steps"})
        if role == "gdct":
            assert response.json["scope"]["programs"] == ["CT"]
            assert response.json["issues"][0]["action"] == "contact"
        else:
            assert response.status_code == 403


def test_shared_group_respects_external_reservations_without_counting_them():
    from domain.readiness import check_readiness
    data = scenario()
    data["hoc_chung"] = [{"sectionIds": [1, 2]}]
    data["sections"][1].update(bo_qua=True, location="Hòa Lạc")
    data["sections"][2].update(location="Mỹ Đình")
    report = check_readiness(data, None, "automatic")
    assert report["total"] == 2
    assert [(i["sectionId"], i["reason"]) for i in report["issues"]] == [(2, "SHARED_SESSION")]
    data["sections"][2]["location"] = "Hòa Lạc"
    # Same campus, but the external booking is at slot 1 and #2 can only teach at slot 8.
    assert check_readiness(data, None, "automatic")["affected"] == 1
