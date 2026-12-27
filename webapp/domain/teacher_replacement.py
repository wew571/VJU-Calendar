"""Repair teacher conflicts after both scheduling phases, without mutating input.

Only explicitly approved replacements with declared availability are eligible.
The first solve keeps existing times; the second may move related auto classes.
"""

from collections import defaultdict
from itertools import combinations
from time import monotonic

from ortools.sat.python import cp_model

import scheduler_core as sc
from domain.teaching_weeks import overlap, split_rows
from domain.availability import valid_starts_from_slots
from domain.nhom_sinh_vien import cac_cap_can_ne


def teacher_ids(section):
    return tuple(section.get("teacher_ids") or [section["teacher_id"]])


def approved_teachers(data, section):
    original = section["teacher_id"]
    teachers = data["teachers"]
    return [tid for tid in section.get("replacement_teacher_ids", [])
            if tid != original and tid in teachers
            and not teachers[tid].get("placeholder")
            and teachers[tid].get("type") == section["teacher_type"]
            and teachers[tid].get("availability_source") == "declared"
            and data.get("manual_teacher_windows", {}).get(tid)]


def _overlap(a, b, sections):
    return overlap(sections[a[0]], sections[b[0]]) and a[1] < b[1] + sections[b[0]]["duration"] and b[1] < a[1] + sections[a[0]]["duration"]


def _conflicts(data, assignment):
    sections = data["sections"]
    return {(a, b) for a, b in combinations(sorted(assignment), 2)
            if sc.khoa_phai_xep(sections[a]) and sc.khoa_phai_xep(sections[b])
            and set(assignment[a][0]) & set(assignment[b][0])
            and not sc.cung_nhom_hoc_chung(data, a, b)
            and _overlap((a, assignment[a][1]), (b, assignment[b][1]), sections)}


def _other_conflicts(data, assignment, student_pairs):
    students, rooms, campuses = set(), {}, set()
    for w, rows in split_rows(data, assignment):
        pairs, load, places = _weekly_conflicts(data, rows, student_pairs)
        students.update(pairs)
        for k, value in load.items():
            rooms[k] = max(value, rooms.get(k, 0))
        campuses.update(places)
    return students, rooms, campuses


