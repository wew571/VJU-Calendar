"""Assign a real lecturer to each eligible empty section in one CP-SAT solve."""

from collections import defaultdict

from ortools.sat.python import cp_model

import scheduler_core as sc
from domain.availability import valid_starts_from_slots
from domain.bo_qua import la_don_vi_dieu_phoi
from domain.nhom_sinh_vien import cac_cap_can_ne
from domain.teacher_replacement import teacher_ids
from domain.teachers import chuong_trinh_theo_gv


def unassigned_sections(data):
    """Empty single-lecturer sections managed by the school, including locked times."""
    teachers = data["teachers"]
    return [sid for sid, section in data["sections"].items()
            if sc.khoa_phai_xep(section) and not la_don_vi_dieu_phoi(data, section)
            and len(teacher_ids(section)) == 1
            and teachers.get(section["teacher_id"], {}).get("placeholder")]


def _candidate_tiers(data, mode):
    teachers = data["teachers"]
    by_course = defaultdict(set)
    for section in data["sections"].values():
        if section.get("course_id") is not None:
            by_course[section["course_id"]].update(teacher_ids(section))
    teacher_programs = chuong_trinh_theo_gv(data)
    result = {}
    for sid in unassigned_sections(data):
        section = data["sections"][sid]
        programs = {p.lower() for p in sc.section_program_names(data, section)}
        tiers = {tid: 0 for tid in section.get("replacement_teacher_ids", [])}
        if mode == "test":
            for tid in by_course[section.get("course_id")]:
                tiers.setdefault(tid, 1)
            for tid, values in teacher_programs.items():
                if programs & {p.lower() for p in values}:
                    tiers.setdefault(tid, 2)
        result[sid] = {tid: tier for tid, tier in tiers.items()
                       if tid in teachers and not teachers[tid].get("placeholder")
                       and teachers[tid].get("type") in ("GUEST", "RESIDENT")}
    return result


