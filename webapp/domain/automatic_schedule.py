"""Plan guest and resident classes together, with optional Excel times."""

from collections import Counter, defaultdict
from time import monotonic

from ortools.sat.python import cp_model

import scheduler_core as sc
from domain.availability import valid_starts_from_slots
from domain.imported_conflict_repair import is_import_lock
from domain.nhom_sinh_vien import cac_cap_can_ne
from domain.teacher_replacement import _conflicts, _other_conflicts, approved_teachers, teacher_ids


def _conflict_details(data, assignments, pairs):
    students, rooms, campuses = _other_conflicts(data, assignments, pairs)
    return {"teachers": _conflicts(data, assignments), "students": students,
            "rooms": rooms, "campuses": campuses}


def conflict_counts(data, assignments, pairs):
    return {kind: len(details) for kind, details in _conflict_details(data, assignments, pairs).items()}


def _valid_time(data, section, slot):
    params = data["params"]
    return (slot is not None and 0 <= slot < params["numDays"] * params["slotsPerDay"]
            and slot % params["slotsPerDay"] + section["duration"] <= params["slotsPerDay"])


def _options(data, section, tester_mode, allow_replace):
    current = teacher_ids(section)
    if any(data["teachers"][tid].get("placeholder") for tid in current):
        return set(), "MISSING_TEACHER"
    params = data["params"]
    spd, duration = params["slotsPerDay"], section["duration"]
    options = set()
    original = section.get("original_slot")
    # A recorded assignment can stay at its existing time even when a teacher's
    # free-time form excludes the periods they are already scheduled to teach.
    if not section.get("time_assumed") and _valid_time(data, section, original):
        options.add((original, current))
    teams = [current]
    if allow_replace and len(current) == 1:
        teams.extend((tid,) for tid in approved_teachers(data, section))
    sources = {"declared", "generated"} if tester_mode else {"declared"}
    has_windows = False
    for team in teams:
        accepted = sources if team == current else {"declared"}
        if any(data["teachers"][tid].get("availability_source") not in accepted for tid in team):
            continue
        windows = set.intersection(*(set(data.get("manual_teacher_windows", {}).get(tid, [])) for tid in team))
        has_windows = True
        blocks = sc.khoi_ca_hoc(section)
        for slot in valid_starts_from_slots(windows, duration, spd):
            if not _valid_time(data, section, slot):
                continue
            if any(data["teachers"][tid].get("availability_source") == "generated"
                   and slot // spd > sc.max_day_index(data["teachers"][tid]["type"]) for tid in team):
                continue
            if blocks and not sc._gon_trong_khoi(slot, duration, spd, blocks):
                continue
            options.add((slot, team))
    return options, "NO_VALID_WINDOW" if has_windows else "NO_CONFIRMED_WINDOW"


def plan_automatic_schedule(data, scope, baseline_slots, tester_mode=False, time_limit=20):
    started = monotonic()
    sections, params = data["sections"], data["params"]
    spd = params["slotsPerDay"]
    capacity = {"LT": params["ltPool"], "LAB": params["labPool"]}
    pairs = cac_cap_can_ne(data)
    baseline = {sid: (teacher_ids(sections[sid]), slot) for sid, slot in baseline_slots.items()
                if _valid_time(data, sections[sid], slot)}
    manual = {sid for sid in scope if sections[sid].get("chot") and not is_import_lock(sections[sid])}
    fixed = {sid: assignment for sid, assignment in baseline.items() if sid not in scope or sid in manual}
    mutable = scope - manual
    excel = {sid: s.get("excel_preferred_slot", s.get("original_slot") if is_import_lock(s) else None)
             for sid, s in sections.items() if sid in scope}
    groups = [tuple(sorted(group)) for group in sc.cac_nhom_hoc_chung(data)]
    grouped = {sid for group in groups for sid in group}
    groups.extend((sid,) for sid in sorted(mutable - grouped))
    representative = sc.dai_dien_hoc_chung(data)
    teacher_fixed, room_fixed = Counter(), Counter()
    campus_fixed = defaultdict(set)
    lesson_fixed = set()
    session_teachers = set()
    # Immutable lessons reserve resources even when they already clash.
    for sid, (tids, slot) in fixed.items():
        section = sections[sid]
        if not sc.khoa_phai_xep(section):
            continue
        campus = sc.khu_vuc(section)
        key = representative.get(sid, sid), slot
        periods = range(slot, slot + section["duration"])
        if key not in lesson_fixed:
            room_fixed.update((section["room_type"], q) for q in periods)
            lesson_fixed.add(key)
        for tid in tids:
            if (key, tid) not in session_teachers:
                teacher_fixed.update((tid, q) for q in periods)
                session_teachers.add((key, tid))
            if campus:
                campus_fixed[tid, slot // spd].add(campus)

    model = cp_model.CpModel()
    teacher_use, room_use, campus_use = defaultdict(list), defaultdict(list), defaultdict(list)
    variables, decisions = {}, []
    reasons = dict.fromkeys(manual - fixed.keys(), "INVALID_MANUAL_TIME")
    n = len(scope) + 1
    objective = []
    for group in groups:
        members = tuple(sid for sid in group if sid in mutable)
        if not members:
            continue
        sid = members[0]
        section = sections[sid]
        duration, room = section["duration"], section["room_type"]
        campuses = {sc.khu_vuc(sections[x]) for x in group} - {None, ""}
        if len(campuses) > 1:
            reasons.update(dict.fromkeys(members, "SHARED_SESSION"))
            continue
        campus = next(iter(campuses), None)
        required_slots = {fixed[x][1] for x in group if x in fixed}
        member_options = {}
        for x in members:
            options, reason = _options(data, sections[x], tester_mode, len(group) == 1)
            member_options[x] = options
            reasons[x] = "CONSTRAINTS" if options else reason
        if len(group) == 1:
            options = [(slot, {sid: tids}) for slot, tids in sorted(member_options[sid])]
        else:
            common = set.intersection(*({slot for slot, _ in opts} for opts in member_options.values()))
            options = [(slot, {x: teacher_ids(sections[x]) for x in members}) for slot in sorted(common)]
            if not common or len(required_slots) > 1:
                for x in members:
                    reasons[x] = "SHARED_SESSION"

        flags, starts = [], set()
        for slot, teams in options:
            if required_slots and required_slots != {slot}:
                continue
            key = representative.get(sid, sid), slot
            periods = range(slot, slot + duration)
            tids = set().union(*teams.values())
            needed_teachers = {tid for tid in tids if (key, tid) not in session_teachers}
            day = slot // spd
            if any(teacher_fixed[tid, q] > int((key, tid) in session_teachers)
                   for tid in tids for q in periods):
                continue
            if campus and any(campus_fixed[tid, day] - {campus} for tid in tids):
                continue
            new_room = key not in lesson_fixed
            if new_room and any(room_fixed[room, q] >= capacity[room] for q in periods):
                continue
            flag = model.NewBoolVar(f"session_{sid}_{slot}_{len(flags)}")
            flags.append(flag)
            starts.add(slot)
            decisions.append((flag, slot, teams))
            for tid in needed_teachers:
                for q in periods:
                    teacher_use[tid, q].append(flag)
                if campus:
                    campus_use[tid, day, campus].append(flag)
            if new_room:
                for q in periods:
                    room_use[room, q].append(flag)
            keeps_excel = sum(excel[x] == slot for x in members)
            keeps_teacher = sum(teams[x] == teacher_ids(sections[x]) for x in members)
            keeps_current = sum(x in baseline and baseline[x][1] == slot for x in members)
            # Each tier outweighs the best total of all tiers below it.
            weight = len(members) * n**3 + keeps_excel * n**2 + keeps_teacher * n + keeps_current
            objective.append(weight * flag)
        if flags:
            present = model.NewBoolVar(f"placed_{sid}")
            start = model.NewIntVarFromDomain(cp_model.Domain.FromValues(sorted(starts)), f"start_{sid}")
            model.Add(sum(flags) == present)
            for flag, slot, _teams in decisions[-len(flags):]:
                model.Add(start == slot).OnlyEnforceIf(flag)
            for x in members:
                variables[x] = (start, present, sections[x]["duration"], sorted(starts))

    for flags in teacher_use.values():
        model.AddAtMostOne(flags)
    for (room, period), flags in room_use.items():
        model.Add(sum(flags) <= capacity[room] - room_fixed[room, period])
    campuses_by_day = defaultdict(list)
    for (tid, day, campus), flags in campus_use.items():
        used = model.NewBoolVar(f"campus_{tid}_{day}_{campus}")
        model.AddMaxEquality(used, flags)
        campuses_by_day[tid, day].append(used)
    for flags in campuses_by_day.values():
        model.AddAtMostOne(flags)
    fixed_times = {sid: (slot, sections[sid]["duration"]) for sid, (_, slot) in fixed.items()}
    # The regular two-phase solver treats these as soft. A one-click candidate
    # may leave a class waiting, but must never add a student overlap.
    for violation in sc._rang_buoc_nhom_sinh_vien(model, pairs, variables, fixed_times):
        model.Add(violation == 0)

    model.Maximize(sum(objective))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_search_workers = 4
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, {"solverStatus": solver.StatusName(status)}
    assignments = dict(fixed)
    for flag, slot, teams in decisions:
        if solver.Value(flag):
            assignments.update({sid: (tids, slot) for sid, tids in teams.items()})

    before = conflict_counts(data, baseline, pairs)
    after = _conflict_details(data, assignments, pairs)
    fixed_errors = _conflict_details(data, fixed, pairs)
    outside_errors = _conflict_details(data, {sid: a for sid, a in fixed.items() if sid not in scope}, pairs)
    if after != fixed_errors:
        raise RuntimeError("Kết quả tự động phát sinh xung đột ngoài các lịch cố định.")
    waiting = sorted(scope - assignments.keys())
    unassigned = sorted(sid for sid in scope & assignments.keys()
                        if any(data["teachers"][tid].get("placeholder") for tid in assignments[sid][0]))
    split_groups = [list(group) for group in groups if scope.intersection(group)
                    and len({assignments[sid][1] for sid in group if sid in assignments}) > 1]
    changed = sorted(sid for sid in mutable & assignments.keys() if assignments[sid] != baseline.get(sid))
    return assignments, {
        "total": len(scope), "beforePlaced": len(scope & baseline.keys()),
        "placed": len(scope & assignments.keys()), "beforeConflicts": before,
        "conflicts": {kind: len(errors) for kind, errors in after.items()},
        "outsideConflicts": {kind: len(errors) for kind, errors in outside_errors.items()},
        "excelKept": sum(slot is not None and assignments.get(sid, (None, None))[1] == slot
                         for sid, slot in excel.items()),
        "excelTotal": sum(slot is not None for slot in excel.values()),
        "moved": sum(sid in baseline and baseline[sid][1] != assignments[sid][1] for sid in changed),
        "replaced": sum(assignments[sid][0] != teacher_ids(sections[sid]) for sid in changed),
        "waiting": [{"sectionId": sid, "classCode": sections[sid].get("class_code"),
                     "courseName": sections[sid].get("course_name"), "reason": reasons.get(sid, "CONSTRAINTS")}
                    for sid in waiting],
        "unassigned": unassigned, "splitGroups": split_groups,
        "canSave": bool(scope) and not (waiting or unassigned or split_groups)
                   and after == outside_errors and not tester_mode,
        "testerMode": tester_mode, "solverStatus": solver.StatusName(status),
        "elapsedSeconds": round(monotonic() - started, 2),
    }
