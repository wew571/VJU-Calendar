"""Keep existing timetable commitments while adding conflict-free residents."""

import scheduler_core as sc
from domain.luoi import buoi_tren_luoi
from domain.teacher_replacement import _conflicts, _other_conflicts, teacher_ids


def _available(data, section, slot):
    params = data["params"]
    duration, spd = section["duration"], params["slotsPerDay"]
    windows = data["submissions"].get(section["id"]) or []
    blocks = sc.khoi_ca_hoc(section)
    starts = windows or sc.valid_starts(params["numDays"], spd, duration, "RESIDENT")
    return (section["id"] not in data["pending_section_ids"]
            and slot in sc.loc_theo_khoi_buoi(starts, duration, spd, blocks))


def protected_lessons(data, visible, scope, overrides, unpinned, prior, student_pairs, external_slots=None):
    """Freeze source commitments and compatible prior resident placements."""
    sections = data["sections"]
    slots = {sid: slot for sid, slot in visible.items() if slot is not None}
    fixed = {sid for sid in slots if sections[sid]["teacher_type"] == "GUEST" or sid not in scope
             or sid in overrides or (sid not in unpinned and not sections[sid].get("time_assumed")
                                     and sections[sid].get("original_slot") is not None)}
    # An explicitly unpinned in-scope resident is replaceable at the next solve.
    prior_ids = {lesson["id"] for lesson in (prior or {}).get("lessons", [])}
    occupancy = {sid: (teacher_ids(sections[sid]), slots[sid]) for sid in slots if sid in fixed or sid in prior_ids}
    occupancy.update({sid: (teacher_ids(sections[sid]), slot) for sid, slot in (external_slots or {}).items()})
    students, rooms, campuses = _other_conflicts(data, occupancy, student_pairs)
    clashes = {sid for pair in _conflicts(data, occupancy) | students for sid in pair}
    spd = data["params"]["slotsPerDay"]
    kept = set()
    for sid in (prior_ids & scope & slots.keys()) - fixed - clashes - unpinned:
        section, slot = sections[sid], slots[sid]
        if section["teacher_type"] != "RESIDENT" or not _available(data, section, slot):
            continue
        if any((section["room_type"], q) in rooms for q in range(slot, slot + section["duration"])):
            continue
        if any((tid, slot // spd) in campuses for tid in teacher_ids(section)):
            continue
        kept.add(sid)
    for group in sc.cac_nhom_hoc_chung(data):
        members = set(group)
        # Preserve an already fixed physical session as one unit. A previous
        # draft is kept only if all its members can be kept together.
        if members & fixed:
            fixed.update(members & slots.keys())
            kept.difference_update(members)
        elif not members <= kept:
            kept.difference_update(members)
    return [buoi_tren_luoi(data, sections[sid], slots[sid]) for sid in sorted(fixed | kept)], kept


def strict_merge_summary(data, fixed, guest, resident, scope, student_pairs):
    """Count scheduled inserts and remaining conflicts on the effective grid."""
    lessons = {l["id"]: l for l in fixed}
    for result in (guest, resident):
        lessons.update({l["id"]: l for l in result["lessons"]})
    occupancy = {sid: (tuple(l.get("teacherIds") or [l["teacherId"]]), l["slot"])
                 for sid, l in lessons.items()}
    students, rooms, campuses = _other_conflicts(data, occupancy, student_pairs)
    fixed_ids = {l["id"] for l in fixed}
    return {
        "keptResidentCount": sum(l["teacherType"] == "RESIDENT" and l["id"] in scope for l in fixed),
        "addedCount": sum(l["id"] in scope and l["id"] not in fixed_ids for l in resident["lessons"]),
        "waitingCount": sum(l["id"] in scope for l in resident["unplaced"]),
        "teacherConflicts": len(_conflicts(data, occupancy)), "studentConflicts": len(students),
        "roomOverbookedSlots": len(rooms), "campusConflicts": len(campuses),
    }
