# -*- coding: utf-8 -*-
"""SQLite persistence for login accounts and their assigned roles."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from flask import current_app, has_app_context
from werkzeug.security import check_password_hash, generate_password_hash

from domain.roles import ROLE_CAPABILITIES, is_role

DEFAULT_DATABASE_PATH = Path(__file__).resolve().parent / "vju_calendar.sqlite3"


def get_database_path():
    if has_app_context() and current_app.config.get("DATABASE_PATH"):
        return Path(current_app.config["DATABASE_PATH"])
    configured = os.environ.get("VJU_DATABASE_PATH")
    if configured:
        path = Path(configured).expanduser()
        return path if path.is_absolute() else Path.cwd() / path
    return DEFAULT_DATABASE_PATH


@contextmanager
def _connection(path=None):
    database_path = Path(path) if path is not None else get_database_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database(path=None):
    roles = ", ".join(f"'{role}'" for role in ROLE_CAPABILITIES)
    with _connection(path) as connection:
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ({roles})),
                program TEXT,
                teacher_id INTEGER,
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (
                    (role = 'gdct' AND program IS NOT NULL AND length(trim(program)) > 0)
                    OR (role != 'gdct' AND program IS NULL)
                ),
                CHECK (
                    (role = 'resident' AND teacher_id IS NOT NULL AND teacher_id > 0)
                    OR (role != 'resident' AND teacher_id IS NULL)
                )
            )
        """)


def _validate_account(username, password, role, program, teacher_id):
    if not isinstance(username, str) or not username.strip() or len(username.strip()) > 64:
        raise ValueError("Tên đăng nhập phải có từ 1 đến 64 ký tự.")
    if not isinstance(password, str) or len(password) < 12:
        raise ValueError("Mật khẩu phải có ít nhất 12 ký tự.")
    if not is_role(role):
        raise ValueError("Vai trò không hợp lệ.")
    if role == "gdct":
        if not isinstance(program, str) or not program.strip():
            raise ValueError("Tài khoản GĐCT phải được gán chương trình đào tạo.")
        if teacher_id is not None:
            raise ValueError("Tài khoản GĐCT không dùng mã giảng viên.")
    elif role == "resident":
        if isinstance(teacher_id, bool) or not isinstance(teacher_id, int) or teacher_id <= 0:
            raise ValueError("Tài khoản giảng viên cơ hữu phải được gán mã giảng viên hợp lệ.")
        if program is not None:
            raise ValueError("Tài khoản giảng viên cơ hữu không dùng chương trình đào tạo.")
    elif program is not None or teacher_id is not None:
        raise ValueError("Vai trò này không dùng chương trình hoặc mã giảng viên.")


def create_user(username, password, role, program=None, teacher_id=None, path=None):
    _validate_account(username, password, role, program, teacher_id)
    with _connection(path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO users (username, password_hash, role, program, teacher_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                username.strip(),
                generate_password_hash(password),
                role,
                program.strip() if isinstance(program, str) else None,
                teacher_id,
            ),
        )
        return cursor.lastrowid


def _account_payload(row):
    if row is None:
        return None
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "program": row["program"],
        "teacherId": row["teacher_id"],
        "isActive": bool(row["is_active"]),
    }


def authenticate_user(username, password, path=None):
    if not isinstance(username, str) or not isinstance(password, str):
        return None
    with _connection(path) as connection:
        row = connection.execute(
            """
            SELECT id, username, password_hash, role, program, teacher_id, is_active
            FROM users WHERE username = ? COLLATE NOCASE
            """,
            (username.strip(),),
        ).fetchone()
    if row is None or not row["is_active"]:
        return None
    if not check_password_hash(row["password_hash"], password):
        return None
    return _account_payload(row)


def get_active_user(user_id, path=None):
    with _connection(path) as connection:
        row = connection.execute(
            """
            SELECT id, username, role, program, teacher_id, is_active
            FROM users WHERE id = ? AND is_active = 1
            """,
            (user_id,),
        ).fetchone()
    return _account_payload(row)


def list_users(path=None):
    with _connection(path) as connection:
        rows = connection.execute(
            """
            SELECT id, username, role, program, teacher_id, is_active, created_at
            FROM users ORDER BY username COLLATE NOCASE
            """
        ).fetchall()
    return [dict(row) for row in rows]


def disable_user(username, path=None):
    with _connection(path) as connection:
        cursor = connection.execute(
            "UPDATE users SET is_active = 0 WHERE username = ? COLLATE NOCASE",
            (username.strip(),),
        )
        return cursor.rowcount == 1
