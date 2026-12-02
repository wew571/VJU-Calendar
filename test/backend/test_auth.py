import pytest
from flask.testing import FlaskClient

from app import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("VJU_AUTH_USERNAME", "staff")
    monkeypatch.setenv("VJU_AUTH_PASSWORD", "long-test-password")
    monkeypatch.setenv("VJU_AUTH_ROLE", "assistant")
    monkeypatch.delenv("VJU_AUTH_PROGRAM", raising=False)
    monkeypatch.delenv("VJU_AUTH_TEACHER_ID", raising=False)
    app.config["TESTING"] = True
    app.test_client_class = FlaskClient
    with app.test_client() as test_client:
        yield test_client


def _login(client, username="staff", password="long-test-password"):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return response.get_json()


def test_api_requires_a_session(client):
    assert client.get("/api/state").status_code == 401


def test_login_rejects_bad_credentials_without_creating_a_session(client):
    response = client.post(
        "/api/auth/login",
        json={"username": "staff", "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert client.get("/api/auth/session").get_json() == {"authenticated": False}


def test_login_creates_a_role_bound_session_and_csrf_token(client):
    result = _login(client)
    assert result["user"]["role"] == "assistant"
    assert result["user"]["roleLabel"] == "Trợ lý khoa"
    assert result["csrfToken"]

    current = client.get("/api/auth/session").get_json()
    assert current["authenticated"] is True
    assert current["user"] == result["user"]
    assert current["csrfToken"] == result["csrfToken"]


def test_mutations_require_csrf_and_a_role_capability(client):
    result = _login(client)
    token = result["csrfToken"]

    no_token = client.post("/api/manual/init", json={})
    assert no_token.status_code == 403

    allowed = client.post(
        "/api/manual/init",
        json={},
        headers={"X-CSRF-Token": token},
    )
    assert allowed.status_code == 200


def test_viewer_cannot_mutate_data(client, monkeypatch):
    monkeypatch.setenv("VJU_AUTH_ROLE", "viewer")
    result = _login(client)
    response = client.post(
        "/api/manual/init",
        json={},
        headers={"X-CSRF-Token": result["csrfToken"]},
    )
    assert response.status_code == 403
    assert "không có quyền" in response.get_json()["error"]


def test_gdct_cannot_schedule_another_program(client, monkeypatch):
    monkeypatch.setenv("VJU_AUTH_ROLE", "gdct")
    monkeypatch.setenv("VJU_AUTH_PROGRAM", "FTH")
    result = _login(client)
    response = client.post(
        "/api/solve-guest",
        json={"phamVi": {"programs": ["OTHER"], "cohorts": []}},
        headers={"X-CSRF-Token": result["csrfToken"]},
    )
    assert response.status_code == 403
    assert "chương trình được phân công" in response.get_json()["error"]


def test_missing_account_configuration_is_reported(client, monkeypatch):
    monkeypatch.delenv("VJU_AUTH_USERNAME")
    response = client.post(
        "/api/auth/login",
        json={"username": "staff", "password": "long-test-password"},
    )
    assert response.status_code == 503
    assert "Chưa cấu hình" in response.get_json()["error"]