def _weekly_conflicts(data, assignment, student_pairs):
    sections = data["sections"]
    params = data["params"]
    students = {(a, b) for a, b in student_pairs if a in assignment and b in assignment
                and _overlap((a, assignment[a][1]), (b, assignment[b][1]), sections)}
    rooms, campuses = defaultdict(int), defaultdict(set)
    representatives = sc.dai_dien_hoc_chung(data)
    counted = set()
    for sid, (tids, slot) in assignment.items():
        section = sections[sid]
        if not sc.khoa_phai_xep(section):
            continue
        campus = sc.khu_vuc(section)
        if campus:
            for tid in tids:
                campuses[tid, slot // params["slotsPerDay"]].add(campus)
        key = representatives.get(sid, sid), slot
        if key not in counted:
            counted.add(key)
            for period in range(slot, slot + section["duration"]):
                rooms[section["room_type"], period] += 1
    overbooked = {key: count - params["ltPool" if key[0] == "LT" else "labPool"]
                  for key, count in rooms.items()
                  if count > params["ltPool" if key[0] == "LT" else "labPool"]}
    return students, overbooked, {key for key, values in campuses.items() if len(values) > 1}


def _starts(data, section, tid, previous_slot, pinned, expand):
    sid = section["id"]
    duration = section["duration"]
    params = data["params"]
    spd = params["slotsPerDay"]
    original = tid == section["teacher_id"]
    declared = data.get("manual_teacher_windows", {}).get(tid, [])
    valid = set(sc.valid_starts(params["numDays"], spd, duration, section["teacher_type"]))
    if original and not declared:
        if previous_slot is not None and not expand:
            starts = [previous_slot]
        else:
            starts = list(data.get("submissions", {}).get(sid) or [])
            if not starts and section["teacher_type"] == "RESIDENT" and sid not in data.get("pending_section_ids", []):
                starts = valid
    else:
        starts = valid_starts_from_slots(declared, duration, spd)
    # A baseline assignment is already accepted by the existing solver. Keep it
    # available even if its original teacher's declaration has since been pinned.
    starts = set(starts) & valid
    blocks = sc.khoi_ca_hoc(section)
    if blocks:
        starts = {slot for slot in starts if sc._gon_trong_khoi(slot, duration, spd, blocks)}
    if original and previous_slot is not None:
        starts.add(previous_slot)
    if sid in pinned:
        starts &= {pinned[sid]}
    elif previous_slot is not None and not expand:
        starts &= {previous_slot}
    return sorted(starts)


def repair_schedule(data, results, scope, pinned, time_limit=10):
    """Return a validated repair or None, plus before/after metrics.

    `results` are the two phase results, `scope` contains mutable section IDs,
    and `pinned` contains effective fixed times, including omitted fixed lessons.
    """
    start_time = monotonic()
    sections = data["sections"]
    baseline = {lesson["id"]: (teacher_ids(sections[lesson["id"]]), lesson["slot"])
                for result in results for lesson in (result or {}).get("lessons", [])
                if lesson["id"] in sections}
    occupancy = dict(baseline)
    for sid, slot in pinned.items():
        if sid in sections and slot is not None:
            occupancy[sid] = (teacher_ids(sections[sid]), slot)
    baseline_conflicts = _conflicts(data, occupancy)
    pairs = set(cac_cap_can_ne(data))
    baseline_students, baseline_rooms, baseline_campuses = _other_conflicts(data, occupancy, pairs)
    placed_count = sum(sc.khoa_phai_xep(sections[sid]) for sid in baseline)
    metrics = {"beforePlaced": placed_count, "afterPlaced": placed_count,
               "sameTimePlaced": placed_count, "expandedAttempted": False,
               "beforeTeacherConflicts": len(baseline_conflicts),
               "afterTeacherConflicts": len(baseline_conflicts),
               "beforeStudentConflicts": len(baseline_students), "afterStudentConflicts": len(baseline_students),
               "beforeRoomOverbookedSlots": len(baseline_rooms), "afterRoomOverbookedSlots": len(baseline_rooms),
               "beforeCampusConflicts": len(baseline_campuses), "afterCampusConflicts": len(baseline_campuses),
               "replacementCount": 0, "movedCount": 0, "status": "NO_IMPROVEMENT"}
    shared = {sid for group in sc.cac_nhom_hoc_chung(data) for sid in group}
    mutable = {sid for sid in scope if sid in sections and sid not in shared
               and sc.khoa_phai_xep(sections[sid]) and not sections[sid].get("chot")
               and len(teacher_ids(sections[sid])) == 1
               and not data["teachers"][sections[sid]["teacher_id"]].get("placeholder")}
    candidates = {sid: {sections[sid]["teacher_id"], *approved_teachers(data, sections[sid])}
                  for sid in mutable}
    affected = (mutable - set(baseline)) | {sid for pair in baseline_conflicts for sid in pair if sid in mutable}
    if not affected:
        metrics.update(status="NO_REPAIR_NEEDED", elapsedSeconds=round(monotonic() - start_time, 3))
        return None, metrics
    # Follow shared candidate/assigned teachers to allow chains of substitutions.
    related = set()
    remaining = set(mutable)
    while remaining:
        component = {remaining.pop()}
        teachers = set(candidates[next(iter(component))])
        while True:
            more = {sid for sid in remaining if candidates[sid] & teachers}
            if not more:
                break
            component.update(more)
            remaining.difference_update(more)
            teachers.update(tid for sid in more for tid in candidates[sid])
        if affected & component and any(len(candidates[sid]) > 1 for sid in component):
            related.update(component)
    if not related or not any(len(candidates[sid]) > 1 for sid in related):
        metrics.update(status="NO_APPROVED_CANDIDATES", elapsedSeconds=round(monotonic() - start_time, 3))
        return None, metrics

    best = None
    best_score = (0, 0)
    for expand in (False, True):
        remaining = time_limit - (monotonic() - start_time)
        if remaining <= 0:
            break
        if expand:
            metrics["expandedAttempted"] = True
        solution = _solve(data, occupancy, related, candidates, pinned,
                          pairs, expand, remaining / (1 if expand else 2))
        if solution is None:
            continue
        changed, status = solution
        combined = {**occupancy, **changed}
        conflicts = _conflicts(data, combined)
        # Existing immutable defects may remain, but no new teacher conflict is accepted.
        if conflicts - baseline_conflicts:
            continue
        students, rooms, campuses = _other_conflicts(data, combined, pairs)
        if students - baseline_students or campuses - baseline_campuses or any(
            excess > baseline_rooms.get(key, 0) for key, excess in rooms.items()
        ):
            continue
        recovered = len(set(changed) - set(baseline))
        resolved = len(baseline_conflicts - conflicts)
        substitutions = [sid for sid, (tids, _) in changed.items() if tids != teacher_ids(sections[sid])]
        if (recovered, resolved) <= best_score:
            continue
        best, best_score = changed, (recovered, resolved)
        if not expand:
            metrics["sameTimePlaced"] = placed_count + recovered
        metrics.update(afterPlaced=placed_count + recovered, afterTeacherConflicts=len(conflicts),
                       afterStudentConflicts=len(students), afterRoomOverbookedSlots=len(rooms),
                       afterCampusConflicts=len(campuses),
                       replacementCount=len(substitutions), status=status, expanded=expand,
                       movedCount=sum(sid in baseline and slot != baseline[sid][1]
                                      for sid, (_, slot) in changed.items()))
        if not ((affected & related) - set(changed)) and not any(set(pair) & related for pair in conflicts):
            break
    metrics["elapsedSeconds"] = round(monotonic() - start_time, 3)
    return best, metrics


def _solve(data, occupancy, related, candidates, pinned, student_pairs,
           expand, limit):
    started = monotonic()
    sections = data["sections"]
    spd = data["params"]["slotsPerDay"]
    fixed = {sid: value for sid, value in occupancy.items() if sid not in related}
    fixed_students = defaultdict(list)
    for a, b in student_pairs:
        if a in related and b in fixed:
            fixed_students[a].append((b, fixed[b][1]))
        elif b in related and a in fixed:
            fixed_students[b].append((a, fixed[a][1]))
    fixed_teacher, fixed_room, fixed_campus = set(), defaultdict(int), defaultdict(set)
    seen_rooms = set()
    representatives = sc.dai_dien_hoc_chung(data)
    for sid, (tids, slot) in fixed.items():
        s = sections[sid]
        if not sc.khoa_phai_xep(s):
            continue
        campus = sc.khu_vuc(s)
        for tid in tids:
            fixed_teacher.update((tid, q) for q in range(slot, slot + s["duration"]))
            if campus:
                fixed_campus[tid, slot // spd].add(campus)
        room_key = (representatives.get(sid, sid), slot)
        if room_key not in seen_rooms:
            seen_rooms.add(room_key)
            for q in range(slot, slot + s["duration"]):
                fixed_room[s["room_type"], q] += 1

    model = cp_model.CpModel()
    choices = {}
    teacher_busy = defaultdict(list)
    room_busy = defaultdict(list)
    section_busy = defaultdict(list)
    campus_busy = defaultdict(list)
    placed, replacements, moved = [], [], []
    for sid in sorted(related):
        s = sections[sid]
        old_slot = occupancy.get(sid, (None, None))[1]
        options = []
        for tid in sorted(candidates[sid]):
            for slot in _starts(data, s, tid, old_slot, pinned, expand):
                periods = range(slot, slot + s["duration"])
                campus = sc.khu_vuc(s)
                day = slot // spd
                if any((tid, q) in fixed_teacher for q in periods):
                    continue
                if campus and fixed_campus[tid, day] - {campus}:
                    continue
                pool = data["params"]["ltPool" if s["room_type"] == "LT" else "labPool"]
                if any(fixed_room[s["room_type"], q] >= pool for q in periods):
                    continue
                if any(_overlap((sid, slot), (f, fs), sections)
                       and (sid not in occupancy or not _overlap((sid, old_slot), (f, fs), sections))
                       for f, fs in fixed_students[sid]):
                    continue
                b = model.NewBoolVar(f"choose_{sid}_{tid}_{slot}")
                choices[sid, tid, slot] = b
                options.append(b)
                if tid != s["teacher_id"]:
                    replacements.append(b)
                if old_slot is not None and slot != old_slot:
                    moved.append(b)
                if campus:
                    campus_busy[tid, day, campus].append(b)
                for q in periods:
                    teacher_busy[tid, q].append(b)
                    room_busy[s["room_type"], q].append(b)
                    section_busy[sid, q].append(b)
        p = model.NewBoolVar(f"placed_{sid}")
        model.Add(sum(options) == p)
        if sid in occupancy:
            model.Add(p == 1)
        placed.append(p)

    for flags in teacher_busy.values():
        model.AddAtMostOne(flags)
    for (room, slot), flags in room_busy.items():
        pool = data["params"]["ltPool" if room == "LT" else "labPool"]
        model.Add(sum(flags) <= max(0, pool - fixed_room[room, slot]))
    for a, b in student_pairs:
        if a not in related or b not in related:
            continue
        if a in occupancy and b in occupancy and _overlap((a, occupancy[a][1]), (b, occupancy[b][1]), sections):
            continue
        for q in range(data["params"]["numDays"] * spd):
            left, right = section_busy[a, q], section_busy[b, q]
            if left and right:
                model.Add(sum(left) + sum(right) <= 1)
    campus_days = defaultdict(list)
    new_trip_terms = []
    for (tid, day, campus), flags in campus_busy.items():
        used = model.NewBoolVar(f"campus_{tid}_{day}_{campus}")
        model.AddMaxEquality(used, flags)
        campus_days[tid, day].append(used)
        if campus not in fixed_campus[tid, day]:
            new_trip_terms.append(used)
    for flags in campus_days.values():
        model.AddAtMostOne(flags)
    n = len(related) + 1
    trip_weight = len(new_trip_terms) + 1
    model.Maximize(trip_weight * (n * n * sum(placed) - n * sum(replacements) - sum(moved))
                   - sum(new_trip_terms))
    remaining = limit - (monotonic() - started)
    if remaining <= 0:
        return None
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = remaining
    solver.parameters.num_search_workers = 4
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    return {sid: ((tid,), slot) for (sid, tid, slot), b in choices.items() if solver.Value(b)}, solver.StatusName(status)
