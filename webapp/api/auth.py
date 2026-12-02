# -*- coding: utf-8 -*-
"""Đăng nhập phiên và xác thực tài khoản cấu hình qua biến môi trường."""

import hmac
import os
import secrets

from flask import Blueprint, jsonify, request, session

from domain.roles import ROLE_LABELS, is_role

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _configured_account():
    username = os.environ.get("VJU_AUTH_USERNAME")
    password = os.environ.get("VJU_AUTH_PASSWORD")
    role = os.environ.get("VJU_AUTH_ROLE")
    if not username or not password or not role:
        return None, "Chưa cấu hình tài khoản đăng nhập."
    if len(password) < 12:
        return None, "Mật khẩu cấu hình phải có ít nhất 12 ký tự."
    if not is_role(role):
        return None, "Vai trò tài khoản cấu hình không hợp lệ."

    program = os.environ.get("VJU_AUTH_PROGRAM") or None
    teacher_id_raw = os.environ.get("VJU_AUTH_TEACHER_ID")
    try:
        teacher_id = int(teacher_id_raw) if teacher_id_raw else None
    except ValueError:
        return None, "Mã giảng viên cấu hình không hợp lệ."

    if role == "gdct" and not program:
        return None, "Tài khoản GĐCT phải được gán chương trình đào tạo."
    if role == "resident" and (teacher_id is None or teacher_id <= 0):
        return None, "Tài khoản giảng viên cơ hữu phải được gán mã giảng viên."
    return {
        "username": username,
        "password": password,
        "role": role,
        "program": program,
        "teacherId": teacher_id,
    }, None


def _user_payload(account):
    return {
        "username": account["username"],
        "role": account["role"],
        "roleLabel": ROLE_LABELS[account["role"]],
        "program": account["program"],
        "teacherId": account["teacherId"],
    }


@bp.post("/login")
def login():
    account, error = _configured_account()
    if error:
        status = 503 if error == "Chưa cấu hình tài khoản đăng nhập." else 500
        return jsonify({"error": error}), status

    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "Thiếu thông tin đăng nhập."}), 400
    username = body.get("username")
    password = body.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({"error": "Thiếu thông tin đăng nhập."}), 400

    username_matches = hmac.compare_digest(username, account["username"])
    password_matches = hmac.compare_digest(password, account["password"])
    if not (username_matches and password_matches):
        return jsonify({"error": "Tên đăng nhập hoặc mật khẩu không đúng."}), 401

    session.clear()
    session["user"] = _user_payload(account)
    session["csrf_token"] = secrets.token_urlsafe(32)
    return jsonify({"user": session["user"], "csrfToken": session["csrf_token"]})


@bp.get("/session")
def current_session():
    user = session.get("user")
    if not isinstance(user, dict):
        return jsonify({"authenticated": False})
    return jsonify({
        "authenticated": True,
        "user": user,
        "csrfToken": session.get("csrf_token"),
    })


@bp.post("/logout")
def logout():
    session.clear()
    return jsonify({"authenticated": False})
