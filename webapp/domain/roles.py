# -*- coding: utf-8 -*-
"""Vai trò và quyền nghiệp vụ được backend dùng để phân quyền API."""

ROLE_CAPABILITIES = {
    "gdct": frozenset({"read", "schedule", "manage_guests", "submit_plan"}),
    "dpct": frozenset({"read", "manage_guests"}),
    "assistant": frozenset({
        "read", "schedule", "manage_guests", "manage_data", "manage_lecturers",
        "manage_availability", "manage_users", "manage_config", "review_plan", "publish_plan",
    }),
    "resident": frozenset({"read", "declare_own_availability"}),
    "viewer": frozenset({"read"}),
}

ROLE_LABELS = {
    "gdct": "Giám đốc CT",
    "dpct": "Điều phối CT",
    "assistant": "Trợ lý khoa",
    "resident": "Giảng viên cơ hữu",
    "viewer": "Xem thôi",
}


def is_role(role):
    return isinstance(role, str) and role in ROLE_CAPABILITIES


def has_capability(role, capability):
    return is_role(role) and capability in ROLE_CAPABILITIES[role]
