# -*- coding: utf-8 -*-
"""LOP HOC PHAN nhap tay: them, sua, xoa."""

import copy
import datetime
import uuid
from time import monotonic

from flask import Blueprint, g, request

import scheduler_core as sc
from api.common import can_du_lieu, loi, tra_du_lieu
from domain.availability_plan import build_test_domains, finish_simulation
from domain.bo_qua import la_don_vi_dieu_phoi
from domain.chot import khoa_vi_da_chot
from domain.hoc_chung import don_nhom_hong, kiem_tra_sua_lop, thanh_vien
from domain.luoi import dong_bo_ket_qua, slot_dang_hien
from domain.pinning import ghim_theo_gio_form, lan_gio_sang_nhom
from domain.sections import don_ma_lop_sau_xoa, id_moi, kiem_tra_gioi_han_nhap_tay, validate_section_body
from domain.teacher_assignment import assign_unassigned
from domain.joint_schedule import plan_joint
from domain.response import schedule_summary
from domain.schedule_diagnostics import annotate_waiting, validate_proposal
from domain.auto_repair import dataset_fingerprint, plan_auto_repair_draft, summarize_conflicts
from domain.imported_conflict_repair import is_import_lock
from domain.time_auto_schedule import auto_schedule_times, is_section_slot_valid, _is_movable_auto, unscheduled_sections
from domain.time_rules import apply_section_time
from snapshot import PersistenceError, save_snapshot
from state import STATE

bp = Blueprint("manual_section", __name__)

_STATE_TX_KEYS = ("data", "guestResult", "residentResult", "overrides", "bo_ghim", "teacher_replacement_draft")


def _snapshot_state():
    return {key: STATE[key] for key in _STATE_TX_KEYS}


def _validate_schedule_options(body):
    schedule_now = body.get("scheduleNow", False)
    revalidate = body.get("revalidateAutoSchedule", False)
    schedule_mode = body.get("scheduleMode", "confirmed")
    if not isinstance(schedule_now, bool) or not isinstance(revalidate, bool):
        return None, None, None, "Tùy chọn tự động xếp giờ phải là true hoặc false."
    if schedule_mode not in ("confirmed", "test"):
        return None, None, None, "Chế độ xếp giờ không hợp lệ."
    return schedule_now, revalidate, schedule_mode, None


def _apply_teacher_assignments(working, assignments, mode, username):
    slots_per_day = working["params"]["slotsPerDay"]
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    changed = []
    for assignment in assignments:
        sid, tid = assignment["sectionId"], assignment["teacherId"]
        section = working["sections"][sid]
        teacher = working["teachers"][tid]
        section["teacher_id"], section["teacher_ids"] = tid, [tid]
        section["teacher_type"] = teacher["type"]
        section["replacement_teacher_ids"] = [
            candidate for candidate in section.get("replacement_teacher_ids", [])
            if candidate != tid and candidate in working["teachers"]
            and working["teachers"][candidate].get("type") == teacher["type"]
        ]
        time_info = None
        if assignment["fixed"]:
            day, period = divmod(assignment["slot"], slots_per_day)
            time_info = {"day": day, "period_start": period + 1, "period_end": period + section["duration"]}
        apply_section_time(working, sid, teacher, section["duration"], time_info)
        section["availability_assumed"] = False
        working.setdefault("teacher_assignment_history", []).append({
            **assignment, "mode": mode, "savedAt": now, "savedBy": username,
        })
        changed.append(sid)
    return changed


def _apply_scheduled_times(working, scheduled, overrides, bo_ghim):
    changed = []
    for item in scheduled:
        sid = item["sectionId"]
        section = working["sections"][sid]
        teacher = working["teachers"][section["teacher_id"]]
        time_info = {
            "day": item["day"],
            "period_start": item["periodStart"],
            "period_end": item["periodEnd"],
        }
        apply_section_time(working, sid, teacher, section["duration"], time_info)
        section["time_source"] = "auto"
        overrides.pop(sid, None)
        bo_ghim.discard(sid)
        changed.append(sid)
    return changed


def _visible_slots_map(working, overrides, exclude=()):
    excluded = set(exclude)
    slot_solver = {}
    for res in (STATE.get("guestResult"), STATE.get("residentResult")):
        for lesson in (res or {}).get("lessons") or []:
            if lesson["id"] not in excluded:
                slot_solver[lesson["id"]] = lesson["slot"]
    visible = {}
    for sid, section in working["sections"].items():
        if sid in excluded:
            visible[sid] = None
            continue
        ov = overrides.get(sid)
        if ov and ov.get("slot") is not None:
            visible[sid] = ov["slot"]
        elif not section.get("time_assumed") and section.get("original_slot") is not None:
            visible[sid] = section["original_slot"]
        else:
            visible[sid] = slot_solver.get(sid)
    return visible


