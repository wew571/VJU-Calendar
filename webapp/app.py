# -*- coding: utf-8 -*-
"""Backend Flask cho cong cu xep thoi khoa bieu (thinh giang truoc / co huu sau, CP-SAT).

Chay:  py app.py   -> mo http://127.0.0.1:5055
       (giao dien lay tu ../frontend/dist - can `npm run build` truoc, xem api/frontend.py)

BAN DO MA NGUON - tim loi o dau:

    app.py            file nay: tao app, dang ky route, nap lai snapshot
    state.py          STATE toan cuc + hang so dung chung
    snapshot.py       luu/nap du lieu nhap tay xuong manual_state_snapshot.json

    api/              tang HTTP - moi file mot nhom viec cua giao vu
      frontend.py     phuc vu giao dien React da build
      common.py       chan "chua co du lieu" + khuon response dung chung
      data.py         doc bo du lieu dang co
      lecturers.py    danh sach GV co huu (nguon phan loai co huu/thinh giang)
      import_excel.py nap file Excel ke hoach giang day
      manual.py       nhap tay GV / hoc phan / lop
      solve.py        chay CP-SAT hai giai doan (ca khoa, hoac RIENG mot CTDT)
      schedule.py     keo-tha sua tay + luu thoi khoa bieu
      chot.py         chot / bo chot lich theo hoc phan
      export.py       xuat .xlsx

    domain/           quy tac NGHIEP VU - khong biet gi ve Flask (xem domain/__init__.py)

    scheduler_core.py mo hinh CP-SAT + cac ham doc thuoc tinh lop (khong doi)
    fate_import.py    doc file Excel ke hoach giang day -> cac dong da chuan hoa
    fate_audit.py     soi loi TRONG CHINH FILE Excel (ma lop trung, email trung...)
    fate_export.py    ghi ra file Excel
    fate_lecturers.py doc file danh sach giang vien co huu

    kiem_tra_pham_vi.py  do lai 3 bat bien cua "xep theo pham vi" tren du lieu
                         that (py kiem_tra_pham_vi.py --bo-chan FTH VJU2026 ...)
"""

from copy import deepcopy
import logging
import os
import secrets
from threading import RLock

from flask import Flask, g, jsonify, request

from api import register_blueprints
from api.authz import protect_api_request
from database import create_user, get_database_path, initialize_database, list_users
from domain import import_sessions, schedule_versions as versions
from database import get_engine
from domain.hoan_tac import nap_moc
from domain.system_config import load_persisted_config_on_startup
from snapshot import PersistenceError, load_snapshot
from state import STATE

app = Flask(__name__)
secret_key = os.environ.get("VJU_SECRET_KEY")
if secret_key is not None and len(secret_key) < 32:
    raise RuntimeError("VJU_SECRET_KEY phải có ít nhất 32 ký tự.")
app.secret_key = secret_key or secrets.token_urlsafe(32)
if secret_key is None:
    logging.warning("VJU_SECRET_KEY chưa đặt; phiên đăng nhập sẽ hết hiệu lực khi backend khởi động lại.")
cookie_secure = os.environ.get("VJU_COOKIE_SECURE", "false").lower()
if cookie_secure not in ("true", "false"):
    raise RuntimeError("VJU_COOKIE_SECURE chỉ nhận true hoặc false.")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=cookie_secure == "true",
    DATABASE_PATH=str(get_database_path()),
)
initialize_database(app.config["DATABASE_PATH"])
load_persisted_config_on_startup()
_bootstrap_user = os.environ.get("VJU_BOOTSTRAP_ADMIN_USER")
_bootstrap_pass = os.environ.get("VJU_BOOTSTRAP_ADMIN_PASSWORD")
if _bootstrap_user and _bootstrap_pass and not list_users(app.config["DATABASE_PATH"]):
    create_user(_bootstrap_user, _bootstrap_pass, "assistant", path=app.config["DATABASE_PATH"])