def assign_unassigned(data, visible_slots, fixed_slots, mode="confirmed", time_limit=10, *, section_ids=None):
    """Pure batch proposal. Fixed sections retain their slots; auto sections
    receive a feasible witness slot for assignment, without committing a time.
    Test mode permits generated windows and explicitly labeled program fallbacks.
    """
    if mode not in ("confirmed", "test"):
        raise ValueError("Chế độ phân công không hợp lệ.")
    sections, teachers = data["sections"], data["teachers"]
    params = data["params"]
    spd = params["slotsPerDay"]
    targets = unassigned_sections(data)
    if section_ids is not None:
        targets = [i for i in targets if i in section_ids]
    shared = {sid for group in sc.cac_nhom_hoc_chung(data) for sid in group}
    tiers = _candidate_tiers(data, mode)
    sources = {"declared", "generated"} if mode == "test" else {"declared"}
    busy, campus_days, existing_load, room_load = set(), defaultdict(set), defaultdict(int), defaultdict(int)
    room_counted = set()
    representatives = sc.dai_dien_hoc_chung(data)
    for sid, section in sections.items():
        if sc.khoa_phai_xep(section):
            for tid in teacher_ids(section):
                if not teachers.get(tid, {}).get("placeholder"):
                    existing_load[tid] += section["duration"]
        slot = visible_slots.get(sid)
        if slot is None:
            continue
        campus = sc.khu_vuc(section)
        for tid in teacher_ids(section):
            if teachers.get(tid, {}).get("placeholder"):
                continue
            busy.update((tid, q) for q in range(slot, slot + section["duration"]))
            if campus:
                campus_days[tid, slot // spd].add(campus)
        # A fixed empty section already occupies a room; assigning a lecturer
        # must not count the very same session a second time.
        if not sc.khoa_phai_xep(section) or (sid in targets and sid not in fixed_slots):
            continue
        key = representatives.get(sid, sid), slot
        if key not in room_counted:
            room_counted.add(key)
            for q in range(slot, slot + section["duration"]):
                room_load[section["room_type"], q] += 1

    student_pairs = set(cac_cap_can_ne(data))
    neighbors = defaultdict(set)
    for a, b in student_pairs:
        neighbors[a].add(b)
        neighbors[b].add(a)

    model = cp_model.CpModel()
    choices = {}
    teacher_busy = defaultdict(list)
    new_rooms = defaultdict(list)
    section_busy = defaultdict(list)
    campus_choices = defaultdict(list)
    placed, course_costs, load_costs = [], [], []
    reasons = {}
    for sid in targets:
        section = sections[sid]
        duration = section["duration"]
        campus = sc.khu_vuc(section)
        fixed = fixed_slots.get(sid)
        if sid in shared:
            reasons[sid] = "HOC_CHUNG"
            continue
        if section.get("chot") and fixed is None:
            reasons[sid] = "LOCKED_WITHOUT_TIME"
            continue
        options = []
        for tid, tier in sorted(tiers[sid].items()):
            if teachers[tid].get("availability_source") not in sources:
                continue
            windows = data.get("manual_teacher_windows", {}).get(tid, [])
            starts = set(valid_starts_from_slots(windows, duration, spd))
            starts &= set(sc.valid_starts(params["numDays"], spd, duration, teachers[tid]["type"]))
            blocks = sc.khoi_ca_hoc(section)
            if blocks:
                starts = {slot for slot in starts if sc._gon_trong_khoi(slot, duration, spd, blocks)}
            if fixed is not None:
                starts &= {fixed}
            for slot in sorted(starts):
                periods = range(slot, slot + duration)
                if any((tid, q) in busy for q in periods):
                    continue
                day = slot // spd
                if campus and campus_days[tid, day] - {campus}:
                    continue
                if fixed is None:
                    pool = params["ltPool" if section["room_type"] == "LT" else "labPool"]
                    if any(room_load[section["room_type"], q] >= pool for q in periods):
                        continue
                    if any(other in visible_slots and visible_slots[other] is not None
                           and not (other in targets and other not in fixed_slots)
                           and slot < visible_slots[other] + sections[other]["duration"]
                           and visible_slots[other] < slot + duration for other in neighbors[sid]):
                        continue
                b = model.NewBoolVar(f"assign_{sid}_{tid}_{slot}")
                choices[sid, tid, slot] = (b, tier)
                options.append(b)
                course_costs.append(tier * b)
                load_costs.append(existing_load[tid] * b)
                if campus:
                    campus_choices[tid, day, campus].append(b)
                for q in periods:
                    teacher_busy[tid, q].append(b)
                    if fixed is None:
                        new_rooms[section["room_type"], q].append(b)
                        section_busy[sid, q].append(b)
        if not options:
            reasons[sid] = "NO_AVAILABLE_CANDIDATE" if tiers[sid] else "NO_ELIGIBLE_TEACHER"
            continue
        p = model.NewBoolVar(f"placed_{sid}")
        model.Add(sum(options) == p)
        placed.append(p)

    for flags in teacher_busy.values():
        model.AddAtMostOne(flags)
    for (room, q), flags in new_rooms.items():
        pool = params["ltPool" if room == "LT" else "labPool"]
        model.Add(sum(flags) <= max(0, pool - room_load[room, q]))
    for a, b in student_pairs:
        if a not in targets or b not in targets:
            continue
        for q in range(params["numDays"] * spd):
            left, right = section_busy[a, q], section_busy[b, q]
            if left and right:
                model.Add(sum(left) + sum(right) <= 1)
    daily_campuses = defaultdict(list)
    for (tid, day, campus), flags in campus_choices.items():
        used = model.NewBoolVar(f"campus_{tid}_{day}_{campus}")
        model.AddMaxEquality(used, flags)
        daily_campuses[tid, day].append(used)
    for flags in daily_campuses.values():
        model.AddAtMostOne(flags)

    assignments = []
    status_name = "NO_CANDIDATES"
    if placed:
        # Cardinality first, then expertise tier, then existing workload.
        load_bound = (max(existing_load.values(), default=0) * len(targets)) + 1
        count_weight = (2 * len(targets) + 1) * load_bound
        model.Maximize(count_weight * sum(placed) - load_bound * sum(course_costs) - sum(load_costs))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = time_limit
        solver.parameters.num_search_workers = 4
        status = solver.Solve(model)
        status_name = solver.StatusName(status)
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            for (sid, tid, slot), (b, tier) in choices.items():
                if solver.Value(b):
                    assignments.append({"sectionId": sid, "teacherId": tid, "teacherName": teachers[tid]["name"],
                                        "classCode": sections[sid].get("class_code"), "courseName": sections[sid].get("course_name"),
                                        "slot": slot, "fixed": sid in fixed_slots, "tier": tier})
    assigned_ids = {a["sectionId"] for a in assignments}
    unresolved = [{"sectionId": sid, "classCode": sections[sid].get("class_code"),
                   "courseName": sections[sid].get("course_name"),
                   "reason": reasons.get(sid, "CONFLICT_OR_TIMEOUT")}
                  for sid in targets if sid not in assigned_ids]
    return {"mode": mode, "status": status_name, "total": len(targets), "assignedCount": len(assignments),
            "assignments": assignments, "unresolved": unresolved}
