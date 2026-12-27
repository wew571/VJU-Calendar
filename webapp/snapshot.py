# -*- coding: utf-8 -*-
"""LUU / NAP LAI du lieu nhap tay qua Database (MySQL/SQLite) la nguon chinh.

Day la nguon du lieu CHINH cua he thong:
- Ghi truc tiep vao Database quan he (7 bang ERD + system_metadata qua database.py).
- Chi ghi file JSON snapshot du phong khi VJU_JSON_BACKUP=true.
- Khi khoi dong, uu tien nap tu Database; neu DB chua co du lieu nhung con file
  JSON cu thi tu dong nap mot lan de chuyen doi sang DB.
"""

import json
import logging
import os

from database import load_data_from_db, save_data_to_db, load_meta_json, save_meta_json
from domain.luoi import dat_lich_ban_dau
from state import STATE
from domain.schedule_versions import Stale

logger = logging.getLogger(__name__)

SNAPSHOT_PATH = os.environ.get(
    "SNAPSHOT_PATH",
    os.path.join(os.path.dirname(__file__), "manual_state_snapshot.json"),
)

# Cac dict dung INT lam key - JSON bien key thanh string nen phai chuyen lai khi
# nap. domain/hoan_tac.py dung lai hang nay (no chup cung mot cau truc `data`).
KHOA_INT = ("teachers", "sections", "submissions", "courses", "program_faculty",
             "coordinator_names", "program_names_reverse", "manual_teacher_windows")


class PersistenceError(RuntimeError):
    """The database did not confirm the write."""


def save_snapshot(raise_on_error=True, *, metadata=None):
    """DB is authoritative. A JSON backup failure cannot undo a committed write."""
    try:
        if STATE["data"] is None:
            # The faculty roster may be imported before the first timetable.
            saved = save_meta_json("co_huu", STATE.get("co_huu"))
        else:
            saved = save_data_to_db(STATE["data"], STATE.get("extra"), STATE.get("co_huu"),
                                    metadata=metadata)
        if not saved:
            raise PersistenceError("Database không xác nhận lưu dữ liệu.")
    except Stale:
        raise
    except Exception as exc:
        logger.error("Không thể lưu dữ liệu (%s)", type(exc).__name__)
        if raise_on_error:
            raise PersistenceError("Không thể lưu dữ liệu.") from exc
        return False

    if STATE["data"] is None:
        return True
    if os.environ.get("VJU_JSON_BACKUP", "").lower() == "true":
        _backup_json(SNAPSHOT_PATH, {"data": STATE["data"], "extra": STATE.get("extra"),
                                     "coHuu": STATE.get("co_huu")})
        if metadata and "moc_hoan_tac" in metadata:
            from domain.hoan_tac import MOC_PATH
            _backup_json(MOC_PATH, metadata["moc_hoan_tac"])
    return True


def _backup_json(path, value):
    temp_path = f"{path}.tmp"
    try:
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, default=_json_default)
        os.replace(temp_path, path)
    except (OSError, TypeError, ValueError) as exc:
        try:
            os.remove(temp_path)
        except OSError:
            pass
        logger.warning("Không thể ghi bản sao JSON: %s", exc)


def _json_default(value):
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(type(value).__name__)


def _khoi_phuc_data(data, extra, co_huu):
    if not data:
        return
    STATE["co_huu"] = co_huu
    for key in KHOA_INT:
        if isinstance(data.get(key), dict):
            data[key] = {int(k): v for k, v in data[key].items()}
    data["forced_conflict_teacher_ids"] = set(data.get("forced_conflict_teacher_ids") or [])
    STATE["data"] = data
    STATE["extra"] = extra
    dat_lich_ban_dau(data)


def load_snapshot():
    """Nap lai du lieu khi Flask khoi dong: Uu tien Database truoc, fallback sang JSON cu."""
    try:
        db_data = load_data_from_db()
        if db_data and db_data.get("data"):
            _khoi_phuc_data(db_data["data"], db_data.get("extra"), db_data.get("co_huu"))
            return
    except Exception as exc:
        logger.warning("Không thể nạp dữ liệu từ Database: %s", exc)

    STATE["co_huu"] = load_meta_json("co_huu")
    if not os.path.exists(SNAPSHOT_PATH):
        return
    try:
        with open(SNAPSHOT_PATH, encoding="utf-8") as f:
            snap = json.load(f)
    except (OSError, json.JSONDecodeError):
        return

    data = snap.get("data")
    if data:
        # A roster saved before the first timetable is newer than the legacy backup.
        roster = STATE["co_huu"] if STATE["co_huu"] is not None else snap.get("coHuu")
        _khoi_phuc_data(data, snap.get("extra"), roster)
        try:
            save_data_to_db(STATE["data"], STATE.get("extra"), STATE.get("co_huu"))
        except Exception:
            pass
