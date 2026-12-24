# -*- coding: utf-8 -*-
"""Đăng nhập phiên và xác thực tài khoản lưu trong SQLite."""

import secrets

from flask import Blueprint, jsonify, request, session

from database import authenticate_user, get_active_user, get_engine
from state import STATE
from domain.roles import ROLE_LABELS

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def current_teacher_id(teacher_id, dataset):
    if teacher_id is None or dataset != get_engine().schedule_base["datasetId"]:
        return None
    teacher = (STATE.get("data") or {}).get("teachers", {}).get(teacher_id)
    return teacher_id if teacher and teacher["type"] == "RESIDENT" else None


def _user_payload(account):
    return {
        "id": account["id"],
        "username": account["username"],
        "email": account.get("email"),
        "role": account["role"],
        "roleLabel": ROLE_LABELS[account["role"]],
        "program": account["program"],
        "teacherId": current_teacher_id(account["teacherId"], account.get("teacherDataset")),
    }


@bp.post("/login")
def login():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "Thiếu thông tin đăng nhập."}), 400
    username = body.get("username")
    password = body.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({"error": "Thiếu thông tin đăng nhập."}), 400

    account = authenticate_user(username, password)
    if account is None:
        return jsonify({"error": "Tên đăng nhập hoặc mật khẩu không đúng."}), 401

    session.clear()
    session["user"] = _user_payload(account)
    session["csrf_token"] = secrets.token_urlsafe(32)
    return jsonify({"user": session["user"], "csrfToken": session["csrf_token"]})


def _session_user():
    identity = session.get("user")
    if not isinstance(identity, dict):
        return None
    user_id = identity.get("id")
    if isinstance(user_id, bool) or not isinstance(user_id, int):
        session.clear()
        return None
    account = get_active_user(user_id)
    if account is None:
        session.clear()
        return None
    user = _user_payload(account)
    session["user"] = user
    return user


@bp.get("/session")
def current_session():
    user = _session_user()
    if user is None:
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
