# -*- coding: utf-8 -*-
"""Xác thực phiên, CSRF và kiểm tra quyền cho toàn bộ API."""

import hmac

from flask import g, jsonify, request, session

from api.auth import _session_user
from domain.roles import has_capability
from domain.teachers import gv_thuoc_ctdt
from state import STATE

PUBLIC_ENDPOINTS = frozenset({"auth.login", "auth.current_session"})

_ENDPOINT_CAPABILITIES = {
    "plans.submit": "submit_plan",
    "plans.approve": "review_plan",
    "plans.send_back": "review_plan",
    "plans.publish": "publish_plan",
    "plans.history": "schedule",
    "plans.detail": "schedule",
    "plans.clone": "schedule",
    "plans.share": "schedule",
    "plans.apply": "manage_data",
    "solve.api_schedule_readiness": "schedule",
    "solve.api_solve_guest": "schedule",
    "solve.api_solve_resident": "schedule",
    "solve.api_solve_automatic": "schedule",
    "solve.api_discard_replacement": "schedule",
    "schedule.api_move_lesson": "schedule",
    "schedule.api_clear_override": "schedule",
    "schedule.api_save_schedule": "manage_data",
    "schedule.api_hoan_tac": "manage_data",
    "manual_teacher.api_manual_add_teacher": "manage_guests",
    "manual_teacher.api_manual_generate_all_availability": "manage_availability",
    "lecturers.api_manual_lecturers_preview": "manage_lecturers",
    "lecturers.api_manual_lecturers_commit": "manage_lecturers",
    "lecturers.api_manual_lecturers_clear": "manage_lecturers",
    "import_excel.api_manual_import_preview": "manage_data",
    "import_excel.api_manual_import_issues_xlsx": "manage_data",
    "import_excel.api_manual_import_commit": "manage_data",
    "template.api_template_import_preview": "manage_data",
    "manual.api_manual_init": "manage_data",
    "manual.api_manual_clear_times": "manage_data",
    "manual_course.api_manual_add_course": "manage_data",
    "manual_course.api_manual_update_course": "manage_data",
    "manual_section.api_manual_add_section": "manage_data",
    "manual_section.api_manual_update_section": "manage_data",
    "manual_section.api_manual_delete_section": "manage_data",
    "manual_section.api_assign_unassigned": "manage_data",
    "manual_section.api_auto_schedule_times": "manage_data",
    "manual_section.api_section_conflicts": "manage_data",
    "manual_section.api_auto_repair_preview": "manage_data",
    "manual_section.api_auto_repair_confirm": "manage_data",
    "manual_section.api_auto_repair_discard": "manage_data",
    "chot.api_manual_chot_section": "manage_data",
    "chot.api_manual_bo_chot_section": "manage_data",
    "chot.api_manual_relock_move_section": "manage_data",
    "hoc_chung.api_hoc_chung_tao": "manage_data",
    "hoc_chung.api_hoc_chung_xoa": "manage_data",
    "bo_qua.api_bo_qua": "manage_data",
    "config_api.api_update_config": "manage_config",
    "config_api.api_reset_config": "manage_config",
    "users_api.api_list_users": "manage_users",
    "users_api.api_create_user": "manage_users",
    "users_api.api_update_user": "manage_users",
}

_READ_ONLY_POST_ENDPOINTS = frozenset({
    "export.api_manual_export_loc",
    "export.api_manual_export_luoi",
    "template.api_template_export",
    "template.api_template_parse",
})

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _error(message, status):
    return jsonify({"error": message}), status


def _trong_ctdt(user, teacher_id):
    """GDCT/DPCT da gan CTDT chi duoc dong vao GV thinh giang thuoc CTDT do (hoac
    GV dung chung chua thuoc CTDT nao) - TC-S2-BS-15/22."""
    data = STATE.get("data") or {}
    return gv_thuoc_ctdt(data, teacher_id, user.get("program"))


def _authorized_teacher_update(user, endpoint):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return False

    if endpoint == "manual_teacher.api_manual_add_teacher":
        if user["role"] in ("gdct", "dpct"):
            # CTDT cua GV moi do he thong tu gan theo tai khoan, khong nhan tu body.
            return body.get("teacherType") == "GUEST" and "programs" not in body
        return has_capability(user["role"], "manage_guests")

    teacher_id = request.view_args.get("teacher_id")
    teacher = (STATE.get("data") or {}).get("teachers", {}).get(teacher_id)
    if teacher is None:
        return True

    if user["role"] == "resident":
        return (
            teacher_id == user.get("teacherId")
            and set(body) - {"version"} == {"availability"}
        )
    if user["role"] in ("gdct", "dpct"):
        return (
            teacher.get("type") == "GUEST"
            and body.get("teacherType", "GUEST") == "GUEST"
            and "programs" not in body
            and _trong_ctdt(user, teacher_id)
        )
    return has_capability(user["role"], "manage_guests")


