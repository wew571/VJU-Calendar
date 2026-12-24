import sqlite3

from database import initialize_database, list_users


def seed(client, name):
    assert client.post("/api/manual/init").status_code == 200
    for kind in ("RESIDENT", "GUEST"):
        assert client.post("/api/manual/teacher", json={
            "name": name + kind, "teacherType": kind}).status_code == 200


def test_zero_id_binding_expires_and_requires_explicit_reassignment(assistant_client):
    a = assistant_client
    seed(a, "Old")
    account = dict(username="test-zero", password="test-password-long", role="resident")
    assert a.post("/api/users", json=dict(account, teacherId=1)).status_code == 400
    r = a.post("/api/users", json=dict(account, teacherId=0))
    assert r.status_code == 201
    path = "/api/users/" + str(r.json["user"]["id"])
    c = a.application.test_client()
    c.csrf_token = c.post("/api/auth/login", json=account).json["csrfToken"]
    endpoint = "/api/manual/teacher/0"
    assert c.patch(endpoint, json={"availability": [1, 2]}).status_code == 200
    seed(a, "New")
    assert a.patch(path, json={"isActive": True}).json["user"]["teacherId"] is None
    assert c.get("/api/auth/session").json["user"]["teacherId"] is None
    assert c.patch(endpoint, json={"availability": [3]}).status_code == 403
    assert c.post(endpoint + "/generate-availability", json={}).status_code == 403
    assert a.get("/api/data").json["teachers"][0]["availabilitySlots"] == []
    assert a.patch(path, json={"teacherId": 0}).json["user"]["teacherId"] == 0
    assert c.patch(endpoint, json={"availability": [3]}).status_code == 200


def test_migrate_old_users_twice(tmp_path):
    db = tmp_path / "old.db"
    with sqlite3.connect(db) as conn:
        conn.execute("""CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, email TEXT,
            password_hash TEXT, role TEXT, teacher_id INTEGER CHECK(teacher_id > 0), program TEXT,
            is_active INTEGER, created_at TEXT)""")
        conn.execute("INSERT INTO users VALUES (7,'old',NULL,'hash','resident',1,NULL,1,'date')")
    initialize_database(db)
    initialize_database(db)
    old, = list_users(db)
    assert old["id"] == 7 and old["teacher_dataset"] is None