def _commit_working_state(previous, working, working_overrides, working_bo_ghim, changed_sids, *, reset_solver_meta=False):
    STATE["data"] = working
    STATE["guestResult"] = copy.deepcopy(previous["guestResult"])
    STATE["residentResult"] = copy.deepcopy(previous["residentResult"])
    STATE["overrides"] = working_overrides
    STATE["bo_ghim"] = working_bo_ghim
    if reset_solver_meta:
        STATE["teacher_replacement_draft"] = None
    try:
        dong_bo_ket_qua(working, changed_sids)
        if reset_solver_meta:
            for key in ("guestResult", "residentResult"):
                if STATE[key]:
                    STATE[key]["initial"] = True
                    STATE[key].pop("teacherRepair", None)
                    STATE[key].pop("automaticSchedule", None)
        if not save_snapshot(raise_on_error=True):
            raise RuntimeError("Database không xác nhận lưu dữ liệu.")
    except PersistenceError:
        raise
    except Exception:
        STATE.update(previous)
        raise


@bp.post("/api/manual/sections/assign-unassigned")
@can_du_lieu
def api_assign_unassigned(data):
    """Assign empty sections in one transaction, keeping their official times."""
    body = request.get_json(silent=True)
    if body is None:
        if request.get_data(as_text=True).strip():
            return loi("Nội dung JSON không hợp lệ.")
        body = {}
    if not isinstance(body, dict) or body.get("mode", "confirmed") not in ("confirmed", "test"):
        return loi("Chế độ phân công không hợp lệ.")
    mode = body.get("mode", "confirmed")
    visible = {sid: slot_dang_hien(data, sid) for sid in data["sections"]}
    fixed = {}
    for sid, section in data["sections"].items():
        override = STATE["overrides"].get(sid) or {}
        if override.get("slot") is not None:
            fixed[sid] = override["slot"]
        elif not section.get("time_assumed") and section.get("original_slot") is not None:
            fixed[sid] = section["original_slot"]
    report = assign_unassigned(data, visible, fixed, mode=mode)
    annotate_waiting(data, visible, {"autoAssignment": report})
    if not report["assignments"]:
        return tra_du_lieu(data, autoAssignment=report)

    working = copy.deepcopy(data)
    changed = _apply_teacher_assignments(working, report["assignments"], mode, g.current_user["username"])
    check = validate_proposal(data, working, set(changed), mode=mode, old_slots=visible,
                              new_slots=_visible_slots_map(working, STATE["overrides"]))
    if not check["ok"]:
        return loi("Phân công vi phạm ràng buộc. Chưa lưu thay đổi.", 409, issues=check["errors"])
    previous = _snapshot_state()
    try:
        _commit_working_state(
            previous, working,
            copy.deepcopy(previous["overrides"]), set(previous["bo_ghim"]),
            changed, reset_solver_meta=True,
        )
    except PersistenceError:
        raise
    except Exception as exc:
        return loi(f"Không thể lưu phân công tự động: {exc}", 409)
    return tra_du_lieu(working, autoAssignment=report)