def _authorized_teacher_availability(user, endpoint):
    if endpoint == "manual_teacher.api_manual_generate_all_availability":
        return has_capability(user["role"], "manage_availability")

    teacher_id = request.view_args.get("teacher_id")
    teacher = (STATE.get("data") or {}).get("teachers", {}).get(teacher_id)
    if teacher is None:
        return True
    if user["role"] == "resident":
        return (
            teacher_id == user.get("teacherId")
            and has_capability(user["role"], "declare_own_availability")
        )
    if user["role"] in ("gdct", "dpct"):
        return teacher.get("type") == "GUEST" and _trong_ctdt(user, teacher_id)
    return has_capability(user["role"], "manage_guests")


def _program_scope_error(user, endpoint):
    if user["role"] != "gdct":
        return None
    program = user.get("program")
    if not program:
        return _error("Tài khoản GĐCT chưa được gán chương trình đào tạo.", 403)

    if endpoint in ("solve.api_schedule_readiness", "solve.api_solve_guest", "solve.api_solve_resident", "solve.api_solve_automatic"):
        from flask import g

        body = request.get_json(silent=True)
        if body is None:
            body = {}
        if not isinstance(body, dict):
            return _error("Nội dung yêu cầu không hợp lệ.", 400)
        requested = body.get("phamVi")
        if isinstance(requested, dict):
            requested_programs = requested.get("programs") or []
            if not isinstance(requested_programs, list):
                return _error("Phạm vi không hợp lệ.", 400)
            if any(name != program for name in requested_programs):
                return _error("Bạn chỉ được xếp lịch cho chương trình được phân công.", 403)
            g.program_scope = {
                "programs": [program],
                "cohorts": requested.get("cohorts") or [],
            }
        else:
            g.program_scope = {"programs": [program], "cohorts": []}
        g.program_scope["programOnly"] = True
        return None

    if endpoint in ("schedule.api_move_lesson", "schedule.api_clear_override"):
        body = request.get_json(silent=True)
        if body is None:
            body = {}
        if not isinstance(body, dict):
            return _error("Nội dung yêu cầu không hợp lệ.", 400)
        try:
            section_id = int(body.get("sectionId"))
        except (TypeError, ValueError):
            return None
        data = STATE.get("data")
        if data is None:
            return None
        section = data["sections"].get(section_id)
        if section is None:
            return None
        from domain.pham_vi import lop_thuoc

        if not lop_thuoc(data, section, {"programs": [program], "cohorts": []}):
            return _error("Bạn chỉ được sửa lịch của chương trình được phân công.", 403)
    return None


def protect_api_request():
    if not request.path.startswith("/api/"):
        return None

    endpoint = request.endpoint
    if endpoint in PUBLIC_ENDPOINTS:
        return None

    user = _session_user()
    if user is None or not user.get("role"):
        return _error("Vui lòng đăng nhập để tiếp tục.", 401)

    if request.method not in _SAFE_METHODS:
        expected = session.get("csrf_token")
        supplied = request.headers.get("X-CSRF-Token", "")
        if not isinstance(expected, str) or not supplied or not hmac.compare_digest(expected, supplied):
            return _error("Phiên bảo mật không hợp lệ. Hãy tải lại trang và thử lại.", 403)

    g.current_user = user
    if endpoint == "auth.logout":
        return None

    if request.method in _SAFE_METHODS:
        capability = _ENDPOINT_CAPABILITIES.get(endpoint, "read")
    elif endpoint in _READ_ONLY_POST_ENDPOINTS:
        capability = "read"
    elif endpoint == "manual_teacher.api_manual_update_teacher":
        if not _authorized_teacher_update(user, endpoint):
            return _error("Bạn không có quyền cập nhật hồ sơ giảng viên này.", 403)
        return _program_scope_error(user, endpoint)
    elif endpoint in (
        "manual_teacher.api_manual_generate_availability",
        "manual_teacher.api_manual_generate_all_availability",
    ):
        if not _authorized_teacher_availability(user, endpoint):
            return _error("Bạn không có quyền khai giờ rảnh cho giảng viên này.", 403)
        return _program_scope_error(user, endpoint)
    else:
        capability = _ENDPOINT_CAPABILITIES.get(endpoint)
        if capability is None:
            return _error("API này chưa được cấp quyền cho vai trò hiện tại.", 403)

    if not has_capability(user["role"], capability):
        return _error("Bạn không có quyền thực hiện thao tác này.", 403)
    if endpoint == "manual_teacher.api_manual_add_teacher":
        if not _authorized_teacher_update(user, endpoint):
            return _error("Vai trò này chỉ được tạo hồ sơ giảng viên thỉnh giảng.", 403)
    return _program_scope_error(user, endpoint)
