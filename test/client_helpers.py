from flask.testing import FlaskClient


class AuthenticatedTestClient(FlaskClient):
    def open(self, *args, **kwargs):
        headers = dict(kwargs.get("headers") or {})
        headers.setdefault("X-CSRF-Token", "test-csrf-token")
        kwargs["headers"] = headers
        return super().open(*args, **kwargs)


def authenticated_test_client(app):
    app.config["TESTING"] = True
    app.test_client_class = AuthenticatedTestClient
    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {
            "username": "test-assistant",
            "role": "assistant",
            "program": None,
            "teacherId": None,
        }
        session["csrf_token"] = "test-csrf-token"
    return client