@bp.post("/api/manual/sections/auto-schedule-times")
@can_du_lieu
def api_auto_schedule_times(data):
    """Gap-fill times for unscheduled sections in one transaction.
    The full tester action commits teacher and time choices from a single plan.
    """
    body = request.get_json(silent=True)
    if body is None:
        if request.get_data(as_text=True).strip():
            return loi("Nội dung JSON không hợp lệ.")
        body = {}
    if not isinstance(body, dict):
        return loi("Nội dung yêu cầu không hợp lệ.")
    mode = body.get("mode", "confirmed")
    if mode not in ("confirmed", "test"):
        return loi("Chế độ xếp giờ không hợp lệ.")
    assign_teachers = body.get("assignTeachers", False)
    if not isinstance(assign_teachers, bool):
        return loi("Tùy chọn phân công giảng viên không hợp lệ.")
    preview = body.get("previewExcelMoves", False)
    if not isinstance(preview, bool):
        return loi("Tùy chọn xem trước phải là true hoặc false.")
    if "confirmExcelMoves" in body or "discardExcelMoves" in body:
        draft = STATE.get("excel_time_draft")
        token = body.get("confirmExcelMoves", body.get("discardExcelMoves"))
        if (not draft or not token or draft["owner"] != g.current_user["id"]
                or (draft["id"] != token and draft.get("alternative", {}).get("id") != token)):
            return loi("Đề xuất không tồn tại hoặc đã hết hạn.", 409)
        if token == draft.get("alternative", {}).get("id") and token:
            draft = draft["alternative"]
        STATE.pop("excel_time_draft", None)
        if "discardExcelMoves" in body:
            return {"discarded": True}
        previous = _snapshot_state()
        if (monotonic() > draft["expires"] or previous != draft["before"]
                or draft["base"] != g.schedule_base):
            return loi("Dữ liệu đã thay đổi hoặc đề xuất đã hết hạn. Hãy xem trước lại.", 409)
        check = validate_proposal(data, draft["working"], **draft["validation"],
                                  new_slots=_visible_slots_map(draft["working"], draft["overrides"]))
        if not check["ok"]:
            return loi("Đề xuất không còn hợp lệ. Hãy xem trước lại.", 409, issues=check["errors"])
        if draft["changed"]:
            _commit_working_state(previous, draft["working"], draft["overrides"], draft["pins"],
                                  draft["changed"], reset_solver_meta=True)
        return tra_du_lieu(STATE["data"], **draft["extra"])

    raw_ids = body.get("sectionIds")
    section_ids = None
    if raw_ids is not None:
        if not isinstance(raw_ids, list) or any(isinstance(x, bool) or not isinstance(x, int) for x in raw_ids):
            return loi("sectionIds phải là danh sách số nguyên.")
        section_ids = list(raw_ids)

    previous = _snapshot_state()
    baseline = copy.deepcopy(previous)
    working = copy.deepcopy(data)
    working_overrides = copy.deepcopy(previous["overrides"])
    working_bo_ghim = set(previous["bo_ghim"])
    changed_sids = []
    extra = {}

    domains = {}
    scope = set(data["sections"] if section_ids is None else section_ids)
    visible = _visible_slots_map(data, working_overrides)
    joint = assign_teachers and (mode == "confirmed" or section_ids is None)
    if joint and mode == "test":
        domains = build_test_domains(working, _visible_slots_map(working, working_overrides),
                                     working["teachers"])
        for tid, slots in domains.items():
            working["teachers"][tid]["availability_source"] = "generated"
            working["manual_teacher_windows"][tid] = slots

    if joint:
        extra.update(plan_joint(
            working, _visible_slots_map(working, working_overrides), overrides=working_overrides,
            mode=mode, allow_excel_moves=preview, section_ids=section_ids,
        ))
        annotate_waiting(working, visible, extra)
    elif assign_teachers:
        visible_for_assign = _visible_slots_map(working, working_overrides)
        fixed = {}
        for sid, section in working["sections"].items():
            ov = working_overrides.get(sid) or {}
            if ov.get("slot") is not None:
                fixed[sid] = ov["slot"]
            elif not section.get("time_assumed") and section.get("original_slot") is not None:
                fixed[sid] = section["original_slot"]
        assign_report = assign_unassigned(working, visible_for_assign, fixed, mode=mode, section_ids=scope)
        extra["autoAssignment"] = assign_report
    if assign_teachers:
        changed_sids.extend(_apply_teacher_assignments(
            working, extra["autoAssignment"]["assignments"], mode, g.current_user["username"]))

    if not joint:
        extra["autoSchedule"] = auto_schedule_times(
            working, _visible_slots_map(working, working_overrides),
            overrides=working_overrides, section_ids=section_ids, mode=mode,
            allow_excel_moves=preview,
        )
        annotate_waiting(working, visible, extra)
    alternative = extra.pop("alternative", None)

    def prepare(working, extra, working_overrides, working_bo_ghim, changed_sids):
        schedule_report = extra["autoSchedule"]
        if preview:
            for move in schedule_report["rearranged"]:
                sec = working["sections"][move["sectionId"]]
                if not is_import_lock(sec):
                    return loi("Không thể đổi giờ lớp đã chốt thủ công.", 409)
                move["reason"] = "Mở thêm khung giờ cho các lớp đang chờ"
                sec.setdefault("excel_preferred_slot", move["oldSlot"])
                sec["chot"] = {"by": g.current_user["username"],
                               "at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                               "note": "Đã xác nhận đổi giờ từ Excel",
                               "truoc": {"day": sec.get("day"), "periodStart": sec.get("period_start"),
                                         "periodEnd": sec.get("period_end"), "timeAssumed": False}}

        if schedule_report["scheduled"] or schedule_report.get("rearranged"):
            changed_sids.extend(
                _apply_scheduled_times(
                    working,
                    [*schedule_report["scheduled"], *schedule_report.get("rearranged", [])],
                    working_overrides,
                    working_bo_ghim,
                )
            )

        if preview:
            for move in schedule_report["rearranged"]:
                sid = move["sectionId"]
                working_overrides[sid] = {"slot": move["slot"], "reason": "Đã chốt lịch lớp học phần"}

        if domains:
            try:
                extra["generatedTeacherCount"] = finish_simulation(
                    data, working, domains, changed_sids, _visible_slots_map(working, working_overrides))
            except ValueError as exc:
                return loi(str(exc), 409)

        if baseline != _snapshot_state():
            return loi("Dữ liệu đã thay đổi trong lúc xếp. Hãy chạy lại.", 409)
        # Scoped gap filling also covers shared peers and existing unlocked auto rotations.
        scope.update(unscheduled_sections(data, previous["overrides"], section_ids))
        if not preview:
            scope.update(m["sectionId"] for m in schedule_report["rearranged"]
                         if _is_movable_auto(data, m["sectionId"], previous["overrides"], visible))
        validation = dict(scope=scope, mode=mode, old_slots=visible, domains=domains,
                          excel_moves={m["sectionId"] for m in schedule_report["rearranged"]} if preview else set(),
                          overrides=baseline["overrides"], joint=joint)
        check = validate_proposal(data, working, **validation, new_slots=_visible_slots_map(working, working_overrides))
        if not check["ok"]:
            return loi("Phương án vi phạm ràng buộc. Chưa lưu thay đổi.", 409, issues=check["errors"])
        schedule_report["summary"] = schedule_summary(working, extra)
        placed = {x["sectionId"] for x in schedule_report["scheduled"]}
        for assignment in extra.get("autoAssignment", {}).get("assignments", []):
            assignment["scheduled"] = assignment["fixed"] or assignment["sectionId"] in placed
        return dict(working=working, changed=changed_sids, validation=validation,
                    overrides=working_overrides, pins=working_bo_ghim, extra=extra)

    # Both choices keep the same new lessons and staff. Apply independently
    # before deriving their spare periods and verifying the actual snapshots.
    other = None
    if alternative:
        annotate_waiting(working, visible, alternative)
        other = prepare(copy.deepcopy(working), alternative, copy.deepcopy(working_overrides),
                        set(working_bo_ghim), list(changed_sids))
    ready = prepare(working, extra, working_overrides, working_bo_ghim, changed_sids)
    if not isinstance(ready, dict):
        return ready
    if preview:
        def draft(prepared):
            return dict(prepared, id=uuid.uuid4().hex, owner=g.current_user["id"],
                        expires=monotonic() + 600, before=baseline, base=dict(g.schedule_base))

        primary = draft(ready)
        response = {"id": primary["id"], **extra}
        if isinstance(other, dict):
            primary["alternative"] = draft(other)
            response["alternative"] = {"id": primary["alternative"]["id"], **alternative}
        STATE["excel_time_draft"] = primary
        return {"excelPreview": response}

    if not changed_sids:
        return tra_du_lieu(data, **extra)

    try:
        _commit_working_state(
            previous, working, working_overrides, working_bo_ghim,
            changed_sids, reset_solver_meta=True,
        )
    except PersistenceError:
        raise
    except Exception as exc:
        return loi(f"Không thể lưu xếp giờ tự động: {exc}", 409)
    return tra_du_lieu(working, **extra)


