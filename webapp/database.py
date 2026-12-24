# -*- coding: utf-8 -*-
"""Database persistence for VJU-Calendar:
- Login accounts & role assignments (`users`, SQLite with optional VJU email login).
- Relational 7-table ERD schema (`coordinators`, `lecturers`, `lecturer_availabilities`,
  `courses`, `classes`, `rooms`, `schedules`) + `system_metadata` via SQLAlchemy
  (MySQL when configured via DATABASE_URL / DB_HOST, SQLite fallback using the same
  database file path as `users`).
"""

import logging
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

from flask import current_app, has_app_context, has_request_context, g, request
from domain import schedule_versions as versions
from sqlalchemy import (
    Boolean,
    Column,
    ForeignKey,
    Integer,
    JSON,
    MetaData,
    SmallInteger,
    String,
    Table,
    Text,
    create_engine,
    delete,
    insert,
    select,
    text,
)
from sqlalchemy.engine.url import make_url
from sqlalchemy.pool import NullPool
from werkzeug.security import check_password_hash, generate_password_hash

from domain.roles import ROLE_CAPABILITIES, is_role

logger = logging.getLogger(__name__)

DEFAULT_DATABASE_PATH = Path(__file__).resolve().parent / "vju_calendar.sqlite3"
_VJU_EMAIL_RE = re.compile(r"^[^@\s]+@(?:vju\.ac\.vn|st\.vju\.ac\.vn)$", re.IGNORECASE)
_UNSET = object()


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


def _normalize_vju_email(email, username=None):
    if email is None or (isinstance(email, str) and not email.strip()):
        if isinstance(username, str) and _VJU_EMAIL_RE.match(username.strip()):
            return username.strip().lower()
        return None
    if not isinstance(email, str) or not _VJU_EMAIL_RE.match(email.strip()):
        raise ValueError("Email VJU phải thuộc tên miền @vju.ac.vn hoặc @st.vju.ac.vn.")
    return email.strip().lower()


# ĐPCT duoc gan CTDT (tuy chon) tu dot don backlog 12/12/2026 - TC-S2-BS-15.
# CSDL tao truoc do co CHECK chi cho GDCT giu `program`; nhan biet qua chuoi nay
# de dung lai bang users (SQLite khong ALTER duoc CHECK).
_USERS_DPCT_PROGRAM_MARK = "role = 'dpct'"


def _users_table_sql(table_name, roles):
    return f"""
            CREATE TABLE IF NOT EXISTS {table_name} (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                email TEXT COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ({roles})),
                program TEXT,
                teacher_id INTEGER,
                teacher_dataset TEXT,
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (
                    (role = 'gdct' AND program IS NOT NULL AND length(trim(program)) > 0)
                    OR (role = 'dpct')
                    OR (role NOT IN ('gdct', 'dpct') AND program IS NULL)
                ),
                CHECK (
                    (role = 'resident' AND teacher_id IS NOT NULL AND teacher_id >= 0)
                    OR (role != 'resident' AND teacher_id IS NULL)
                )
            )
        """


def _migrate_user_bindings(connection, roles):
    row = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'users'"
    ).fetchone()
    if row is None or (_USERS_DPCT_PROGRAM_MARK in row["sql"] and "teacher_dataset" in row["sql"]):
        return
    cols = [r["name"] for r in connection.execute("PRAGMA table_info(users)").fetchall()]
    if "email" not in cols:
        connection.execute("ALTER TABLE users ADD COLUMN email TEXT COLLATE NOCASE")
        cols.append("email")
    col_list = ", ".join(cols)
    connection.execute(_users_table_sql("users_new", roles))
    connection.execute(f"INSERT INTO users_new ({col_list}) SELECT {col_list} FROM users")
    connection.execute("DROP TABLE users")
    connection.execute("ALTER TABLE users_new RENAME TO users")


def initialize_database(path=None):
    roles = ", ".join(f"'{role}'" for role in ROLE_CAPABILITIES)
    with _connection(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        _migrate_user_bindings(connection, roles)
        connection.execute(_users_table_sql("users", roles))
        existing_cols = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(users)").fetchall()
        }
        if "email" not in existing_cols:
            connection.execute("ALTER TABLE users ADD COLUMN email TEXT COLLATE NOCASE")
        connection.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(email) WHERE email IS NOT NULL"
        )


