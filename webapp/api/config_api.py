# -*- coding: utf-8 -*-
"""API đọc, cập nhật và khôi phục cấu hình tham số động của hệ thống."""

from flask import Blueprint, jsonify, request

from domain.system_config import (
    get_current_config,
    reset_system_config,
    update_system_config,
)

bp = Blueprint("config_api", __name__, url_prefix="/api/config")


@bp.get("")
def api_get_config():
    return jsonify({"config": get_current_config()})


@bp.put("")
def api_update_config():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "Nội dung cấu hình không hợp lệ."}), 400
    raw_config = body.get("config") if "config" in body else body
    try:
        updated = update_system_config(raw_config)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"config": updated})


@bp.post("/reset")
def api_reset_config():
    try:
        updated = reset_system_config()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"config": updated})