@bp.get("/api/manual/sections/conflicts")
@can_du_lieu
def api_section_conflicts(data):
    """Read-only conflict summary for warning banner on Manual Entry."""
    visible = _visible_slots_map(data, STATE["overrides"])
    summary = summarize_conflicts(data, visible)
    draft = STATE.get("auto_repair_draft")
    if draft and draft.get("owner") == g.current_user["id"]:
        if draft.get("baseFingerprint") == dataset_fingerprint(data, STATE["overrides"]):
            return {"conflicts": summary, "draft": draft["payload"]}
        STATE.pop("auto_repair_draft", None)
    return {"conflicts": summary, "draft": None}


@bp.post("/api/manual/sections/auto-repair/preview")
@can_du_lieu
def api_auto_repair_preview(data):
    """Build a non-destructive repair draft. Never mutates data or DB."""
    body = request.get_json(silent=True)
    if body is None:
        if request.get_data(as_text=True).strip():
            return loi("Nội dung JSON không hợp lệ.")
        body = {}
    if not isinstance(body, dict):
        return loi("Nội dung yêu cầu không hợp lệ.")
    mode = body.get("mode", "confirmed")
    if mode not in ("confirmed", "test"):
        return loi("Chế độ sửa tự động không hợp lệ.")
    assign_missing = body.get("assignMissingTeachers", False)
    fallback_guest = body.get("fallbackGuestTeachers", False)
    time_limit = body.get("timeLimitSeconds", 30)
    if not isinstance(assign_missing, bool) or not isinstance(fallback_guest, bool):
        return loi("Tùy chọn phân công / fallback giảng viên phải là true hoặc false.")
    if isinstance(time_limit, bool) or not isinstance(time_limit, int) or not (5 <= time_limit <= 60):
        return loi("Giới hạn thời gian phải từ 5 đến 60 giây.")

    visible = _visible_slots_map(data, STATE["overrides"])
    draft = plan_auto_repair_draft(
        data,
        visible,
        overrides=STATE["overrides"],
        mode=mode,
        time_limit=time_limit,
        assign_missing_teachers=assign_missing,
        fallback_guest_teachers=fallback_guest,
    )
    STATE["auto_repair_draft"] = {
        "owner": g.current_user["id"],
        "draftId": draft["draftId"],
        "baseFingerprint": draft["baseFingerprint"],
        "payload": draft,
    }
    return {"draft": draft}


