"""Publish a repair as a preview and commit its assignment only on Save."""

import copy
import datetime
import uuid

import scheduler_core as sc
from domain.luoi import attach_override_metadata, buoi_tren_luoi
from domain.imported_conflict_repair import is_import_lock, repair_imported_conflicts
from domain.nhom_sinh_vien import cac_cap_can_ne
from domain.teacher_replacement import _conflicts, _other_conflicts, approved_teachers, repair_schedule, teacher_ids
from app_config import CONFIG
from state import STATE


def discard_replacement():
    draft = STATE.get("teacher_replacement_draft")
    if draft:
        STATE["guestResult"], STATE["residentResult"] = draft["baseline"]
        if "scopeBefore" in draft:
            STATE["pham_vi"] = draft["scopeBefore"]
        STATE["teacher_replacement_draft"] = None


def prepare_replacement(data, scope, owner, prior_slots=None, replace_teachers=True,
                        repair_imported=False, imported_test_mode=False):
    baseline = (STATE["guestResult"], STATE["residentResult"])
    pinned = {sid: override["slot"] for sid, override in STATE["overrides"].items()
              if override.get("slot") is not None}
    for sid, section in data["sections"].items():
        if sid not in STATE["bo_ghim"] and not section.get("time_assumed") and section.get("original_slot") is not None:
            pinned.setdefault(sid, section["original_slot"])
    for sid, slot in (prior_slots or {}).items():
        if sid not in scope and slot is not None:
            pinned.setdefault(sid, slot)
    time_limit = CONFIG["solver"]["teacherReplacementTimeLimitSeconds"]
    changes, metrics = {}, {}
    if replace_teachers:
        normal_changes, metrics = repair_schedule(data, baseline, scope, pinned,
            time_limit=time_limit / (2 if repair_imported else 1))
        changes.update(normal_changes or {})

    imported_changes = {}
    restored = set()
    if repair_imported:
        sections = data["sections"]
        original = {l["id"]: (teacher_ids(sections[l["id"]]), l["slot"])
                    for result in baseline for l in result["lessons"] if l["id"] in sections}
        occupancy = {**original, **{sid: (teacher_ids(sections[sid]), slot) for sid, slot in pinned.items()
                                    if sid in sections}}
        before_conflicts = _conflicts(data, occupancy)
        pairs = set(cac_cap_can_ne(data))
        before_students, before_rooms, before_campuses = _other_conflicts(data, occupancy, pairs)
        interim = {**occupancy, **changes}
        imported_changes, imported_metrics = repair_imported_conflicts(
            data, interim, scope, allow_replace=replace_teachers, test_mode=imported_test_mode,
            time_limit=time_limit / (2 if replace_teachers else 1))
        changes.update(imported_changes)
        final = {**occupancy, **changes}
        after_conflicts = _conflicts(data, final)
        after_students, after_rooms, after_campuses = _other_conflicts(data, final, pairs)
        # A pinned lesson dropped by the baseline because of an imported
        # conflict can be restored when that exact conflict has disappeared.
        affected = {sid for pair in before_conflicts - after_conflicts for sid in pair}
        still_conflicting = {sid for pair in after_conflicts for sid in pair}
        for sid in (affected & scope) - still_conflicting - set(original) - set(changes):
            if sid not in pinned:
                continue
            if any(sid in group for group in sc.cac_nhom_hoc_chung(data)):
                continue
            tids, slot = final[sid]
            if any((sections[sid]["room_type"], q) in after_rooms
                   for q in range(slot, slot + sections[sid]["duration"])):
                continue
            changes[sid] = (tids, slot)
            restored.add(sid)
        before_placed = sum(sc.khoa_phai_xep(sections[sid]) for sid in original)
        status = imported_metrics["importedRepairStatus"] if imported_changes else metrics.get("status", "NO_IMPROVEMENT")
        if imported_changes and metrics.get("status") == "FEASIBLE":
            status = "FEASIBLE"
        metrics.update(imported_metrics, importedRepairEnabled=True, importedRepairTestMode=imported_test_mode,
            beforePlaced=before_placed, afterPlaced=before_placed + len(set(changes) - set(original)),
            beforeTeacherConflicts=len(before_conflicts), afterTeacherConflicts=len(after_conflicts),
            beforeStudentConflicts=len(before_students), afterStudentConflicts=len(after_students),
            beforeRoomOverbookedSlots=len(before_rooms), afterRoomOverbookedSlots=len(after_rooms),
            beforeCampusConflicts=len(before_campuses), afterCampusConflicts=len(after_campuses),
            replacementCount=sum(tids != teacher_ids(sections[sid]) for sid, (tids, slot) in changes.items()),
            movedCount=sum(sid in occupancy and slot != occupancy[sid][1] for sid, (_, slot) in changes.items()),
            status=status)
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
                  "fromSlot": old["slot"] if old else pinned.get(sid), "toSlot": slot,
                  "importedRepair": sid in imported_changes, "restoredImported": sid in restored,
                  "importedRepairTestMode": imported_test_mode}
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
        if section["teacher_id"] != item["fromTeacherId"]:
            raise ValueError("Phân công đã thay đổi. Hãy chạy lại xếp lịch.")
        imported = item.get("importedRepair", False)
        if section.get("chot"):
            if item.get("restoredImported") and item["fromSlot"] == item["toSlot"] and tid == section["teacher_id"]:
                continue
            if not imported or not is_import_lock(section):
                raise ValueError("Lớp đã được chốt chính thức. Hãy chạy lại xếp lịch.")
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
        if imported:
            slot = item["toSlot"]
            teacher = data["teachers"][tid]
            sources = {"declared", "generated"} if item.get("importedRepairTestMode") else {"declared"}
            windows = set(data.get("manual_teacher_windows", {}).get(tid, []))
            if teacher.get("availability_source") not in sources or not all(
                q in windows for q in range(slot, slot + section["duration"])
            ):
                raise ValueError("Giảng viên không còn rảnh đủ buổi học đã đề xuất.")
            day, period = divmod(slot, data["params"]["slotsPerDay"])
            section["chot"] = {"at": now, "by": username, "note": "Xác nhận sửa xung đột lịch nhập từ Excel",
                "truoc": {"day": day, "periodStart": period + 1,
                           "periodEnd": period + section["duration"], "timeAssumed": False}}
            STATE["overrides"][sid] = {"slot": slot, "reason": "Đã xác nhận sửa xung đột lịch nhập từ Excel", "problem": None}
            STATE["bo_ghim"].discard(sid)
        data.setdefault("teacher_replacement_history", []).append({**item, "savedAt": now, "savedBy": username})