register_blueprints(app)
_state_lock = RLock()


@app.before_request
def lock_api_state():
    if request.path.startswith("/api/"):
        _state_lock.acquire()
        g.state_lock_held = True


@app.teardown_request
def unlock_api_state(error):
    if g.pop("state_lock_held", False):
        _state_lock.release()


app.before_request(protect_api_request)


@app.before_request
def bind_version():
    if not request.path.startswith("/api/") or request.path.startswith("/api/auth/"):
        return
    g.schedule_base = get_engine().schedule_base
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        for header, key in (("X-Dataset-Id", "datasetId"), ("X-Revision", "revision")):
            if header in request.headers and request.headers[header] != str(g.schedule_base[key]):
                raise versions.Stale()


@app.after_request
def include_version(response):
    if "schedule_base" in g:
        base = get_engine().schedule_base
        response.headers["X-Dataset-Id"] = base["datasetId"]
        response.headers["X-Revision"] = str(base["revision"])
    return response


@app.errorhandler(versions.Stale)
def stale_version(error):
    if "before_write" in g:
        STATE.clear()
        STATE.update(g.before_write)
    return jsonify(code="STALE_REVISION", error="Dữ liệu hoặc phương án đã đổi. Hãy tải lại."), 409


@app.before_request
def protect_replacement_preview():
    if request.endpoint == "solve.api_schedule_readiness":
        return None
    draft = STATE.get("teacher_replacement_draft")
    if not draft or not request.path.startswith("/api/") or request.path.startswith("/api/auth/"):
        return None
    if request.method in ("GET", "HEAD", "OPTIONS") and not request.path.startswith("/api/manual/export"):
        return None
    user = getattr(g, "current_user", {})
    can_resolve = user.get("role") == "assistant" or user.get("id") == draft["owner"]
    if can_resolve and request.endpoint in {
        "solve.api_solve_guest", "solve.api_solve_resident", "solve.api_solve_automatic", "solve.api_discard_replacement",
        "schedule.api_save_schedule", "schedule.api_hoan_tac",
    }:
        return None
    if draft.get("kind") == "automatic":
        return jsonify({"error": "Hãy lưu hoặc hủy phương án xếp lịch tự động trước khi sửa dữ liệu hoặc xuất lịch."}), 409
    return jsonify({"error": "Có đề xuất tự xử lý xung đột đang chờ lưu. Hãy lưu hoặc hủy đề xuất trước khi sửa dữ liệu hoặc xuất lịch."}), 409

@app.before_request
def prepare_manual_write():
    # All manual mutations run under _state_lock. Preserve the full graph,
    # including draft references, until the database confirms the write.
    if (request.path.startswith("/api/manual/") and request.method in {"POST", "PATCH", "DELETE", "PUT"}
            and not request.path.startswith("/api/manual/export") and not request.path.endswith("/preview")):
        g.before_write = deepcopy(STATE)


@app.after_request
def invalidate_old_previews(response):
    if (200 <= response.status_code < 300 and request.method in {"POST", "PATCH", "DELETE", "PUT"}
            and ("before_write" in g or request.blueprint in {"config_api", "schedule", "solve"})
            and request.endpoint != "solve.api_schedule_readiness" and not request.path.endswith("/preview")):
        import_sessions.invalidate()
    return response


@app.errorhandler(PersistenceError)
def persistence_failed(error):
    if "before_write" in g:
        STATE.clear()
        STATE.update(g.before_write)
    return jsonify(code="PERSIST_FAILED", error="Không thể ghi vào cơ sở dữ liệu. Hãy thử lại."), 500


load_snapshot()  # phuc hoi du lieu nhap tay lan chay truoc (neu co) ngay khi module nap
nap_moc()        # va diem quay ve cua nut "Huy thay doi" - xem domain/hoan_tac.py


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5055, debug=False)
