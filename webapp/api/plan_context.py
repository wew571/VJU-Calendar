"""Select one durable plan per request. No active-plan pointer in the login cookie."""
from functools import wraps
from threading import RLock

from flask import g, jsonify, make_response, request

from api.common import loi
from database import get_engine
from domain import schedule_versions as versions, pham_vi as pv
from domain.hoc_chung import thanh_vien
from state import OFFICIAL, isolated_state

state_lock = RLock()
running = 0


def summary(plan, conn=None):
    base = g.schedule_base
    stale = (plan["datasetId"], plan["baseRevision"]) != (base["datasetId"], base["revision"])
    merge = False
    if stale and plan["status"] in ("submitted", "approved"):
        if conn is None:
            with get_engine().connect() as db:
                merge = versions.independent_publications(db, plan, base)
        else:
            merge = versions.independent_publications(conn, plan, base)
    return {k: v for k, v in plan.items() if k != "payload"} | {"stale": stale, "canMerge": merge}


def check_review_base(plan):
    info = summary(plan)
    if info["stale"] and not info["canMerge"]:
        raise versions.Stale()
    if "review_revision" in g and not (info["canMerge"] and
            plan["baseRevision"] <= g.review_revision < g.schedule_base["revision"]):
        raise versions.Stale()


def allowed(plan):
    user = g.current_user
    if user["role"] == "assistant":
        return user["id"] in (plan["ownerId"], plan.get("sharedWith"))
    return (user["role"] == "gdct" and user["id"] == plan["ownerId"]
            and (plan["scope"] or {}).get("programs") == [user["program"]])


def _run_solver(view):
    global running
    running += 1
    state_lock.release()
    try:
        return view()
    finally:
        state_lock.acquire()
        running -= 1


def _store(engine, plan, work, mode):
    user = g.current_user
    body = request.get_json(silent=True) or {}
    options = dict(plan["payload"]["options"]) if plan else {}
    if mode in ("guest", "automatic"):
        options = {"phase": mode, "testerMode": bool(body.get("testerMode"))}
    if mode == "resident":
        options.update({k: bool(body.get(k)) for k in (
            "autoReplaceTeachers", "strictResidentMerge", "autoRepairImportedConflicts",
            "importedRepairTestMode")})
    if mode == "discard":
        options = {"phase": "guest" if options.get("phase") == "guest" else "initial"}
    payload = versions.capture(work, options)
    scope = work["pham_vi"]
    if not plan:
        return versions.create(engine, g.schedule_base, user["id"], user["username"], scope, payload)
    with engine.begin() as conn:
        versions.check(conn, g.schedule_base, revision=g.schedule_base["revision"])
        versions.change(conn, plan, payload=versions.pack(payload), scope=scope)
    return dict(plan, version=plan["version"] + 1, scope=scope)


def _scope_error(work, scope, mode, body):
    data = work["data"]
    if not data:
        return
    inside = pv.sids_thuoc(data, scope)
    if not inside and g.current_user["role"] == "gdct" and mode in ("guest", "automatic"):
        return loi("Không có lớp riêng trong phạm vi. Lớp liên CTĐT do trợ lý xử lý.", 403)
    if mode == "edit":
        try:
            sid = int(body["sectionId"])
        except (KeyError, ValueError, TypeError):
            return loi("Thiếu mã buổi.")
        if sid in data["sections"] and scope and sid not in inside:
            return loi("Buổi ngoài phạm vi phương án.", 403)
        inside = set(thanh_vien(data, sid) or [sid])
    if g.current_user["role"] == "gdct":
        for sid in inside:
            section = data["sections"].get(sid)
            if section and (not pv.lop_thuoc(data, section, scope) or
                            pv._phan_cua_lop(data, section)[0] - {g.current_user["program"].lower()}):
                return loi("Lớp dùng chung ngoài quyền. Hãy liên hệ trợ lý khoa.", 403)


def plan_operation(mode):
    def decorate(view):
        @wraps(view)
        def run(**kwargs):
            engine = get_engine()
            key = kwargs.get("plan_id") or request.headers.get("X-Plan-Id")
            plan = versions.get(engine, key) if key else None
            user = g.current_user
            if key and (not plan or not allowed(plan)):
                return loi("Không có quyền mở phương án.", 403)
            if mode == "read" and plan:
                result = plan["payload"]["results"]
                return jsonify(guestResult=result["guestResult"], residentResult=result["residentResult"],
                               phamVi=plan["scope"], plan=summary(plan))
            if mode in ("read", "export") and not plan:
                return view()
            if plan:
                if mode == "apply" and (plan["scope"] or {}).get("programOnly"):
                    return loi("Phương án GĐCT cần được gửi duyệt và công bố.", 403)
                if mode == "publish":
                    if plan.get("sharedWith") != user["id"] or plan["ownerId"] == user["id"]:
                        return loi("Chỉ trợ lý được chỉ định được công bố.", 403)
                    check_review_base(plan)
                    g.publishing = True
                elif user["id"] != plan["ownerId"] and mode != "export":
                    return loi("Chỉ chủ phương án được sửa.", 403)
                expected = "approved" if mode == "publish" else "draft"
                if ((mode != "publish" and summary(plan)["stale"]) or plan["status"] != expected or
                        request.headers.get("X-Plan-Version") != str(plan["version"])):
                    raise versions.Stale()
            if mode == "resident" and (not plan or plan["payload"]["options"].get("phase") != "guest"):
                return loi("Cần chạy Giai đoạn 1 cho đúng phương án và phạm vi.")
            if mode == "discard" and not plan:
                return loi("Cần chọn phương án.", 409)
            if mode == "apply" and not plan:
                # The official grid can still be checkpointed without a draft.
                return view()

            with isolated_state() as work:
                if plan:
                    work.update(plan["payload"]["results"])
                elif user["role"] == "gdct":
                    work["pham_vi"] = {"programs": [user["program"]], "cohorts": [], "programOnly": True}
                else:
                    work["pham_vi"] = None
                body = request.get_json(silent=True) or {}
                if not isinstance(body, dict):
                    return loi("Nội dung yêu cầu không hợp lệ.")
                if mode == "edit" and not plan and user["role"] == "assistant":
                    work["pham_vi"] = pv.chuan_hoa(body.get("phamVi"))
                scope = work["pham_vi"]
                if mode in ("guest", "automatic", "resident"):
                    scope = g.get("program_scope", pv.chuan_hoa(body.get("phamVi")) if "phamVi" in body else scope)
                    if plan and scope != plan["scope"]:
                        return loi("Phạm vi xếp đã đổi. Hãy tạo phương án mới.")
                error = _scope_error(work, scope, mode, body)
                if error:
                    return error
                if mode in ("apply", "publish"):
                    g.applying = plan
                if mode == "export":
                    return view()
                if mode == "edit" and work["teacher_replacement_draft"]:
                    return loi("Hãy lưu hoặc hủy đề xuất trước khi sửa.", 409)
                solving = mode in ("guest", "resident", "automatic")
                response = make_response(_run_solver(view) if solving else view())
                if response.status_code != 200:
                    return response
                if mode == "discard":
                    work["pham_vi"] = plan["scope"]
                    response = jsonify({**response.get_json(), "phamVi": plan["scope"]})
                if mode in ("apply", "publish"):
                    OFFICIAL.update(work)
                    return response
                plan = _store(engine, plan, work, mode)
                return jsonify(**response.get_json(), plan=summary(plan))
        return run
    return decorate
