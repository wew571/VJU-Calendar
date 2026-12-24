"""History only exposes schedule fields and explicit read grants."""
from flask import Blueprint, g, jsonify, request
from sqlalchemy import select

from api.common import loi
from api.plan_context import allowed, check_review_base, plan_operation, summary
from api.schedule import save_selected
from database import get_engine, get_active_user, list_users
from domain import schedule_versions as versions
from state import STATE, isolated_state

bp = Blueprint("plans", __name__)


@bp.get("/api/plans")
def history():
    uid = g.current_user["id"]
    table = versions.plans
    query = select(*(c for c in table.c if c.name != "payload")).where(
        (table.c.ownerId == uid) | (table.c.sharedWith == uid)).order_by(table.c.createdAt.desc())
    with get_engine().connect() as conn:
        rows = [summary(row, conn) for row in conn.execute(query).mappings() if allowed(row)]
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
    return jsonify(plan=summary(plan), events=versions.timeline(get_engine(), plan_id),
                   lessons=lessons, slotsPerDay=payload["params"]["slotsPerDay"],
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
    if plan["status"] != "draft":
        raise versions.Stale()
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


def _active_director(plan):
    owner = get_active_user(plan["ownerId"])
    return (owner and owner["role"] == "gdct" and owner["program"]
            and (plan["scope"] or {}).get("programs") == [owner["program"]])


def _review(plan_id, action):
    engine = get_engine()
    plan = versions.get(engine, plan_id)
    actor = g.current_user["id"]
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return loi("Yêu cầu không hợp lệ.")
    if not plan or not allowed(plan):
        return loi("Không có quyền mở phương án.", 403)
    reason = None
    if action == "submit":
        reviewer = body.get("assistantId")
        target = get_active_user(reviewer) if type(reviewer) is int and 0 < reviewer < 2**63 else None
        if not target or target["role"] != "assistant" or reviewer == actor:
            return loi("Chọn một trợ lý khoa đang hoạt động.")
    else:
        reviewer = plan["sharedWith"]
        if actor != reviewer or actor == plan["ownerId"]:
            return loi("Chỉ trợ lý được chỉ định được xử lý phương án.", 403)
        if action == "return":
            reason = body.get("reason")
            if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
                return loi("Cần lý do trả lại từ 1 đến 500 ký tự.")
            reason = reason.strip()
    expected = "draft" if action == "submit" else "submitted"
    check_review_base(plan)
    if request.headers.get("X-Plan-Version") != str(plan["version"]) or plan["status"] != expected:
        raise versions.Stale()
    if action != "return":
        if not _active_director(plan):
            return loi("Phân công GĐCT đã đổi.", 403)
        # Use the same conflict, lock and scope checks as publication, without writing.
        with isolated_state() as work:
            work.update(plan["payload"]["results"])
            g.applying = plan
            g.review_only = True
            validation = save_selected(work["data"])
            if getattr(validation, "status_code", None) != 200:
                return validation
            g.pop("applying")
    with engine.begin() as conn:
        versions.check(conn, g.schedule_base, revision=g.schedule_base["revision"])
        updated = versions.transition(conn, plan, action, actor, reviewer, reason)
    return jsonify(plan=summary(updated))


@bp.post("/api/plans/<plan_id>/submit")
def submit(plan_id):
    return _review(plan_id, "submit")


@bp.post("/api/plans/<plan_id>/approve")
def approve(plan_id):
    return _review(plan_id, "approve")


@bp.post("/api/plans/<plan_id>/return")
def send_back(plan_id):
    return _review(plan_id, "return")


@bp.post("/api/plans/<plan_id>/publish")
@plan_operation("publish")
def publish():
    if not _active_director(g.applying):
        return loi("Phân công GĐCT đã đổi.", 403)
    return save_selected(STATE["data"])
