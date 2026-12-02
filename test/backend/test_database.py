import getpass
import sqlite3
import sys

import pytest

import manage_users
from database import (
    authenticate_user,
    create_user,
    disable_user,
    get_active_user,
    initialize_database,
    list_users,
)


def test_database_schema_stores_roles_and_hashes_passwords(tmp_path):
    database_path = tmp_path / "accounts.sqlite3"
    initialize_database(database_path)
    user_id = create_user(
        "scheduler",
        "correct-horse-staple",
        "gdct",
        program="FTH",
        path=database_path,
    )

    with sqlite3.connect(database_path) as connection:
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        stored_password = connection.execute(
            "SELECT password_hash FROM users WHERE id = ?", (user_id,)
        ).fetchone()[0]

    assert tables == [("users",)]
    assert stored_password != "correct-horse-staple"
    assert authenticate_user("SCHEDULER", "correct-horse-staple", database_path)["program"] == "FTH"
    assert authenticate_user("scheduler", "wrong-password", database_path) is None


def test_database_enforces_role_scope_assignments(tmp_path):
    database_path = tmp_path / "accounts.sqlite3"
    initialize_database(database_path)

    with pytest.raises(ValueError, match="chương trình đào tạo"):
        create_user("manager", "correct-horse-staple", "gdct", path=database_path)
    with pytest.raises(ValueError, match="mã giảng viên"):
        create_user("teacher", "correct-horse-staple", "resident", path=database_path)
    with pytest.raises(ValueError, match="ít nhất 12"):
        create_user("short-pass", "short", "viewer", path=database_path)

    create_user(
        "teacher",
        "correct-horse-staple",
        "resident",
        teacher_id=12,
        path=database_path,
    )
    assert list_users(database_path)[0]["teacher_id"] == 12


def test_usernames_are_unique_without_case_sensitivity(tmp_path):
    database_path = tmp_path / "accounts.sqlite3"
    initialize_database(database_path)
    create_user("Scheduler", "correct-horse-staple", "viewer", path=database_path)

    with pytest.raises(sqlite3.IntegrityError):
        create_user("scheduler", "another-correct-password", "viewer", path=database_path)


def test_disabling_an_account_revokes_login_and_existing_sessions(tmp_path):
    database_path = tmp_path / "accounts.sqlite3"
    initialize_database(database_path)
    user_id = create_user(
        "scheduler",
        "correct-horse-staple",
        "assistant",
        path=database_path,
    )

    assert disable_user("SCHEDULER", database_path)
    assert authenticate_user("scheduler", "correct-horse-staple", database_path) is None
    assert get_active_user(user_id, database_path) is None
    assert not disable_user("missing", database_path)


def test_user_management_cli_creates_lists_and_disables_accounts(
    tmp_path, monkeypatch, capsys
):
    database_path = tmp_path / "accounts.sqlite3"
    monkeypatch.setenv("VJU_DATABASE_PATH", str(database_path))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "manage_users.py",
            "create-user",
            "--username",
            "scheduler",
            "--role",
            "assistant",
        ],
    )
    passwords = iter(("correct-horse-staple", "correct-horse-staple"))
    monkeypatch.setattr(getpass, "getpass", lambda _prompt: next(passwords))

    manage_users.main()
    assert "Created user #1" in capsys.readouterr().out
    assert authenticate_user("scheduler", "correct-horse-staple", database_path)

    monkeypatch.setattr(sys, "argv", ["manage_users.py", "list-users"])
    manage_users.main()
    assert "scheduler\tassistant" in capsys.readouterr().out

    monkeypatch.setattr(
        sys,
        "argv",
        ["manage_users.py", "disable-user", "--username", "scheduler"],
    )
    manage_users.main()
    assert "Disabled user: scheduler." in capsys.readouterr().out
    assert authenticate_user("scheduler", "correct-horse-staple", database_path) is None