def _validate_role_scope(role, program, teacher_id):
    if not is_role(role):
        raise ValueError("Vai trò không hợp lệ.")
    if role == "gdct":
        if not isinstance(program, str) or not program.strip():
            raise ValueError("Tài khoản GĐCT phải được gán chương trình đào tạo.")
        if teacher_id is not None:
            raise ValueError("Tài khoản GĐCT không dùng mã giảng viên.")
    elif role == "dpct":
        # ĐPCT: CTĐT tuy chon - neu gan thi chi quan ly GV thinh giang cua CTĐT do.
        if program is not None and (not isinstance(program, str) or not program.strip()):
            raise ValueError("Chương trình đào tạo của ĐPCT không hợp lệ.")
        if teacher_id is not None:
            raise ValueError("Tài khoản ĐPCT không dùng mã giảng viên.")
    elif role == "resident":
        if isinstance(teacher_id, bool) or not isinstance(teacher_id, int) or teacher_id < 0:
            raise ValueError("Tài khoản giảng viên cơ hữu phải được gán mã giảng viên hợp lệ.")
        if program is not None:
            raise ValueError("Tài khoản giảng viên cơ hữu không dùng chương trình đào tạo.")
    elif program is not None or teacher_id is not None:
        raise ValueError("Vai trò này không dùng chương trình hoặc mã giảng viên.")


def _validate_account(username, password, role, program, teacher_id, email=None):
    if not isinstance(username, str) or not username.strip() or len(username.strip()) > 64:
        raise ValueError("Tên đăng nhập phải có từ 1 đến 64 ký tự.")
    if not isinstance(password, str) or len(password) < 12:
        raise ValueError("Mật khẩu phải có ít nhất 12 ký tự.")
    _validate_role_scope(role, program, teacher_id)
    _normalize_vju_email(email, username=username)


def create_user(username, password, role, program=None, teacher_id=None, path=None, email=None, *, teacher_dataset=None):
    _validate_account(username, password, role, program, teacher_id, email=email)
    normalized_email = _normalize_vju_email(email, username=username)
    with _connection(path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO users (username, email, password_hash, role, program, teacher_id, teacher_dataset)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                username.strip(),
                normalized_email,
                generate_password_hash(password),
                role,
                program.strip() if isinstance(program, str) else None,
                teacher_id, teacher_dataset,
            ),
        )
        return cursor.lastrowid


def _account_payload(row):
    if row is None:
        return None
    keys = row.keys()
    return {
        "id": row["id"],
        "username": row["username"],
        "email": row["email"] if "email" in keys else None,
        "role": row["role"],
        "program": row["program"],
        "teacherId": row["teacher_id"],
        **({"teacherDataset": row["teacher_dataset"]} if row["role"] == "resident" else {}),
        "isActive": bool(row["is_active"]),
    }


