"""History only exposes schedule fields and explicit read grants."""
from flask import Blueprint, g, jsonify, request
from sqlalchemy import select

from api.common import loi
from api.plan_context import allowed, plan_operation, summary
from api.schedule import save_selected
from database import get_engine, get_active_user, list_users
from domain import schedule_versions as versions
from state import STATE

bp = Blueprint("plans", __name__)


@bp.get("/api/plans")
def history():
    uid = g.current_user["id"]
    table = versions.plans
    query = select(*(c for c in table.c if c.name != "payload")).where(
        (table.c.ownerId == uid) | (table.c.sharedWith == uid)).order_by(table.c.createdAt.desc())
    with get_engine().connect() as conn:
        rows = [summary(row) for row in conn.execute(query).mappings() if allowed(row)]
    assistants = [{"id": u["id"], "username": u["username"]} for u in list_users()
                  if u["role"] == "assistant" and u["is_active"] and u["id"] != uid]
    return jsonify(plans=rows, assistants=assistants, userId=uid, datasetId=g.schedule_base["datasetId"])


@bp.get("/api/plans/<plan_id>")
def detail(plan_id):
    plan = versions.get(get_engine(), plan_id)
    if not plan or not allowed(plan):
        return loi("Không có quyền xem phương án.", 403)
    payload = plan["payload"]
    results = payload["results"]
    lessons = [lesson for key in ("guestResult", "residentResult")
               for lesson in (results[key] or {}).get("lessons", [])]
    return jsonify(plan=summary(plan), lessons=lessons, slotsPerDay=payload["params"]["slotsPerDay"],
                   options=payload["options"], total=len(payload["sections"]))


def _owned(plan_id, restore=False):
    plan = versions.get(get_engine(), plan_id)
    if not plan or not allowed(plan) or plan["ownerId"] != g.current_user["id"]:
        return None
    if (request.headers.get("X-Plan-Version") != str(plan["version"])
            or plan["datasetId"] != g.schedule_base["datasetId"]
            or (not restore and summary(plan)["stale"])):
        raise versions.Stale()
    return plan


@bp.post("/api/plans/<plan_id>/clone")
def clone(plan_id):
    plan = _owned(plan_id, restore=True)
    if not plan:
        return loi("Chỉ chủ phương án được tạo bản sao.", 403)
    body = request.get_json(silent=True) or {}
    name = body.get("name") if isinstance(body, dict) else None
    if name is not None and (not isinstance(name, str) or not 1 <= len(name.strip()) <= 150):
        return loi("Tên phương án cần từ 1 đến 150 ký tự.")
    from domain.plan_validation import restore_payload
    try:
        payload = restore_payload(plan) if summary(plan)["stale"] else plan["payload"]
    except ValueError as error:
        return loi(str(error), 409)
    copy = versions.create(get_engine(), g.schedule_base, plan["ownerId"], g.current_user["username"],
                           plan["scope"], payload, name.strip() if name else None, plan_id)
    return jsonify(plan=summary(copy)), 201


@bp.post("/api/plans/<plan_id>/share")
def share(plan_id):
    plan = _owned(plan_id)
    if not plan:
        return loi("Chỉ chủ phương án được chia sẻ.", 403)
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or "assistantId" not in body:
        return loi("Chọn trợ lý khoa.")
    target = body["assistantId"]
    if target is not None:
        user = get_active_user(target) if type(target) is int else None
        if not user or user["role"] != "assistant" or target == plan["ownerId"]:
            return loi("Trợ lý không hợp lệ.")
    with get_engine().begin() as conn:
        versions.check(conn, g.schedule_base, revision=g.schedule_base["revision"])
        versions.change(conn, plan, sharedWith=target)
    return jsonify(plan=summary(dict(plan, sharedWith=target, version=plan["version"] + 1)))


@bp.post("/api/plans/<plan_id>/apply")
@plan_operation("apply")
def apply():
    return save_selected(STATE["data"])
