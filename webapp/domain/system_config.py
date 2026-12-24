# -*- coding: utf-8 -*-
"""Quản lý cấu hình tham số động của hệ thống và đồng bộ trực tiếp vào runtime + Database."""

import copy
import json
import logging
import os
from pathlib import Path

from flask import current_app, has_app_context

import app_config
import fate_import
import scheduler_core
import state
from database import load_meta_json, save_meta_json
from snapshot import PersistenceError, save_snapshot
from state import STATE

logger = logging.getLogger(__name__)

EXAMPLE_CONFIG_PATH = Path(__file__).resolve().parent.parent.parent / "config" / "backend-example.json"


def get_current_config():
    return copy.deepcopy(app_config.CONFIG)


def sync_dependent_globals():
    """Cập nhật tại chỗ các hằng số runtime dẫn xuất từ app_config.CONFIG."""
    cfg = app_config.CONFIG
    state.DAY_LABELS_VN[:] = cfg["calendar"]["dayLabels"]
    fate_import._DAY_LABELS_VN[:] = cfg["calendar"]["dayLabels"]
    fate_import.MAX_TIET = cfg["calendar"]["maxImportedPeriod"]

    scheduler_core.DAY_NAMES[:] = cfg["calendar"]["slotDayNames"]
    scheduler_core.MAX_DAY_INDEX.clear()
    scheduler_core.MAX_DAY_INDEX.update(cfg["teacherDayLimits"])
    scheduler_core.THU_TU_KHU_VUC[:] = cfg["campuses"]["priority"]
    scheduler_core.KHOI_CA_HOC.clear()
    scheduler_core.KHOI_CA_HOC.update({
        kv: tuple(tuple(khoi) for khoi in cac_khoi)
        for kv, cac_khoi in cfg["campuses"]["sessionBlocks"].items()
    })

    if isinstance(STATE.get("data"), dict) and isinstance(STATE["data"].get("params"), dict):
        STATE["data"]["params"].update({
            "numDays": cfg["calendar"]["numDays"],
            "slotsPerDay": cfg["calendar"]["slotsPerDay"],
            "duration": cfg["calendar"]["defaultDuration"],
            "ltPool": cfg["rooms"]["ltPool"],
            "labPool": cfg["rooms"]["labPool"],
        })


def _write_config_file(cfg):
    temp_path = app_config.CONFIG_PATH.with_suffix(".json.tmp")
    app_config.CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(temp_path, app_config.CONFIG_PATH)


def update_system_config(payload, persist_file=True):
    previous = get_current_config()
    try:
        applied = app_config.apply_config_in_place(payload)
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Thiếu hoặc sai cấu trúc cấu hình: {exc}") from exc

    sync_dependent_globals()
    try:
        if STATE.get("data") is not None:
            save_snapshot(metadata={"app_config": applied})
        elif not save_meta_json("app_config", applied):
            raise PersistenceError("Không thể lưu cấu hình.")
    except Exception as exc:
        app_config.apply_config_in_place(previous)
        sync_dependent_globals()
        from domain.schedule_versions import Stale
        if isinstance(exc, Stale):
            raise
        raise PersistenceError("Không thể lưu cấu hình.") from exc

    is_testing = has_app_context() and bool(current_app.config.get("TESTING"))
    should_write_file = (
        persist_file
        and not is_testing
        and os.environ.get("VJU_PERSIST_CONFIG_FILE", "true").lower() == "true"
    )
    if should_write_file:
        try:
            _write_config_file(applied)
        except OSError as exc:
            logger.warning("Không thể ghi config/backend.json (đã lưu vào DB): %s", exc)

    return applied


def reset_system_config(persist_file=True):
    default_cfg = None
    if EXAMPLE_CONFIG_PATH.is_file():
        try:
            with open(EXAMPLE_CONFIG_PATH, encoding="utf-8") as f:
                default_cfg = json.load(f)
        except (OSError, json.JSONDecodeError):
            default_cfg = None
    if default_cfg is None:
        default_cfg = copy.deepcopy(app_config.BASELINE_CONFIG)
    return update_system_config(default_cfg, persist_file=persist_file)


def load_persisted_config_on_startup():
    """Nạp cấu hình động đã lưu trong Database (nếu có) khi khởi động server."""
    try:
        saved = load_meta_json("app_config")
        if isinstance(saved, dict):
            app_config.apply_config_in_place(saved)
            sync_dependent_globals()
    except Exception as exc:
        logger.warning("Bỏ qua cấu hình lưu trong DB do không hợp lệ: %s", exc)
