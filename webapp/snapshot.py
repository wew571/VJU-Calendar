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

from database import load_data_from_db, save_data_to_db
from domain.luoi import dat_lich_ban_dau
from state import STATE

logger = logging.getLogger(__name__)

SNAPSHOT_PATH = os.environ.get(
    "SNAPSHOT_PATH",
    os.path.join(os.path.dirname(__file__), "manual_state_snapshot.json"),
)

# Cac dict dung INT lam key - JSON bien key thanh string nen phai chuyen lai khi
# nap. domain/hoan_tac.py dung lai hang nay (no chup cung mot cau truc `data`).
KHOA_INT = ("teachers", "sections", "submissions", "courses", "program_faculty",
             "coordinator_names", "program_names_reverse", "manual_teacher_windows")


def save_snapshot(raise_on_error=False):
    """Ghi STATE['data']/['extra']/['co_huu'] vao Database (va JSON neu bat VJU_JSON_BACKUP=true)."""
    if STATE["data"] is None:
        return False

    saved = False
    try:
        saved = save_data_to_db(STATE["data"], STATE.get("extra"), STATE.get("co_huu"))
    except Exception as exc:
        logger.warning("Lỗi khi lưu dữ liệu vào Database: %s", exc)
        if raise_on_error:
            raise

    if os.environ.get("VJU_JSON_BACKUP", "").lower() == "true":
        snapshot = {
            **STATE["data"],
            "forced_conflict_teacher_ids": sorted(STATE["data"].get("forced_conflict_teacher_ids") or []),
        }
        temp_path = f"{SNAPSHOT_PATH}.tmp"
        try:
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(
                    {"data": snapshot, "extra": STATE.get("extra"), "coHuu": STATE.get("co_huu")},
                    f,
                    ensure_ascii=False,
                )
            os.replace(temp_path, SNAPSHOT_PATH)
        except OSError as exc:
            try:
                os.remove(temp_path)
            except OSError:
                pass
            logger.warning("Không thể ghi bản sao JSON: %s", exc)
            if raise_on_error and not saved:
                raise

    return saved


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

    if not os.path.exists(SNAPSHOT_PATH):
        return
    try:
        with open(SNAPSHOT_PATH, encoding="utf-8") as f:
            snap = json.load(f)
    except (OSError, json.JSONDecodeError):
        return

    data = snap.get("data")
    if data:
        _khoi_phuc_data(data, snap.get("extra"), snap.get("coHuu"))
        try:
            save_data_to_db(STATE["data"], STATE.get("extra"), STATE.get("co_huu"))
        except Exception:
            pass