def authenticate_user(username, password, path=None):
    if not isinstance(username, str) or not isinstance(password, str):
        return None
    ident = username.strip()
    with _connection(path) as connection:
        row = connection.execute(
            """
            SELECT id, username, email, password_hash, role, program, teacher_id, teacher_dataset, is_active
            FROM users
            WHERE username = ? COLLATE NOCASE
               OR (email IS NOT NULL AND email = ? COLLATE NOCASE)
            """,
            (ident, ident),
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
            SELECT id, username, email, role, program, teacher_id, teacher_dataset, is_active
            FROM users WHERE id = ? AND is_active = 1
            """,
            (user_id,),
        ).fetchone()
    return _account_payload(row)


def get_user_by_id(user_id, path=None):
    with _connection(path) as connection:
        row = connection.execute(
            """
            SELECT id, username, email, role, program, teacher_id, teacher_dataset, is_active, created_at
            FROM users WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
    return dict(row) if row is not None else None


def list_users(path=None):
    with _connection(path) as connection:
        rows = connection.execute(
            """
            SELECT id, username, email, role, program, teacher_id, teacher_dataset, is_active, created_at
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


def update_user(
    user_id,
    *,
    role=_UNSET,
    program=_UNSET,
    teacher_id=_UNSET,
    teacher_dataset=None,
    email=_UNSET,
    is_active=_UNSET,
    password=None,
    path=None,
):
    current = get_user_by_id(user_id, path=path)
    if current is None:
        return None

    next_role = current["role"] if role is _UNSET else role
    next_program = current["program"] if program is _UNSET else (
        program.strip() if isinstance(program, str) and program.strip() else None
    )
    next_teacher_id = current["teacher_id"] if teacher_id is _UNSET else teacher_id
    # Clear inapplicable scope fields when switching role cleanly
    if next_role not in ("gdct", "dpct") and program is _UNSET:
        next_program = None
    if next_role != "resident" and teacher_id is _UNSET:
        next_teacher_id = None

    _validate_role_scope(next_role, next_program, next_teacher_id)

    if email is _UNSET:
        next_email = current.get("email")
    else:
        next_email = _normalize_vju_email(email, username=None)

    if is_active is _UNSET:
        next_active = current["is_active"]
    elif isinstance(is_active, bool):
        next_active = 1 if is_active else 0
    else:
        raise ValueError("Trạng thái hoạt động phải là boolean.")

    if password is not None:
        if not isinstance(password, str) or len(password) < 12:
            raise ValueError("Mật khẩu phải có ít nhất 12 ký tự.")

    with _connection(path) as connection:
        if password is not None:
            connection.execute(
                """
                UPDATE users
                SET role = ?, program = ?, teacher_id = ?, email = ?, is_active = ?, password_hash = ?
                WHERE id = ?
                """,
                (
                    next_role,
                    next_program,
                    next_teacher_id,
                    next_email,
                    next_active,
                    generate_password_hash(password),
                    user_id,
                ),
            )
        else:
            connection.execute(
                """
                UPDATE users
                SET role = ?, program = ?, teacher_id = ?, email = ?, is_active = ?
                WHERE id = ?
                """,
                (next_role, next_program, next_teacher_id, next_email, next_active, user_id),
            )
        if teacher_id is not _UNSET or next_role != "resident":
            connection.execute("UPDATE users SET teacher_dataset = ? WHERE id = ?",
                               (teacher_dataset if next_role == "resident" else None, user_id))
    return get_user_by_id(user_id, path=path)


# ==============================================================================
# RELATIONAL 7-TABLE ERD + SYSTEM_METADATA PERSISTENCE (REUSED FROM deploy-database)
# ==============================================================================

def _clean_for_json(obj):
    if isinstance(obj, set):
        return sorted(list(obj))
    if isinstance(obj, dict):
        return {str(k): _clean_for_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean_for_json(v) for v in obj]
    return obj


metadata = MetaData()

coordinators_table = Table(
    "coordinators", metadata,
    Column("id", String(36), primary_key=True),
    Column("full_name", String(255), nullable=False),
    Column("email", String(255), nullable=False, unique=True),
    Column("phone", String(50), nullable=True),
    Column("program_code", String(50), nullable=True),
)

lecturers_table = Table(
    "lecturers", metadata,
    Column("id", String(36), primary_key=True),
    Column("lecturer_code", String(50), nullable=False, unique=True),
    Column("full_name", String(255), nullable=False),
    Column("email", String(255), nullable=True),
    Column("lecturer_type", String(20), nullable=False, default="RESIDENT"),
    Column("coordinator_id", String(36), ForeignKey("coordinators.id", ondelete="SET NULL"), nullable=True),
)

lecturer_availabilities_table = Table(
    "lecturer_availabilities", metadata,
    Column("id", String(36), primary_key=True),
    Column("lecturer_id", String(36), ForeignKey("lecturers.id", ondelete="CASCADE"), nullable=False),
    Column("day_of_week", SmallInteger, nullable=False),
    Column("shift", String(50), nullable=True),
    Column("available_periods", JSON, nullable=True),
    Column("notes", Text, nullable=True),
)

courses_table = Table(
    "courses", metadata,
    Column("id", String(36), primary_key=True),
    Column("course_code", String(50), nullable=False, unique=True),
    Column("course_name", String(255), nullable=False),
    Column("credits", Integer, nullable=False, default=3),
    Column("theory_periods", Integer, nullable=False, default=30),
    Column("practice_periods", Integer, nullable=False, default=15),
    Column("program", String(50), nullable=True),
)

classes_table = Table(
    "classes", metadata,
    Column("id", String(36), primary_key=True),
    Column("class_code", String(100), nullable=False, unique=True),
    Column("course_id", String(36), ForeignKey("courses.id", ondelete="CASCADE"), nullable=False),
    Column("lecturer_id", String(36), ForeignKey("lecturers.id", ondelete="SET NULL"), nullable=True),
    Column("cohort", String(50), nullable=True),
    Column("semester", String(50), nullable=True),
    Column("expected_students", Integer, nullable=False, default=40),
    Column("status", String(50), nullable=False, default="unassigned"),
)

rooms_table = Table(
    "rooms", metadata,
    Column("id", String(36), primary_key=True),
    Column("room_code", String(50), nullable=False, unique=True),
    Column("building", String(100), nullable=True),
    Column("capacity", Integer, nullable=False, default=50),
    Column("room_type", String(50), nullable=False, default="LT"),
)

schedules_table = Table(
    "schedules", metadata,
    Column("id", String(36), primary_key=True),
    Column("class_id", String(36), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False),
    Column("lecturer_id", String(36), ForeignKey("lecturers.id", ondelete="SET NULL"), nullable=True),
    Column("room_id", String(36), ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True),
    Column("day_of_week", SmallInteger, nullable=False),
    Column("start_period", SmallInteger, nullable=False),
    Column("end_period", SmallInteger, nullable=False),
    Column("scheduling_phase", String(50), nullable=True),
    Column("is_locked", Boolean, nullable=False, default=False),
)

metadata_table = Table(
    "system_metadata", metadata,
    Column("key", String(100), primary_key=True),
    Column("value", JSON, nullable=True),
)

_ENGINES_BY_URL = {}


def _resolve_sqlalchemy_url(path=None):
    is_testing = has_app_context() and bool(current_app.config.get("TESTING"))
    if path is None and not is_testing:
        db_url = os.environ.get("DATABASE_URL")
        db_host = os.environ.get("DB_HOST")
        if not db_url and db_host:
            db_port = os.environ.get("DB_PORT", "3306")
            db_user = os.environ.get("DB_USER", "root")
            db_password = os.environ.get("DB_PASSWORD", "")
            db_name = os.environ.get("DB_NAME", "vju_calendar")
            db_url = f"mysql+pymysql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}?charset=utf8mb4"
        if db_url:
            return db_url

    db_path = Path(path) if path is not None else get_database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{db_path.resolve().as_posix()}"


def get_engine(path=None):
    url = _resolve_sqlalchemy_url(path=path)
    if url in _ENGINES_BY_URL:
        return _ENGINES_BY_URL[url]

    engine = None
    if url.startswith("mysql"):
        try:
            u = make_url(url)
            root_url = u.set(database="")
            temp_engine = create_engine(root_url)
            with temp_engine.connect() as conn:
                conn.execute(
                    text(
                        f"CREATE DATABASE IF NOT EXISTS `{u.database}` "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                    )
                )
            temp_engine.dispose()

            candidate = create_engine(url, pool_pre_ping=True, pool_recycle=3600)
            with candidate.connect() as conn:
                conn.execute(text("SELECT 1"))
            engine = candidate
            logger.info("Kết nối thành công tới MySQL Database: %s tại %s", u.database, u.host)
        except Exception as exc:
            logger.warning("Không thể kết nối MySQL (%s). Chuyển sang SQLite.", exc)
            db_path = Path(path) if path is not None else get_database_path()
            db_path.parent.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{db_path.resolve().as_posix()}"
            if url in _ENGINES_BY_URL:
                return _ENGINES_BY_URL[url]

    if engine is None:
        if url.startswith("sqlite"):
            engine = create_engine(
                url,
                connect_args={"check_same_thread": False},
                poolclass=NullPool,
            )
        else:
            engine = create_engine(url)

    metadata.create_all(engine)
    versions.migrate(engine)
    _migrate_schedule_locks(engine)
    engine.schedule_base = versions.current(engine)
    _ENGINES_BY_URL[url] = engine
    return engine


def _migrate_schedule_locks(engine):
    """v2 repairs the SQL mirror only. The authoritative timetable is unchanged."""
    with engine.begin() as conn:
        upgraded = conn.execute(versions.head.update().where(
            versions.head.c.id == 1, versions.head.c.schemaVersion == 1
        ).values(schemaVersion=2))
        if not upgraded.rowcount:
            return
        data = conn.scalar(select(metadata_table.c.value).where(metadata_table.c.key == "raw_state"))
        rows = schedules_table.c
        for sid, section in ((data or {}).get("sections") or {}).items():
            if not section.get("chot") or section.get("time_assumed"):
                continue
            # Do not infer a match from section number alone after imports.
            schedule_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"schedule_{sid}"))
            conn.execute(schedules_table.update().where(
                rows.id == schedule_id, rows.is_locked.is_(False),
                rows.day_of_week == section.get("day"),
                rows.start_period == section.get("period_start"),
                rows.end_period == section.get("period_end"),
            ).values(is_locked=True))


def get_db_info(path=None):
    engine = get_engine(path=path)
    return {"type": engine.dialect.name, "engine": str(engine.url)}


def _unique_code(base_code, fallback_suffix, used):
    code = str(base_code or "").strip() or str(fallback_suffix)
    if code not in used:
        used.add(code)
        return code
    candidate = f"{code}_{fallback_suffix}"
    n = 1
    while candidate in used:
        candidate = f"{code}_{fallback_suffix}_{n}"
        n += 1
    used.add(candidate)
    return candidate


def _advance_schedule(engine, conn):
    active = has_request_context()
    base = getattr(g, "schedule_base", engine.schedule_base) if active else engine.schedule_base
    replace = active and (request.endpoint == "manual.api_manual_init" or
                          (request.endpoint == "import_excel.api_manual_import_commit" and
                           request.get_json().get("mode") == "replace"))
    new = versions.advance(conn, base, replace)
    if active and g.get("publishing"):
        versions.record_publication(conn, new, g.applying)
        versions.transition(conn, g.applying, "publish", g.current_user["id"], g.applying["sharedWith"])
    elif active and g.get("applying"):
        versions.change(conn, g.applying, status="applied", appliedBy=g.current_user["id"],
                        appliedAt=versions.now())
    return new


def save_data_to_db(data, extra=None, co_huu=None, path=None, *, metadata=None):
    """Đồng bộ toàn bộ dữ liệu học phần, giảng viên và lịch học vào 7 bảng ERD + metadata."""
    if not data or not isinstance(data, dict):
        return False

    engine = get_engine(path=path)
    teachers = data.get("teachers") or {}
    courses = data.get("courses") or {}
    sections = data.get("sections") or {}
    coord_names = data.get("coordinator_names") or {}
    teacher_windows = data.get("manual_teacher_windows") or {}
    slots_per_day = (data.get("params") or {}).get("slotsPerDay", 13)

    with engine.begin() as conn:
        new = _advance_schedule(engine, conn)
        conn.execute(delete(schedules_table))
        conn.execute(delete(classes_table))
        conn.execute(delete(lecturer_availabilities_table))
        conn.execute(delete(lecturers_table))
        conn.execute(delete(coordinators_table))
        conn.execute(delete(courses_table))
        conn.execute(delete(rooms_table))
        conn.execute(
            delete(metadata_table).where(
                metadata_table.c.key.in_(["raw_state", "extra", "co_huu"])
            )
        )

        # 1. coordinators
        coord_id_map = {}
        used_coord_emails = set()
        for cid, name in coord_names.items():
            u_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"coord_{cid}_{name}"))
            email = _unique_code(f"coord_{cid}@vju.ac.vn", f"c{cid}", used_coord_emails)
            conn.execute(insert(coordinators_table).values(
                id=u_id,
                full_name=str(name),
                email=email,
                phone=None,
                program_code=str(cid),
            ))
            coord_id_map[str(cid)] = u_id
            coord_id_map[str(name)] = u_id

        # 2. lecturers
        teacher_id_to_uuid = {}
        used_lec_codes = set()
        for tid, t in teachers.items():
            u_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"lecturer_{tid}"))
            teacher_id_to_uuid[tid] = u_id
            c_name = t.get("coordinator")
            c_id = coord_id_map.get(str(c_name)) if c_name else None
            lec_code = _unique_code(t.get("code") or f"GV_{tid}", f"GV_{tid}", used_lec_codes)
            conn.execute(insert(lecturers_table).values(
                id=u_id,
                lecturer_code=lec_code[:50],
                full_name=str(t.get("name") or f"Giảng viên #{tid}")[:255],
                email=t.get("email"),
                lecturer_type="RESIDENT" if t.get("type") == "RESIDENT" else "GUEST",
                coordinator_id=c_id,
            ))

        # 3. lecturer_availabilities
        for tid, slots in teacher_windows.items():
            if tid not in teacher_id_to_uuid:
                continue
            lec_uuid = teacher_id_to_uuid[tid]
            by_day = {}
            for s in slots or []:
                d = int(s) // slots_per_day
                p = (int(s) % slots_per_day) + 1
                by_day.setdefault(d, []).append(p)
            for d, periods in by_day.items():
                conn.execute(insert(lecturer_availabilities_table).values(
                    id=str(uuid.uuid4()),
                    lecturer_id=lec_uuid,
                    day_of_week=int(d),
                    shift="Sáng" if min(periods) <= 5 else "Chiều",
                    available_periods=sorted(periods),
                    notes=None,
                ))

        # 4. courses
        course_id_to_uuid = {}
        used_course_codes = set()
        for cid, c in courses.items():
            u_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"course_{cid}"))
            course_id_to_uuid[cid] = u_id
            c_code = _unique_code(c.get("code") or f"HP_{cid}", f"HP_{cid}", used_course_codes)
            conn.execute(insert(courses_table).values(
                id=u_id,
                course_code=c_code[:50],
                course_name=str(c.get("name") or f"Môn học #{cid}")[:255],
                credits=int(c.get("credits") or 3),
                theory_periods=int(c.get("theory_periods") or 30),
                practice_periods=int(c.get("practice_periods") or 15),
                program=c.get("program"),
            ))

        # 5. rooms
        room_uuid_map = {}
        lt_cap = (data.get("params") or {}).get("ltPool", 60)
        lab_cap = (data.get("params") or {}).get("labPool", 40)
        for r_code, r_type in [("LT-POOL-01", "LT"), ("LAB-POOL-01", "LAB")]:
            r_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"room_{r_code}"))
            room_uuid_map[r_type] = r_uuid
            conn.execute(insert(rooms_table).values(
                id=r_uuid,
                room_code=r_code,
                building="VJU Campus",
                capacity=int(lt_cap if r_type == "LT" else lab_cap),
                room_type=r_type,
            ))

        # 6 & 7. classes and schedules
        used_class_codes = set()
        synthetic_courses_by_code = {}
        for sid, s in sections.items():
            u_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"class_{sid}"))
            c_uuid = course_id_to_uuid.get(s.get("course_id"))
            if c_uuid is None:
                syn_key = str(s.get("course_code") or s.get("course_name") or f"SYN_{sid}")
                c_uuid = synthetic_courses_by_code.get(syn_key)
                if c_uuid is None:
                    c_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"syn_course_{syn_key}_{sid}"))
                    syn_code = _unique_code(s.get("course_code") or f"HP_S{sid}", f"S{sid}", used_course_codes)
                    conn.execute(insert(courses_table).values(
                        id=c_uuid,
                        course_code=syn_code[:50],
                        course_name=str(s.get("course_name") or syn_code)[:255],
                        credits=int(s.get("credits") or 3),
                        theory_periods=30,
                        practice_periods=15,
                        program=s.get("program"),
                    ))
                    synthetic_courses_by_code[syn_key] = c_uuid

            l_uuid = teacher_id_to_uuid.get(s.get("teacher_id"))
            cls_code = _unique_code(s.get("class_code") or f"LOP_{sid}", f"LOP_{sid}", used_class_codes)
            conn.execute(insert(classes_table).values(
                id=u_id,
                class_code=cls_code[:100],
                course_id=c_uuid,
                lecturer_id=l_uuid,
                cohort=str(s.get("cohort") or "")[:50],
                semester=str(s.get("semester") or "HK1 2026-2027")[:50],
                expected_students=int(s.get("expected_students") or s.get("size") or 40),
                status=str(s.get("schedule_status") or ("fixed" if not s.get("time_assumed") else "unassigned"))[:50],
            ))

            day = s.get("day")
            start = s.get("period_start")
            end = s.get("period_end")
            if day is None and not s.get("time_assumed") and s.get("original_slot") is not None:
                day, p0 = divmod(int(s["original_slot"]), slots_per_day)
                start = p0 + 1
                end = start + int(s.get("duration") or 2) - 1
            if day is not None and start is not None and end is not None:
                r_type = "LAB" if str(s.get("room_type") or "").upper() == "LAB" else "LT"
                r_uuid = room_uuid_map.get(r_type)
                conn.execute(insert(schedules_table).values(
                    id=str(uuid.uuid5(uuid.NAMESPACE_DNS, f"schedule_{sid}")),
                    class_id=u_id,
                    lecturer_id=l_uuid,
                    room_id=r_uuid,
                    day_of_week=int(day),
                    start_period=int(start),
                    end_period=int(end),
                    scheduling_phase="GUEST" if teachers.get(s.get("teacher_id"), {}).get("type") == "GUEST" else "RESIDENT",
                    is_locked=bool(s.get("chot")),
                ))

        conn.execute(insert(metadata_table).values(key="extra", value=_clean_for_json(extra)))
        conn.execute(insert(metadata_table).values(key="co_huu", value=_clean_for_json(co_huu)))
        conn.execute(insert(metadata_table).values(key="raw_state", value=_clean_for_json(data)))
        for key, value in (metadata or {}).items():
            conn.execute(delete(metadata_table).where(metadata_table.c.key == key))
            conn.execute(insert(metadata_table).values(key=key, value=_clean_for_json(value)))

    engine.schedule_base = new
    return True


def load_data_from_db(path=None):
    """Tải dữ liệu trạng thái từ Database lên cấu trúc STATE['data']."""
    engine = get_engine(path=path)
    try:
        with engine.connect() as conn:
            res = conn.execute(select(metadata_table).where(metadata_table.c.key == "raw_state")).fetchone()
            if res and res[1] is not None:
                extra_res = conn.execute(select(metadata_table).where(metadata_table.c.key == "extra")).fetchone()
                co_huu_res = conn.execute(select(metadata_table).where(metadata_table.c.key == "co_huu")).fetchone()
                return {
                    "data": res[1],
                    "extra": extra_res[1] if extra_res else None,
                    "co_huu": co_huu_res[1] if co_huu_res else None,
                }
    except Exception as exc:
        logger.warning("Lỗi khi nạp dữ liệu từ Database: %s", exc)
    return None


def save_meta_json(key, value, path=None):
    engine = get_engine(path=path)
    with engine.begin() as conn:
        new = _advance_schedule(engine, conn)
        conn.execute(delete(metadata_table).where(metadata_table.c.key == key))
        conn.execute(insert(metadata_table).values(key=key, value=_clean_for_json(value)))
    engine.schedule_base = new
    return True


def load_meta_json(key, path=None):
    engine = get_engine(path=path)
    try:
        with engine.connect() as conn:
            res = conn.execute(select(metadata_table).where(metadata_table.c.key == key)).fetchone()
            if res and res[1] is not None:
                return res[1]
    except Exception as exc:
        logger.warning("Lỗi khi đọc metadata '%s' từ Database: %s", key, exc)
    return None


def clear_runtime_state_in_db(path=None):
    engine = get_engine(path=path)
    with engine.begin() as conn:
        new = _advance_schedule(engine, conn)
        conn.execute(delete(schedules_table))
        conn.execute(delete(classes_table))
        conn.execute(delete(lecturer_availabilities_table))
        conn.execute(delete(lecturers_table))
        conn.execute(delete(coordinators_table))
        conn.execute(delete(courses_table))
        conn.execute(delete(rooms_table))
        conn.execute(
            delete(metadata_table).where(
                metadata_table.c.key.in_(["raw_state", "extra", "co_huu", "moc_hoan_tac"])
            )
        )
    engine.schedule_base = new
