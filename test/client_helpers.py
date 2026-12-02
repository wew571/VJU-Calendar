import atexit
import tempfile
from flask.testing import FlaskClient

_TEMP_DATABASES = []


def _temporary_database_path():
    temporary_directory = tempfile.TemporaryDirectory(prefix="vju-calendar-test-")
    _TEMP_DATABASES.append(temporary_directory)
    return f"{temporary_directory.name}/users.sqlite3"


def _cleanup_temporary_databases():
    for directory in _TEMP_DATABASES:
        directory.cleanup()


atexit.register(_cleanup_temporary_databases)


class AuthenticatedTestClient(FlaskClient):
    def open(self, *args, **kwargs):
        headers = dict(kwargs.get("headers") or {})
        csrf_token = getattr(self, "csrf_token", None)
        if csrf_token:
            headers.setdefault("X-CSRF-Token", csrf_token)
        kwargs["headers"] = headers
        return super().open(*args, **kwargs)


def authenticated_test_client(app, database_path=None):
    from database import create_user, initialize_database

    database_path = database_path or _temporary_database_path()
    app.config["DATABASE_PATH"] = str(database_path)
    initialize_database(database_path)
    create_user(
        "test-assistant",
        "test-password-long",
        "assistant",
        path=database_path,
    )
    app.config["TESTING"] = True
    app.test_client_class = AuthenticatedTestClient
    client = app.test_client()
    response = client.post(
        "/api/auth/login",
        json={"username": "test-assistant", "password": "test-password-long"},
    )
    if response.status_code != 200:
        raise RuntimeError(f"Could not authenticate test client: {response.get_json()}")
    client.csrf_token = response.get_json()["csrfToken"]
    return client
