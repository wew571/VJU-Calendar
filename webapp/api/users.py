# -*- coding: utf-8 -*-
"""API quản lý tài khoản VJU và phân quyền vai trò (dành cho Trợ lý khoa / quản trị)."""

import sqlite3

from flask import Blueprint, g, jsonify, request

from database import create_user, get_user_by_id, list_users, update_user
from api.auth import current_teacher_id
from domain.roles import ROLE_LABELS

bp = Blueprint("users_api", __name__, url_prefix="/api/users")


def _serialize_user(row):
    return {
        "id": row["id"],
        "username": row["username"],
        "email": row.get("email"),
        "role": row["role"],
        "roleLabel": ROLE_LABELS.get(row["role"], row["role"]),
        "program": row["program"],
        "teacherId": current_teacher_id(row["teacher_id"], row["teacher_dataset"]),
        "isActive": bool(row["is_active"]),
        "createdAt": row.get("created_at"),
    }


def _parse_teacher_id(raw):
    if raw is None or raw == "":
        return None
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        raise ValueError("Mã giảng viên không hợp lệ.")
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("Mã giảng viên phải là số nguyên.") from exc
    if current_teacher_id(value, g.schedule_base["datasetId"]) is None:
        raise ValueError("Chọn giảng viên cơ hữu thuộc bộ dữ liệu hiện tại.")
    return value


@bp.get("")
def api_list_users():
    return jsonify({
        "users": [_serialize_user(row) for row in list_users()],
        "roles": ROLE_LABELS,
    })


@bp.post("")
def api_create_user():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "Dữ liệu tạo tài khoản không hợp lệ."}), 400

    username = body.get("username")
    password = body.get("password")
    role = body.get("role")
    program = body.get("program")
    if isinstance(program, str) and not program.strip():
        program = None
    email = body.get("email")

    try:
        teacher_id = _parse_teacher_id(body.get("teacherId"))
        user_id = create_user(
            username,
            password,
            role,
            program=program,
            teacher_id=teacher_id,
            teacher_dataset=g.schedule_base["datasetId"] if teacher_id is not None else None,
            email=email,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except sqlite3.IntegrityError:
        return jsonify({"error": "Tên đăng nhập hoặc email VJU đã tồn tại."}), 409

    created = get_user_by_id(user_id)
    return jsonify({"user": _serialize_user(created)}), 201


@bp.patch("/<int:user_id>")
def api_update_user(user_id):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "Dữ liệu cập nhật tài khoản không hợp lệ."}), 400

    current_user = getattr(g, "current_user", None) or {}
    if user_id == current_user.get("id"):
        if body.get("isActive") is False:
            return jsonify({"error": "Không thể tự khóa tài khoản đang đăng nhập."}), 400
        if "role" in body and body.get("role") != current_user.get("role"):
            return jsonify({"error": "Không thể tự đổi vai trò tài khoản đang đăng nhập."}), 400

    kwargs = {}
    if "role" in body:
        kwargs["role"] = body.get("role")
    if "program" in body:
        p = body.get("program")
        kwargs["program"] = p.strip() if isinstance(p, str) and p.strip() else None
    if "email" in body:
        kwargs["email"] = body.get("email")
    if "isActive" in body:
        kwargs["is_active"] = body.get("isActive")
    if "password" in body and body.get("password"):
        kwargs["password"] = body.get("password")

    try:
        if "teacherId" in body:
            kwargs["teacher_id"] = _parse_teacher_id(body.get("teacherId"))
            kwargs["teacher_dataset"] = g.schedule_base["datasetId"]
        updated = update_user(user_id, **kwargs)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except sqlite3.IntegrityError:
        return jsonify({"error": "Email VJU này đã được gán cho tài khoản khác."}), 409

    if updated is None:
        return jsonify({"error": "Không tìm thấy tài khoản."}), 404
    return jsonify({"user": _serialize_user(updated)})
