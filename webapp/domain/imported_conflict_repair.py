"""Minimize conflicts in imported, automatically locked lessons.

Keep every existing lesson. Unchanged imported times may retain pre-existing
conflicts, so an unsolvable conflict never prevents repairing other classes.
"""

from collections import defaultdict
from itertools import combinations
from time import monotonic

from ortools.sat.python import cp_model

import scheduler_core as sc
from domain.availability import valid_starts_from_slots
from domain.nhom_sinh_vien import cac_cap_can_ne
from domain.teacher_replacement import _conflicts, _other_conflicts, _overlap, approved_teachers, teacher_ids


def is_import_lock(section):
    return bool((section.get("chot") or {}).get("tuFile"))


def repair_imported_conflicts(data, occupancy, scope, allow_replace=False, test_mode=False, time_limit=10):
    """Return changed imported assignments only, and conflict metrics.

    A section locked by a person, a shared session, or a co-taught section is
    immutable. The other side of its conflict can still be repaired.
    """
    start_time = monotonic()
    sections = data["sections"]
    params = data["params"]
    spd = params["slotsPerDay"]
    conflicts = _conflicts(data, occupancy)
    shared = {sid for group in sc.cac_nhom_hoc_chung(data) for sid in group}
    related = {sid for pair in conflicts for sid in pair
               if sid in scope and is_import_lock(sections[sid]) and sid not in shared
               and len(teacher_ids(sections[sid])) == 1
               and not data["teachers"][sections[sid]["teacher_id"]].get("placeholder")}
    info = {"eligibleImportedCount": len(related), "importedMovedCount": 0,
            "importedResolvedConflicts": 0, "importedRepairStatus": "NO_ELIGIBLE_IMPORTED_CONFLICT"}
    if not related:
        return {}, info

    fixed = {sid: value for sid, value in occupancy.items() if sid not in related}
    student_pairs = set(cac_cap_can_ne(data))
    old_students, old_rooms, old_campuses = _other_conflicts(data, occupancy, student_pairs)
    fixed_teacher, fixed_room, total_room, fixed_campus = set(), defaultdict(int), defaultdict(int), defaultdict(set)
    representatives = sc.dai_dien_hoc_chung(data)
    seen = set()
    for sid, (tids, slot) in occupancy.items():
        section = sections[sid]
        if not sc.khoa_phai_xep(section):
            continue
        key = representatives.get(sid, sid), slot
        if key not in seen:
            seen.add(key)
            for q in range(slot, slot + section["duration"]):
                total_room[section["room_type"], q] += 1
                if sid in fixed:
                    fixed_room[section["room_type"], q] += 1
        if sid not in fixed:
            continue
        campus = sc.khu_vuc(section)
        for tid in tids:
            fixed_teacher.update((tid, q) for q in range(slot, slot + section["duration"]))
            if campus:
                fixed_campus[tid, slot // spd].add(campus)

    fixed_neighbors = defaultdict(list)
    for a, b in student_pairs - old_students:
        if a in related and b in fixed:
            fixed_neighbors[a].append((b, fixed[b][1]))
        elif b in related and a in fixed:
            fixed_neighbors[b].append((a, fixed[a][1]))

    model = cp_model.CpModel()
    choices, unchanged = {}, {}
    teacher_busy, room_busy, section_busy, campus_busy = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    moved, replacements, touched = [], [], []
    sources = {"declared", "generated"} if test_mode else {"declared"}
    for sid in sorted(related):
        section = sections[sid]
        old_tid, old_slot = occupancy[sid][0][0], occupancy[sid][1]
        duration, campus = section["duration"], sc.khu_vuc(section)
        options = {(old_tid, old_slot)}
        candidate_ids = {old_tid}
        if allow_replace:
            candidate_ids.update(approved_teachers(data, section))
        for tid in candidate_ids:
            teacher = data["teachers"][tid]
            if teacher.get("availability_source") not in sources:
                continue
            windows = data.get("manual_teacher_windows", {}).get(tid, [])
            starts = set(valid_starts_from_slots(windows, duration, spd))
            starts &= set(sc.valid_starts(params["numDays"], spd, duration, teacher["type"]))
            blocks = sc.khoi_ca_hoc(section)
            if blocks:
                starts = {slot for slot in starts if sc._gon_trong_khoi(slot, duration, spd, blocks)}
            for slot in starts:
                periods = range(slot, slot + duration)
                if any((tid, q) in fixed_teacher for q in periods):
                    continue
                if campus and fixed_campus[tid, slot // spd] - {campus}:
                    continue
                if any(_overlap((sid, slot), (other, old), sections) for other, old in fixed_neighbors[sid]):
                    continue
                options.add((tid, slot))

        flags = []
        for tid, slot in sorted(options):
            flag = model.NewBoolVar(f"import_{sid}_{tid}_{slot}")
            choices[sid, tid, slot] = flag
            flags.append(flag)
            same = tid == old_tid and slot == old_slot
            if same:
                unchanged[sid] = flag
            else:
                touched.append(flag)
                if tid != old_tid:
                    replacements.append(flag)
                if slot != old_slot:
                    moved.append(flag)
            if campus:
                campus_busy[tid, slot // spd, campus].append((flag, same))
            for q in range(slot, slot + duration):
                teacher_busy[tid, q].append((flag, same))
                room_busy[section["room_type"], q].append(flag)
                section_busy[sid, q].append(flag)
        model.AddExactlyOne(flags)

    # Existing collisions are permitted only when both lessons are unchanged.
    for options in teacher_busy.values():
        new = [flag for flag, same in options if not same]
        if not new:
            continue
        model.AddAtMostOne(new)
        for flag, same in options:
            if same:
                model.Add(sum(new) + flag <= 1)
    for (room, q), flags in room_busy.items():
        pool = params["ltPool" if room == "LT" else "labPool"]
        model.Add(sum(flags) <= max(pool, total_room[room, q]) - fixed_room[room, q])
    for a, b in student_pairs - old_students:
        if a in related and b in related:
            for q in range(params["numDays"] * spd):
                if section_busy[a, q] and section_busy[b, q]:
                    model.Add(sum(section_busy[a, q]) + sum(section_busy[b, q]) <= 1)
    campus_by_day = defaultdict(list)
    for (tid, day, campus), flags in campus_busy.items():
        campus_by_day[tid, day].append((campus, flags))
    for campuses in campus_by_day.values():
        for (_, left), (_, right) in combinations(campuses, 2):
            for a, same_a in left:
                for b, same_b in right:
                    if not (same_a and same_b):
                        model.AddAtMostOne(a, b)

    residual = []
    for a, b in sorted(conflicts):
        if a in related and b in related:
            both = model.NewBoolVar(f"conflict_{a}_{b}")
            model.Add(both <= unchanged[a])
            model.Add(both <= unchanged[b])
            model.Add(both >= unchanged[a] + unchanged[b] - 1)
            residual.append(both)
        elif a in related or b in related:
            residual.append(unchanged[a if a in related else b])
    # Remove as many conflicts as possible, then keep existing lecturers and
    # minimize the total number of imported rows changed.
    n = len(related) + 1
    model.Minimize(n ** 3 * sum(residual) + n ** 2 * sum(replacements) + n * sum(touched) + sum(moved))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(0.01, time_limit - (monotonic() - start_time))
    solver.parameters.num_search_workers = 4
    status = solver.Solve(model)
    info["importedRepairStatus"] = solver.StatusName(status)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {}, info
    changes = {sid: ((tid,), slot) for (sid, tid, slot), flag in choices.items()
               if solver.Value(flag) and occupancy[sid] != ((tid,), slot)}
    after = {**occupancy, **changes}
    after_conflicts = _conflicts(data, after)
    students, rooms, campuses = _other_conflicts(data, after, student_pairs)
    if (after_conflicts - conflicts or students - old_students or campuses - old_campuses
            or any(excess > old_rooms.get(key, 0) for key, excess in rooms.items())):
        info["importedRepairStatus"] = "VALIDATION_REJECTED"
        return {}, info
    resolved = len(conflicts - after_conflicts)
    if not resolved:
        info["importedRepairStatus"] = "NO_IMPROVEMENT"
        return {}, info
    info.update(importedMovedCount=sum(slot != occupancy[sid][1] for sid, (_, slot) in changes.items()),
                importedResolvedConflicts=resolved)
    return changes, info
