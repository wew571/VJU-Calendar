"""Publish a repair as a preview and commit its assignment only on Save."""

import copy
import datetime
import uuid

from domain.luoi import attach_override_metadata, buoi_tren_luoi
from domain.teacher_replacement import approved_teachers, repair_schedule, teacher_ids
from app_config import CONFIG
from state import STATE


def discard_replacement():
    draft = STATE.get("teacher_replacement_draft")
    if draft:
        STATE["guestResult"], STATE["residentResult"] = draft["baseline"]
        STATE["teacher_replacement_draft"] = None


def prepare_replacement(data, scope, owner, prior_slots=None):
    baseline = (STATE["guestResult"], STATE["residentResult"])
    pinned = {sid: override["slot"] for sid, override in STATE["overrides"].items()
              if override.get("slot") is not None}
    for sid, section in data["sections"].items():
        if sid not in STATE["bo_ghim"] and not section.get("time_assumed") and section.get("original_slot") is not None:
            pinned.setdefault(sid, section["original_slot"])
    for sid, slot in (prior_slots or {}).items():
        if sid not in scope and slot is not None:
            pinned.setdefault(sid, slot)
    changes, metrics = repair_schedule(data, baseline, scope, pinned,
                                       time_limit=CONFIG["solver"]["teacherReplacementTimeLimitSeconds"])
    if not changes:
        STATE["residentResult"]["teacherRepair"] = metrics
        return

    results = copy.deepcopy(baseline)
    original_lessons = {l["id"]: l for result in baseline for l in result["lessons"]}
    details = []
    run_id = uuid.uuid4().hex
    for sid, (tids, slot) in changes.items():
        section = data["sections"][sid]
        old = original_lessons.get(sid)
        if old and old["slot"] == slot and teacher_ids(section) == tids:
            continue
        phase = 0 if section["teacher_type"] == "GUEST" else 1
        effective = {**section, "teacher_id": tids[0], "teacher_ids": list(tids)}
        lesson = buoi_tren_luoi(data, effective, slot)
        detail = {"sectionId": sid, "courseName": section.get("course_name"),
                  "duration": section["duration"], "runId": run_id,
                  "fromTeacherId": section["teacher_id"], "toTeacherId": tids[0],
                  "fromTeacherName": data["teachers"][section["teacher_id"]]["name"],
                  "toTeacherName": data["teachers"][tids[0]]["name"],
                  "fromSlot": old["slot"] if old else None, "toSlot": slot}
        lesson["teacherRepair"] = detail
        details.append(detail)
        result = results[phase]
        result["lessons"] = [l for l in result["lessons"] if l["id"] != sid] + [lesson]
        result["unplaced"] = [l for l in result.get("unplaced", []) if l["id"] != sid]

    for phase, result in zip(("GUEST", "RESIDENT"), results):
        result["lessons"].sort(key=lambda lesson: lesson["id"])
        result["placedCount"] = sum(not lesson.get("boQua") for lesson in result["lessons"])
        attach_override_metadata(data, result, phase)
    results[1]["teacherRepair"] = {**metrics, "pending": True, "changes": details}
    STATE["teacher_replacement_draft"] = {"baseline": baseline, "changes": details, "owner": owner}
    STATE["guestResult"], STATE["residentResult"] = results


def apply_replacement(data, username):
    """Apply approved choices to a working copy before the existing save flow."""
    draft = STATE.get("teacher_replacement_draft")
    if not draft:
        return
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    for item in draft["changes"]:
        sid, tid = item["sectionId"], item["toTeacherId"]
        section = data["sections"][sid]
        if section.get("chot") or section["teacher_id"] != item["fromTeacherId"]:
            raise ValueError("Phân công đã thay đổi. Hãy chạy lại xếp lịch.")
        if tid != section["teacher_id"]:
            if tid not in approved_teachers(data, section):
                raise ValueError("Giảng viên thay thế không còn đủ điều kiện. Hãy chạy lại xếp lịch.")
            windows = set(data["manual_teacher_windows"][tid])
            if not all(slot in windows for slot in range(item["toSlot"], item["toSlot"] + section["duration"])):
                raise ValueError("Giảng viên thay thế không còn rảnh đủ buổi học.")
            old = section["teacher_id"]
            section["teacher_id"], section["teacher_ids"] = tid, [tid]
            section["replacement_teacher_ids"] = list(dict.fromkeys(
                [t for t in section.get("replacement_teacher_ids", []) if t != tid] + [old]))
        data.setdefault("teacher_replacement_history", []).append({**item, "savedAt": now, "savedBy": username})