@bp.post("/api/manual/sections/auto-repair/confirm")
@can_du_lieu
def api_auto_repair_confirm(data):
    """Commit the user-approved auto-repair draft atomically into DB."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not body.get("draftId"):
        return loi("Thiếu mã bản tạm cần xác nhận.")
    clear_waiting = body.get("clearWaiting", False)
    if not isinstance(clear_waiting, bool):
        return loi("Tùy chọn clearWaiting phải là true hoặc false.")

    stored = STATE.get("auto_repair_draft")
    if not stored or stored.get("draftId") != body["draftId"]:
        return loi("Không tìm thấy bản tạm hoặc bản tạm đã hết hạn. Hãy dựng lại bản tạm.", 409)
    if stored.get("owner") != g.current_user["id"]:
        return loi("Bản tạm này thuộc tài khoản khác.", 403)
    if stored.get("baseFingerprint") != dataset_fingerprint(data, STATE["overrides"]):
        STATE.pop("auto_repair_draft", None)
        return loi("Dữ liệu đã thay đổi sau khi dựng bản tạm. Hãy dựng lại bản tạm mới.", 409)

    draft = stored["payload"]
    previous = _snapshot_state()
    working = copy.deepcopy(data)
    working_overrides = copy.deepcopy(previous["overrides"])
    working_bo_ghim = set(previous["bo_ghim"])
    changed_sids = []
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()

    # 1. Apply approved lecturer assignments/fallbacks first (preserving slots until step 2)
    for tc in draft.get("teacherChanges", []):
        sid = tc["sectionId"]
        tid = tc["newTeacherId"]
        sec = working["sections"].get(sid)
        teacher = working["teachers"].get(tid)
        if sec is None or teacher is None:
            continue
        sec["teacher_id"], sec["teacher_ids"] = tid, [tid]
        sec["teacher_type"] = teacher["type"]
        sec["replacement_teacher_ids"] = [
            cand for cand in sec.get("replacement_teacher_ids", [])
            if cand != tid and cand in working["teachers"]
            and working["teachers"][cand].get("type") == teacher["type"]
        ]
        sec["availability_assumed"] = False
        working.setdefault("teacher_assignment_history", []).append({
            **tc, "mode": draft.get("mode"), "savedAt": now, "savedBy": g.current_user["username"],
        })
        changed_sids.append(sid)

    # 2. Clear import lock on moved sections before applying their new auto times
    to_apply = [*draft.get("moved", []), *draft.get("scheduled", [])]
    for item in to_apply:
        sid = item["sectionId"]
        sec = working["sections"].get(sid)
        if sec is not None and is_import_lock(sec):
            sec.pop("chot", None)
    if to_apply:
        changed_sids.extend(_apply_scheduled_times(working, to_apply, working_overrides, working_bo_ghim))

    # 3. Optionally move unsolvable previously-placed import/auto sections to waiting
    if clear_waiting:
        for item in draft.get("waiting", []):
            if not item.get("wasPlaced"):
                continue
            sid = item["sectionId"]
            sec = working["sections"].get(sid)
            if sec is None:
                continue
            if sec.get("chot") and not is_import_lock(sec):
                continue
            t = working["teachers"].get((sec.get("teacher_ids") or [sec["teacher_id"]])[0])
            if t is None:
                continue
            sec.pop("chot", None)
            apply_section_time(working, sid, t, sec["duration"], None)
            sec["time_source"] = "auto"
            working_overrides.pop(sid, None)
            working_bo_ghim.discard(sid)
            changed_sids.append(sid)

    if not changed_sids:
        STATE.pop("auto_repair_draft", None)
        return tra_du_lieu(data, appliedRepair=draft, conflicts=summarize_conflicts(data, _visible_slots_map(data, STATE["overrides"])))

    try:
        _commit_working_state(
            previous, working, working_overrides, working_bo_ghim,
            list(dict.fromkeys(changed_sids)), reset_solver_meta=True,
        )
        STATE.pop("auto_repair_draft", None)
    except PersistenceError:
        raise
    except Exception as exc:
        return loi(f"Không thể ghi bản tạm vào database: {exc}", 409)

    conflicts_after = summarize_conflicts(working, _visible_slots_map(working, working_overrides))
    return tra_du_lieu(working, appliedRepair=draft, conflicts=conflicts_after)


@bp.post("/api/manual/sections/auto-repair/discard")
@can_du_lieu
def api_auto_repair_discard(data):
    """Discard pending repair draft without touching DB."""
    stored = STATE.get("auto_repair_draft")
    if stored and stored.get("owner") == g.current_user["id"]:
        STATE.pop("auto_repair_draft", None)
    return {"ok": True}


@bp.post("/api/manual/section")
@can_du_lieu
def api_manual_add_section(data):
    """Them 1 lop (section) nhap tay, gan cho danh sach GV + 1 hoc phan da co san.
    Body JSON: xem sections.validate_section_body() - gom teacherIds, courseId,
    duration, cac field mirror 29 cot Excel.
    - room_type suy tu thCredits>0 -> LAB, nguoc lai LT.
    - Gio da CHOT (day+periodStart+periodEnd) -> submissions rut ve DUNG 1 slot
      (xem time_rules.apply_section_time). Tick autoSchedule/de trong ca 3 ->
      xep theo khung gio ranh da khai bao, chua ai khai thi tu do ca tuan."""
    body = request.get_json(force=True)

    err = kiem_tra_gioi_han_nhap_tay(body)
    if err:
        return loi(err)
    schedule_now, _revalidate, schedule_mode, opt_err = _validate_schedule_options(body)
    if opt_err:
        return loi(opt_err)
    fields, teacher, duration, time_info, err = validate_section_body(data, body)
    if err:
        return loi(err)

    if schedule_now and time_info is None:
        previous = _snapshot_state()
        working = copy.deepcopy(data)
        working_overrides = copy.deepcopy(previous["overrides"])
        working_bo_ghim = set(previous["bo_ghim"])
        sid = id_moi(working["sections"])
        working["sections"][sid] = {"id": sid, **fields}
        apply_section_time(working, sid, teacher, duration, None)
        working["sections"][sid]["time_source"] = "auto"
        working_overrides.pop(sid, None)

        sec = working["sections"][sid]
        extra = {}
        changed = [sid]
        if sc.khoa_phai_xep(sec) and not la_don_vi_dieu_phoi(working, sec):
            visible = _visible_slots_map(working, working_overrides, exclude={sid})
            report = auto_schedule_times(
                working, visible, overrides=working_overrides,
                section_ids=[sid], mode=schedule_mode,
            )
            extra["autoSchedule"] = report
            if report["scheduled"] or report.get("rearranged"):
                changed.extend(
                    _apply_scheduled_times(
                        working,
                        [*report["scheduled"], *report.get("rearranged", [])],
                        working_overrides,
                        working_bo_ghim,
                    )
                )
        try:
            _commit_working_state(
                previous, working, working_overrides, working_bo_ghim,
                changed, reset_solver_meta=bool(extra.get("autoSchedule", {}).get("scheduled")),
            )
        except PersistenceError:
            raise
        except Exception as exc:
            return loi(f"Không thể lưu lớp học phần: {exc}", 409)
        return tra_du_lieu(working, **extra)

    sid = id_moi(data["sections"])
    data["sections"][sid] = {"id": sid, **fields}
    apply_section_time(data, sid, teacher, duration, time_info)
    data["sections"][sid]["time_source"] = "auto" if time_info is None else "manual"
    ghim_theo_gio_form(data, sid, time_info)

    # Lop moi co gio co dinh phai hien tren luoi Thoi khoa bieu NGAY - khong thi
    # giao vu them lop xong sang man TKB khong thay gi va tuong minh chua luu.
    dong_bo_ket_qua(data, [sid])
    save_snapshot()
    return tra_du_lieu(data)


@bp.patch("/api/manual/section/<int:section_id>")
@can_du_lieu
def api_manual_update_section(data, section_id):
    """Sua 1 lop da nhap - body cung dinh dang day du nhu POST /api/manual/section
    (khong merge tung phan, xem ly do o sections.validate_section_body).

    Luu y: `teacherIds` phai gui DAY DU ca danh sach. Gui thieu = nhung nguoi con
    lai bi bo khoi lop - dung y nghia "gui du ca form", nhung de sot thi mat du
    lieu am tham."""
    if section_id not in data["sections"]:
        return loi(f"Không tìm thấy lớp id={section_id}.")
    body = request.get_json(force=True)
    err = kiem_tra_gioi_han_nhap_tay(body)
    if err:
        return loi(err)
    schedule_now, revalidate, schedule_mode, opt_err = _validate_schedule_options(body)
    if opt_err:
        return loi(opt_err)
    current = data["sections"][section_id]
    body.setdefault("weekPattern", current.get("week_pattern", "all"))
    try:
        raw_teacher_ids = body.get("teacherIds")
        if raw_teacher_ids is None:
            raw_teacher_ids = ([body["teacherId"]] if "teacherId" in body else []) + list(body.get("coTeacherIds") or [])
        incoming_teacher_ids = [int(t) for t in raw_teacher_ids]
        if ("replacementTeacherIds" not in body and int(body.get("courseId")) == current.get("course_id")
                and incoming_teacher_ids == (current.get("teacher_ids") or [current.get("teacher_id")])):
            body["replacementTeacherIds"] = current.get("replacement_teacher_ids", [])
        unchanged_legacy_time = (
            not body.get("autoSchedule")
            and int(body.get("day")) == current.get("day")
            and int(body.get("periodStart")) == current.get("period_start")
            and int(body.get("periodEnd")) == current.get("period_end")
            and int(body.get("duration")) == current.get("duration")
            and incoming_teacher_ids == (current.get("teacher_ids") or [current.get("teacher_id")])
        )
    except (TypeError, ValueError):
        unchanged_legacy_time = False

    fields, teacher, duration, time_info, err = validate_section_body(
        data, body, enforce_day_cap=not unchanged_legacy_time,
    )
    if err:
        return loi(err)

    if duration != current.get("duration") or (current.get("time_assumed") and time_info is not None):
        fields.update(duration_assumed=False, duration_review=False, duration_source="manual")

    # HOC CHUNG: sua so tiet/loai phong/giai doan cua MOT thanh vien lam nhom khong
    # con la mot buoi day - tu choi, bat tach nhom truoc (xem kiem_tra_sua_lop).
    pha_nhom = kiem_tra_sua_lop(data, section_id, fields)
    if pha_nhom:
        return loi(pha_nhom, 409, hocChungLocked=True)

    # Chan SAU khi validate: chi tu choi khi yeu cau nay lam DOI gio cua mot lop
    # thuoc hoc phan da chot (hoac hoc chung voi mot lop thuoc mon da chot - xem
    # domain/chot.py). Sua ten GV/email/dia diem... van cho qua.
    khoa = khoa_vi_da_chot(data, section_id, time_info)
    if khoa:
        return loi(khoa, 409, locked=True)

    if (
        schedule_now
        and time_info is None
        and sc.khoa_phai_xep(current)
        and not la_don_vi_dieu_phoi(data, {**current, **fields})
        and not current.get("chot")
    ):
        previous = _snapshot_state()
        working = copy.deepcopy(data)
        working_overrides = copy.deepcopy(previous["overrides"])
        working_bo_ghim = set(previous["bo_ghim"])
        working["sections"][section_id].update(fields)
        apply_section_time(working, section_id, teacher, duration, None)
        working["sections"][section_id]["time_source"] = "auto"
        working_overrides.pop(section_id, None)

        cleared_peers = []
        # Only clear hoc_chung peers when explicitly switching a previously scheduled
        # section to auto. If current was already unscheduled, keep any fixed/chot peer
        # intact so auto_schedule_times aligns section_id to that fixed peer.
        if not current.get("time_assumed"):
            for peer_id in thanh_vien(working, section_id):
                if peer_id == section_id:
                    continue
                peer = working["sections"].get(peer_id)
                if peer is None:
                    continue
                peer_teacher = working["teachers"].get((peer.get("teacher_ids") or [peer["teacher_id"]])[0])
                if peer_teacher is None:
                    continue
                apply_section_time(working, peer_id, peer_teacher, peer["duration"], None)
                peer["time_source"] = "auto"
                peer["schedule_status"] = None
                working_overrides.pop(peer_id, None)
                cleared_peers.append(peer_id)

        excluded = {section_id, *cleared_peers}
        visible = _visible_slots_map(working, working_overrides, exclude=excluded)
        report = auto_schedule_times(
            working, visible, overrides=working_overrides,
            section_ids=[section_id], mode=schedule_mode,
        )
        changed = [section_id, *cleared_peers]
        if report["scheduled"] or report.get("rearranged"):
            changed.extend(
                _apply_scheduled_times(
                    working,
                    [*report["scheduled"], *report.get("rearranged", [])],
                    working_overrides,
                    working_bo_ghim,
                )
            )
        try:
            _commit_working_state(
                previous, working, working_overrides, working_bo_ghim,
                changed, reset_solver_meta=bool(report["scheduled"] or report.get("rearranged")),
            )
        except PersistenceError:
            raise
        except Exception as exc:
            return loi(f"Không thể lưu lớp học phần: {exc}", 409)
        return tra_du_lieu(working, autoSchedule=report)

    group_members = thanh_vien(data, section_id) or [section_id]
    has_manual_override = any(
        (STATE["overrides"].get(pid) or {}).get("slot") is not None
        for pid in group_members
    )
    if (
        revalidate
        and time_info is not None
        and current.get("time_source") == "auto"
        and not current.get("time_assumed")
        and not current.get("chot")
        and not khoa_vi_da_chot(data, section_id)
        and not has_manual_override
        and sc.khoa_phai_xep(current)
        and not la_don_vi_dieu_phoi(data, {**current, **fields})
    ):
        previous = _snapshot_state()
        working = copy.deepcopy(data)
        working_overrides = copy.deepcopy(previous["overrides"])
        working_bo_ghim = set(previous["bo_ghim"])
        original_tids = list(current.get("teacher_ids") or [current.get("teacher_id")])
        working["sections"][section_id].update(fields)
        target_slot = time_info["day"] * working["params"]["slotsPerDay"] + (time_info["period_start"] - 1)
        visible = _visible_slots_map(working, working_overrides)

        if is_section_slot_valid(
            working, section_id, target_slot, visible,
            overrides=working_overrides, mode=schedule_mode,
            original_teacher_ids=original_tids,
        ):
            apply_section_time(working, section_id, teacher, duration, time_info)
            working["sections"][section_id]["time_source"] = "auto"
            working_overrides.pop(section_id, None)
            try:
                _commit_working_state(
                    previous, working, working_overrides, working_bo_ghim,
                    [section_id], reset_solver_meta=False,
                )
            except PersistenceError:
                raise
            except Exception as exc:
                return loi(f"Không thể lưu lớp học phần: {exc}", 409)
            return tra_du_lieu(working)

        # Existing auto slot is no longer valid/conflict-free -> clear & auto-reschedule
        apply_section_time(working, section_id, teacher, duration, None)
        working["sections"][section_id]["time_source"] = "auto"
        working_overrides.pop(section_id, None)
        cleared_peers = []
        for peer_id in thanh_vien(working, section_id):
            if peer_id == section_id:
                continue
            peer = working["sections"].get(peer_id)
            if peer is None or peer.get("chot"):
                continue
            peer_teacher = working["teachers"].get((peer.get("teacher_ids") or [peer["teacher_id"]])[0])
            if peer_teacher is None:
                continue
            apply_section_time(working, peer_id, peer_teacher, peer["duration"], None)
            peer["time_source"] = "auto"
            peer["schedule_status"] = None
            working_overrides.pop(peer_id, None)
            cleared_peers.append(peer_id)

        excluded = {section_id, *cleared_peers}
        visible_after_clear = _visible_slots_map(working, working_overrides, exclude=excluded)
        report = auto_schedule_times(
            working, visible_after_clear, overrides=working_overrides,
            section_ids=[section_id], mode=schedule_mode,
        )
        changed = [section_id, *cleared_peers]
        if report["scheduled"] or report.get("rearranged"):
            changed.extend(
                _apply_scheduled_times(
                    working,
                    [*report["scheduled"], *report.get("rearranged", [])],
                    working_overrides,
                    working_bo_ghim,
                )
            )
        try:
            _commit_working_state(
                previous, working, working_overrides, working_bo_ghim,
                changed, reset_solver_meta=True,
            )
        except PersistenceError:
            raise
        except Exception as exc:
            return loi(f"Không thể lưu lớp học phần: {exc}", 409)
        return tra_du_lieu(working, autoSchedule=report)

    auto_time_unchanged = bool(
        body.get("autoSchedule")
        and current.get("time_assumed")
        and incoming_teacher_ids == (current.get("teacher_ids") or [current.get("teacher_id")])
        and duration == current.get("duration")
        and fields["room_type"] == current.get("room_type")
        and fields["program_ids"] == current.get("program_ids")
        and fields["cohort"] == current.get("cohort")
        and fields["teaching_mode"] == (current.get("teaching_mode") or "")
        and fields["location"] == (current.get("location") or "")
    )
    existing_override = STATE["overrides"].get(section_id)
    data["sections"][section_id].update(fields)
    apply_section_time(data, section_id, teacher, duration, time_info)
    if time_info is None:
        data["sections"][section_id]["time_source"] = "auto"
    else:
        data["sections"][section_id]["time_source"] = (
            "auto" if body.get("timeSource") == "auto" else "manual")
    new_slot = data["sections"][section_id].get("original_slot")
    if time_info is None or not (existing_override and existing_override.get("slot") == new_slot):
        ghim_theo_gio_form(data, section_id, time_info)
    # HOC CHUNG la MOT buoi -> cac lop cung nhom phai sang dung gio moi.
    cung_nhom = lan_gio_sang_nhom(data, section_id, time_info)

    # Gio/GV/hoc phan cua lop vua doi -> luoi Thoi khoa bieu phai theo. Khi lop
    # van dang cho solver va form chi sua metadata, giu vi tri du kien dang co.
    bo_vi_tri_cu = cung_nhom if auto_time_unchanged else [section_id, *cung_nhom]
    dong_bo_ket_qua(data, bo_vi_tri_cu)
    save_snapshot()
    return tra_du_lieu(data)


@bp.delete("/api/manual/section/<int:section_id>")
@can_du_lieu
def api_manual_delete_section(data, section_id):
    """Xoa 1 lop nhap nham - don luon submissions/pending_section_ids/overrides
    lien quan de khong con tham chieu treo den sectionId da mat.

    dong_bo_ket_qua() don CA guestResult/residentResult dang cache (neu da giai
    truoc do) - khong lam vay thi lop da xoa van con hien "ma" tren luoi Thoi khoa
    bieu cho toi khi giai lai, vi 2 ket qua nay la snapshot rieng, khong tu dong
    doc lai data['sections'] moi lan render."""
    if section_id not in data["sections"]:
        return loi(f"Không tìm thấy lớp id={section_id}.")

    da_xoa = data["sections"][section_id]
    course_id, ma_lop = da_xoa.get("course_id"), da_xoa.get("class_code")

    data["sections"].pop(section_id)
    data["submissions"].pop(section_id, None)
    if section_id in data["pending_section_ids"]:
        data["pending_section_ids"].remove(section_id)
    STATE["overrides"].pop(section_id, None)
    STATE["bo_ghim"].discard(section_id)
    # Nhom hoc chung con MOT lop thi khong con la "hoc chung" - de lai thi giao
    # dien hien badge "Học chung" tren mot buoi don doc.
    don_nhom_hong(data)
    # Xoa "AET2014-2" thi cac lop con lai (AET2014-3, -4...) don xuong 1 don vi
    # (-2, -3...) - khong de trong so giua ma lop cua cung hoc phan.
    don_ma_lop_sau_xoa(data, course_id, ma_lop)

    dong_bo_ket_qua(data, [section_id])
    save_snapshot()
    return tra_du_lieu(data)
