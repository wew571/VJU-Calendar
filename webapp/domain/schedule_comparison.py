"""Read-only comparisons for one solve within the current dataset."""
from domain.automatic_schedule import _conflict_details
from domain.nhom_sinh_vien import cac_cap_can_ne
from domain.teacher_replacement import teacher_ids
import scheduler_core as sc


def grid_assignments(data, guest, resident):
    return {lesson["id"]: (tuple(lesson.get("teacherIds") or [lesson["teacherId"]]), lesson["slot"])
            for result in (guest, resident) for lesson in (result or {}).get("lessons", [])
            if lesson["id"] in data["sections"] and lesson.get("slot") is not None}


def compare_schedule(before, after, scope):
    """Assignments map section IDs to (teacher IDs, slot). Zero is a valid slot."""
    old, new = scope & before.keys(), scope & after.keys()
    both = old & new
    moved = {sid for sid in both if before[sid][1] != after[sid][1]}
    replaced = {sid for sid in both if set(before[sid][0]) != set(after[sid][0])}
    return {
        "total": len(scope), "beforePlaced": len(old), "placed": len(new),
        "waiting": sorted(scope - new), "lost": sorted(old - new),
        "added": sorted(new - old), "moved": sorted(moved), "replaced": sorted(replaced),
        "unchanged": sorted(both - moved - replaced),
    }


def _counts(data, grid, inside, pairs):
    # Cross-program clashes count against this run; wholly external ones do not.
    outside = {sid: row for sid, row in grid.items() if sid not in inside}
    all_errors = _conflict_details(data, grid, pairs)
    external = _conflict_details(data, outside, pairs) if outside else {}
    affected = {k: len(set(v) - set(external.get(k, ()))) for k, v in all_errors.items()}
    return affected, {k: len(external.get(k, ())) for k in all_errors}


def build_comparison(data, before, guest, resident, inside, scope, phase):
    sections = data["sections"]
    inside = {sid for sid in inside if sc.khoa_phai_xep(sections[sid])}
    after = grid_assignments(data, guest, resident)
    result = compare_schedule(before, after, inside)
    pairs = cac_cap_can_ne(data)
    result["beforeConflicts"], result["beforeOutsideConflicts"] = _counts(data, before, inside, pairs)
    result["conflicts"], result["outsideConflicts"] = _counts(data, after, inside, pairs)
    auto = (resident or {}).get("automaticSchedule") or {}
    reasons = {item["sectionId"]: item["reason"] for item in auto.get("waiting", [])}
    for part in (guest, resident):
        for row in (part or {}).get("unplaced", []):
            blockers = row.get("blockers") or []
            if blockers:
                reasons[row["id"]] = blockers[0].get("reason")

    # A previously unscheduled meeting can change teacher as it gets a slot.
    result["replaced"] = sorted(result["replaced"] + [
        sid for sid in result["added"] if set(teacher_ids(sections[sid])) != set(after[sid][0])
    ])
    missing = []
    changes = []
    unchanged = set(result["unchanged"])
    for sid in sorted(inside):
        s = sections[sid]
        old_ids, old_slot = before.get(sid, (teacher_ids(s), None))
        new_ids, new_slot = after.get(sid, (teacher_ids(s), None))
        if any(data["teachers"][t].get("placeholder") for t in new_ids):
            missing.append(sid)
        elif sid in unchanged:
            continue
        reason = reasons.get(sid) or ("MISSING_TEACHER" if missing and missing[-1] == sid else None)
        if new_slot is None and phase == "guest" and s["teacher_type"] == "RESIDENT":
            reason = "NEXT_PHASE"
        changes.append({"sectionId": sid, "duration": s["duration"], "classCode": s.get("class_code"), "courseName": s.get("course_name"),
                        "fromSlot": old_slot, "toSlot": new_slot, "reason": reason,
                        "fromTeacherIds": old_ids, "toTeacherIds": new_ids})
    result.update(phase=phase, scope=scope, missingTeachers=missing, changes=changes,
                  solverStatus=(guest if phase == "guest" else resident).get("status"),
                  testerMode=bool(auto.get("testerMode")),
                  canSave=bool(auto.get("canSave", True) and not result["waiting"]
                               and not missing and not any(result["conflicts"].values())))
    return result
