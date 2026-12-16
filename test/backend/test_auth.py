import pytest
from flask.testing import FlaskClient

from app import app
from database import create_user, disable_user, initialize_database


@pytest.fixture
def client(tmp_path):
    database_path = tmp_path / "auth.sqlite3"
    app.config["DATABASE_PATH"] = str(database_path)
    initialize_database(database_path)
    create_user("staff", "long-test-password", "assistant", path=database_path)
    create_user("viewer", "viewer-test-password", "viewer", path=database_path)
    create_user("gdct", "gdct-test-password", "gdct", program="FTH", path=database_path)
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


def test_logout_clears_session_and_revokes_internal_api_access(client):
    result = _login(client)
    response = client.post(
        "/api/auth/logout",
        json={},
        headers={"X-CSRF-Token": result["csrfToken"]},
    )

    assert response.status_code == 200
    assert client.get("/api/auth/session").get_json() == {"authenticated": False}
    assert client.get("/api/state").status_code == 401
    assert client.post("/api/manual/init", json={}).status_code == 401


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


def test_viewer_cannot_mutate_data(client):
    result = _login(client, "viewer", "viewer-test-password")
    response = client.post(
        "/api/manual/init",
        json={},
        headers={"X-CSRF-Token": result["csrfToken"]},
    )
    assert response.status_code == 403
    assert "không có quyền" in response.get_json()["error"]


def test_gdct_cannot_schedule_another_program(client):
    result = _login(client, "gdct", "gdct-test-password")
    response = client.post(
        "/api/solve-guest",
        json={"phamVi": {"programs": ["OTHER"], "cohorts": []}},
        headers={"X-CSRF-Token": result["csrfToken"]},
    )
    assert response.status_code == 403
    assert "chương trình được phân công" in response.get_json()["error"]


def test_unknown_account_is_rejected(client):
    response = client.post(
        "/api/auth/login",
        json={"username": "missing", "password": "long-test-password"},
    )
    assert response.status_code == 401
    assert response.get_json()["error"] == "Tên đăng nhập hoặc mật khẩu không đúng."


def test_disabling_a_logged_in_user_revokes_the_session(client):
    _login(client)
    assert disable_user("staff", app.config["DATABASE_PATH"])

    assert client.get("/api/state").status_code == 401
    assert client.get("/api/auth/session").get_json() == {"authenticated": False}
    assert client.post("/api/manual/init", json={}).status_code == 401
