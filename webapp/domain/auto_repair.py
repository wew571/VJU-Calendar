# -*- coding: utf-8 -*-
"""Draft-only auto-repair planner for imported/auto-scheduled timetable conflicts.

Never mutates `data` or writes to the database. Supports optional full-flow
stages on an isolated deepcopy:
  1. Auto-assign missing lecturers (`assign_unassigned`)
  2. Multi-start CP-SAT time repair with random seeds (default 30s budget)
  3. Optional fallback to GUEST lecturers for stuck RESIDENT sections

Manually locked (`chot` without `tuFile`), `manual`, and real overridden
sections are never moved or reassigned.
"""

from collections import Counter, defaultdict
import copy
import hashlib
import json
from time import monotonic
import uuid

from ortools.sat.python import cp_model

import scheduler_core as sc
from domain.automatic_schedule import _fallback_week_windows
from domain.availability import valid_starts_from_slots
from domain.bo_qua import la_don_vi_dieu_phoi
from domain.imported_conflict_repair import is_import_lock
from domain.nhom_sinh_vien import cac_cap_can_ne
from domain.teacher_assignment import assign_unassigned
from domain.teacher_replacement import _conflicts, _other_conflicts, teacher_ids
from domain.teachers import chuong_trinh_theo_gv
from domain.time_auto_schedule import _format_time_label, _valid_time

DEFAULT_TIME_LIMIT_SECONDS = 30
MAX_MULTI_START_ATTEMPTS = 6


def dataset_fingerprint(data, overrides=None):
    """Short deterministic hash to reject stale draft confirmations."""
    payload = {
        "sections": {
            str(sid): [
                sec.get("original_slot"),
                sec.get("time_assumed"),
                sec.get("time_source"),
                sec.get("teacher_ids") or [sec.get("teacher_id")],
                bool(sec.get("bo_qua")),
                sec.get("chot"),
            ]
            for sid, sec in sorted((data.get("sections") or {}).items())
        },
        "overrides": {
            str(sid): ov.get("slot")
            for sid, ov in sorted((overrides or {}).items())
            if isinstance(ov, dict)
        },
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _active_occupancy(data, visible_slots):
    occ = {}
    for sid, sec in data["sections"].items():
        if not sc.khoa_phai_xep(sec) or la_don_vi_dieu_phoi(data, sec):
            continue
        slot = (visible_slots or {}).get(sid)
        if _valid_time(data, sec, slot):
            occ[sid] = (teacher_ids(sec), slot)
    return occ


def _block_or_day_issues(data, occ):
    spd = data["params"]["slotsPerDay"]
    teachers = data["teachers"]
    issues = []
    for sid, (tids, slot) in sorted(occ.items()):
        sec = data["sections"][sid]
        blocks = sc.khoi_ca_hoc(sec)
        ok_blk = (not blocks) or sc._gon_trong_khoi(slot, sec["duration"], spd, blocks)
        day = slot // spd
        max_day = min(sc.max_day_index(teachers[t]["type"]) for t in tids if t in teachers)
        if not ok_blk or day > max_day:
            issues.append(sid)
    return issues


def summarize_conflicts(data, visible_slots=None):
    """Lightweight read-only conflict summary for active sections."""
    if not data or not data.get("sections"):
        return {
            "teachers": 0, "students": 0, "rooms": 0, "campuses": 0,
            "blockIssues": 0, "unscheduled": 0, "total": 0, "hasIssues": False,
        }
    if visible_slots is None:
        visible_slots = {
            sid: (None if sec.get("time_assumed") else sec.get("original_slot"))
            for sid, sec in data["sections"].items()
        }
    occ = _active_occupancy(data, visible_slots)
    pairs = set(cac_cap_can_ne(data))
    t_conf = _conflicts(data, occ)
    s_conf, r_conf, c_conf = _other_conflicts(data, occ, pairs)
    b_issues = _block_or_day_issues(data, occ)
    unsched = sum(
        1 for sid, sec in data["sections"].items()
        if sc.khoa_phai_xep(sec) and not la_don_vi_dieu_phoi(data, sec)
        and not _valid_time(data, sec, (visible_slots or {}).get(sid))
    )
    total = len(t_conf) + len(s_conf) + len(r_conf) + len(c_conf) + len(b_issues)
    return {
        "teachers": len(t_conf),
        "students": len(s_conf),
        "rooms": len(r_conf),
        "campuses": len(c_conf),
        "blockIssues": len(b_issues),
        "unscheduled": unsched,
        "total": total,
        "hasIssues": total > 0,
    }


def _classify_section(data, sid, overrides, visible_slots):
    sec = data["sections"][sid]
    if not sc.khoa_phai_xep(sec) or la_don_vi_dieu_phoi(data, sec):
        return "external"
    is_file_lock = is_import_lock(sec)
    ov = (overrides or {}).get(sid)
    if ov and ov.get("slot") is not None:
        # Import commit mirrors `chot.tuFile` rows into overrides with this exact reason;
        # treat those as movable import locks, not manual user pins.
        if not (is_file_lock and ov.get("reason") == "Giờ đã chốt trong file"):
            return "override"
    chot = sec.get("chot")
    if chot and not is_file_lock:
        return "manual_lock"
    slot = (visible_slots or {}).get(sid)
    has_time = (not sec.get("time_assumed")) and _valid_time(data, sec, slot)
    if not has_time:
        return "unscheduled"
    if is_file_lock or sec.get("time_source") == "auto":
        return "movable"
    return "manual_time"


def _set_working_teacher(working, sid, tid):
    sec = working["sections"][sid]
    teacher = working["teachers"][tid]
    sec["teacher_id"] = tid
    sec["teacher_ids"] = [tid]
    sec["teacher_type"] = teacher["type"]


def _apply_stage_assign_missing(working, working_visible, working_overrides, mode, time_limit):
    """Run existing `assign_unassigned` on the deepcopy and return teacher changes."""
    fixed_slots = {}
    for sid, sec in working["sections"].items():
        if not sc.khoa_phai_xep(sec) or la_don_vi_dieu_phoi(working, sec):
            continue
        cls = _classify_section(working, sid, working_overrides, working_visible)
        if cls in ("manual_lock", "override", "manual_time") and working_visible.get(sid) is not None:
            fixed_slots[sid] = working_visible[sid]
        elif is_import_lock(sec) and working_visible.get(sid) is not None:
            fixed_slots[sid] = working_visible[sid]

    report = assign_unassigned(working, working_visible, fixed_slots, mode=mode, time_limit=max(1, time_limit))
    changes = []
    for item in report.get("assignments", []):
        sid = item["sectionId"]
        new_tid = item["teacherId"]
        sec = working["sections"][sid]
        old_tid = sec["teacher_id"]
        old_t = working["teachers"].get(old_tid, {})
        new_t = working["teachers"].get(new_tid, {})
        _set_working_teacher(working, sid, new_tid)
        changes.append({
            "sectionId": sid,
            "classCode": sec.get("class_code"),
            "courseName": sec.get("course_name"),
            "oldTeacherId": old_tid,
            "oldTeacherName": old_t.get("name"),
            "newTeacherId": new_tid,
            "newTeacherName": new_t.get("name"),
            "newTeacherType": new_t.get("type"),
            "reason": "assign_missing",
            "tier": item.get("tier"),
        })
    return changes


def _solve_time_model(
    data,
    visible_slots,
    groups,
    movable_sids,
    target_sids,
    active_sids,
    accepted_sources,
    pairs,
    *,
    seed=0,
    time_limit=10,
):
    """Build and solve one CP-SAT attempt with the given random seed."""
    sections = data["sections"]
    teachers = data["teachers"]
    params = data["params"]
    spd = params["slotsPerDay"]
    max_slots = params["numDays"] * spd
    capacity = {"LT": params["ltPool"], "LAB": params["labPool"]}

    representative = sc.dai_dien_hoc_chung(data)
    teacher_fixed = Counter()
    room_fixed = Counter()
    campus_fixed = defaultdict(set)
    lesson_fixed = set()
    session_teachers = set()
    fixed_times = {}

    for sid, sec in sections.items():
        if sid in active_sids:
            continue
        slot = (visible_slots or {}).get(sid)
        if not _valid_time(data, sec, slot):
            continue
        fixed_times[sid] = (slot, sec["duration"])
        campus = sc.khu_vuc(sec)
        key = (representative.get(sid, sid), slot)
        periods = range(slot, slot + sec["duration"])
        if sc.khoa_phai_xep(sec) and key not in lesson_fixed:
            room_fixed.update((sec["room_type"], q) for q in periods)
            lesson_fixed.add(key)
        day = slot // spd
        for tid in teacher_ids(sec):
            if teachers.get(tid, {}).get("placeholder"):
                continue
            if (key, tid) not in session_teachers:
                teacher_fixed.update((tid, q) for q in periods)
                session_teachers.add((key, tid))
            if campus:
                campus_fixed[tid, day].add(campus)

    model = cp_model.CpModel()
    teacher_use = defaultdict(list)
    room_use = defaultdict(list)
    campus_use = defaultdict(list)
    variables = {}
    decisions = []
    objective = []
    reasons = {}

    n_all = len(active_sids) + 1
    w_excel = max_slots + 1
    w_stay = n_all * w_excel
    w_student_ok = n_all * w_stay
    w_place = n_all * w_student_ok

    for group in groups:
        members = tuple(sid for sid in group if sid in active_sids)
        if not members:
            continue
        sid0 = members[0]
        sec0 = sections[sid0]
        duration = sec0["duration"]
        room = sec0["room_type"]
        campuses = {sc.khu_vuc(sections[x]) for x in group} - {None, ""}
        if len(campuses) > 1:
            for x in members:
                reasons[x] = "SHARED_SESSION"
            continue
        campus = next(iter(campuses), None)

        old_slots = {visible_slots[x] for x in members if x in movable_sids}
        current_slot = next(iter(old_slots), None)
        rep = representative.get(sid0, sid0)

        member_opts = {}
        member_fail = {}
        for x in members:
            sx = sections[x]
            tids = teacher_ids(sx)
            opts = set()
            if x in movable_sids and current_slot is not None:
                opts.add(current_slot)
            missing_src = any(teachers[tid].get("availability_source") not in accepted_sources for tid in tids)
            if any(teachers.get(tid, {}).get("placeholder") for tid in tids):
                if not opts:
                    member_fail[x] = "MISSING_TEACHER"
            elif missing_src and "generated" not in accepted_sources:
                if not opts:
                    member_fail[x] = "NO_CONFIRMED_WINDOW"
            else:
                windows = (
                    _fallback_week_windows(data, sx, tids)
                    if missing_src
                    else set.intersection(
                        *(set(data.get("manual_teacher_windows", {}).get(tid, [])) for tid in tids)
                    )
                )
                blocks = sc.khoi_ca_hoc(sx)
                for slot in valid_starts_from_slots(windows, sx["duration"], spd):
                    if not _valid_time(data, sx, slot):
                        continue
                    if not missing_src and any(
                        teachers[tid].get("availability_source") == "generated"
                        and slot // spd > sc.max_day_index(teachers[tid]["type"])
                        for tid in tids
                    ):
                        continue
                    if blocks and not sc._gon_trong_khoi(slot, sx["duration"], spd, blocks):
                        continue
                    opts.add(slot)
                if not opts:
                    member_fail[x] = "NO_VALID_WINDOW"
            member_opts[x] = opts

        if member_fail:
            for x in members:
                reasons[x] = member_fail.get(x, "SHARED_SESSION")
            continue

        common_slots = sorted(set.intersection(*member_opts.values()))
        if not common_slots:
            for x in members:
                reasons[x] = "SHARED_SESSION" if len(members) > 1 else "NO_VALID_WINDOW"
            continue

        tids = set().union(*(teacher_ids(sections[x]) for x in members))
        flags = []
        feasible_starts = []
        for slot in common_slots:
            key = (rep, slot)
            periods = range(slot, slot + duration)
            day = slot // spd
            if any(
                teacher_fixed[tid, q] > int((key, tid) in session_teachers)
                for tid in tids
                for q in periods
            ):
                continue
            if campus and any(campus_fixed[tid, day] - {campus} for tid in tids):
                continue
            new_room = key not in lesson_fixed
            if new_room and any(room_fixed[room, q] >= capacity[room] for q in periods):
                continue

            flag = model.NewBoolVar(f"rep_{sid0}_{slot}")
            flags.append(flag)
            feasible_starts.append(slot)
            decisions.append((flag, slot, members))

            needed_teachers = {tid for tid in tids if (key, tid) not in session_teachers}
            for tid in needed_teachers:
                for q in periods:
                    teacher_use[tid, q].append(flag)
                if campus:
                    campus_use[tid, day, campus].append(flag)
            if new_room:
                for q in periods:
                    room_use[room, q].append(flag)

            stays = sum(1 for x in members if x in movable_sids and slot == visible_slots[x])
            keeps_excel = sum(sections[x].get("excel_preferred_slot") == slot for x in members)
            weight = len(members) * w_place + stays * w_stay + keeps_excel * w_excel + (max_slots - slot)
            objective.append(weight * flag)

        if not flags:
            for x in members:
                reasons[x] = "CONFLICT_OR_TIMEOUT"
            continue

        present = model.NewBoolVar(f"rep_on_{sid0}")
        start = model.NewIntVarFromDomain(
            cp_model.Domain.FromValues(feasible_starts), f"rep_start_{sid0}"
        )
        model.Add(sum(flags) == present)
        for flag, slot, _m in decisions[-len(flags):]:
            model.Add(start == slot).OnlyEnforceIf(flag)
        for x in members:
            variables[x] = (start, present, sections[x]["duration"], feasible_starts)

    for flags in teacher_use.values():
        model.AddAtMostOne(flags)
    for (room, period), flags in room_use.items():
        model.Add(sum(flags) <= max(0, capacity[room] - room_fixed[room, period]))
    campuses_by_day = defaultdict(list)
    for (tid, day, campus), flags in campus_use.items():
        used = model.NewBoolVar(f"rep_campus_{tid}_{day}_{campus}")
        model.AddMaxEquality(used, flags)
        campuses_by_day[tid, day].append(used)
    for flags in campuses_by_day.values():
        model.AddAtMostOne(flags)

    violations = sc._rang_buoc_nhom_sinh_vien(model, pairs, variables, fixed_times)
    if violations:
        objective.append(-w_student_ok * sum(violations))

    if not objective:
        return "NO_CANDIDATES", None, reasons

    model.Maximize(sum(objective))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(0.5, float(time_limit))
    solver.parameters.num_search_workers = 4
    solver.parameters.random_seed = int(seed)
    if seed > 0:
        solver.parameters.randomize_search = True
    status = solver.Solve(model)
    status_name = solver.StatusName(status)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return status_name, None, reasons

    placed_map = {}
    for flag, slot, members in decisions:
        if solver.Value(flag):
            for sid in members:
                placed_map[sid] = slot
    return status_name, placed_map, reasons


def _solution_score(data, visible_slots, active_sids, movable_sids, placed_map):
    """Lower tuple is better: hard conflicts, student clashes, dropped placed, waiting, moved."""
    after_vis = dict(visible_slots or {})
    moved_count = 0
    waiting_placed = 0
    waiting_total = 0
    for sid in active_sids:
        slot = placed_map.get(sid)
        if slot is None:
            after_vis[sid] = None
            waiting_total += 1
            if sid in movable_sids:
                waiting_placed += 1
        else:
            after_vis[sid] = slot
            if sid in movable_sids and slot != visible_slots[sid]:
                moved_count += 1
    summary = summarize_conflicts(data, after_vis)
    hard = summary["teachers"] + summary["campuses"] + summary["rooms"] + summary["blockIssues"]
    return (hard, summary["students"], waiting_placed, waiting_total, moved_count), summary


def _apply_stage_fallback_guest(
    working,
    working_visible,
    placed_map,
    active_sids,
    movable_sids,
    accepted_sources,
    mode,
    pairs,
):
    """Fallback stuck/unplaced RESIDENT sections to eligible GUEST lecturers (deepcopy only)."""
    sections = working["sections"]
    teachers = working["teachers"]
    params = working["params"]
    spd = params["slotsPerDay"]
    capacity = {"LT": params["ltPool"], "LAB": params["labPool"]}

    shared = {sid for group in sc.cac_nhom_hoc_chung(working) for sid in group}
    by_course = defaultdict(set)
    for sec in sections.values():
        if sec.get("course_id") is not None:
            by_course[sec["course_id"]].update(teacher_ids(sec))
    teacher_programs = chuong_trinh_theo_gv(working)

    # Current occupancy from placed_map + non-active visible slots
    current_vis = dict(working_visible or {})
    for sid in active_sids:
        current_vis[sid] = placed_map.get(sid)

    occ = _active_occupancy(working, current_vis)
    t_busy = set()
    c_days = defaultdict(set)
    room_load = Counter()
    existing_load = Counter()
    for sid, (tids, slot) in occ.items():
        sec = sections[sid]
        campus = sc.khu_vuc(sec)
        for tid in tids:
            if not teachers.get(tid, {}).get("placeholder"):
                existing_load[tid] += sec["duration"]
                t_busy.update((tid, q) for q in range(slot, slot + sec["duration"]))
                if campus:
                    c_days[tid, slot // spd].add(campus)
        for q in range(slot, slot + sec["duration"]):
            room_load[sec["room_type"], q] += 1

    # Target only active unplaced RESIDENT sections (single lecturer, non-shared)
    targets = [
        sid for sid in sorted(active_sids)
        if sid not in placed_map
        and sid not in shared
        and len(teacher_ids(sections[sid])) == 1
        and not teachers.get(sections[sid]["teacher_id"], {}).get("placeholder")
        and sections[sid].get("teacher_type") == "RESIDENT"
    ]
    if not targets:
        return []

    student_neighbors = defaultdict(set)
    for a, b in pairs:
        student_neighbors[a].add(b)
        student_neighbors[b].add(a)

    changes = []
    for sid in targets:
        sec = sections[sid]
        old_tid = sec["teacher_id"]
        old_t = teachers[old_tid]
        duration = sec["duration"]
        campus = sc.khu_vuc(sec)
        blocks = sc.khoi_ca_hoc(sec)
        programs = {p.lower() for p in sc.section_program_names(working, sec)}

        # Candidate GUEST lecturers ordered by tier then workload
        tiers = {}
        for tid in sec.get("replacement_teacher_ids", []):
            if tid in teachers and teachers[tid].get("type") == "GUEST" and not teachers[tid].get("placeholder"):
                tiers[tid] = 0
        if mode == "test":
            for tid in by_course[sec.get("course_id")]:
                if tid in teachers and teachers[tid].get("type") == "GUEST" and not teachers[tid].get("placeholder"):
                    tiers.setdefault(tid, 1)
            for tid, progs in teacher_programs.items():
                if tid in teachers and teachers[tid].get("type") == "GUEST" and not teachers[tid].get("placeholder"):
                    if programs & {p.lower() for p in progs}:
                        tiers.setdefault(tid, 2)

        old_slot = working_visible.get(sid) if sid in movable_sids else None
        best = None  # (student_clash, tier, load, not_same_slot, slot, tid)
        for tid, tier in sorted(tiers.items(), key=lambda kv: (kv[1], existing_load[kv[0]], kv[0])):
            if teachers[tid].get("availability_source") not in accepted_sources:
                continue
            windows = working.get("manual_teacher_windows", {}).get(tid, [])
            starts = set(valid_starts_from_slots(windows, duration, spd))
            starts &= set(sc.valid_starts(params["numDays"], spd, duration, "GUEST"))
            if blocks:
                starts = {s for s in starts if sc._gon_trong_khoi(s, duration, spd, blocks)}
            for slot in sorted(starts):
                periods = range(slot, slot + duration)
                day = slot // spd
                if any((tid, q) in t_busy for q in periods):
                    continue
                if campus and (c_days[tid, day] - {campus}):
                    continue
                if any(room_load[sec["room_type"], q] >= capacity[sec["room_type"]] for q in periods):
                    continue
                s_clash = sum(
                    1 for other in student_neighbors[sid]
                    if current_vis.get(other) is not None
                    and slot < current_vis[other] + sections[other]["duration"]
                    and current_vis[other] < slot + duration
                )
                key = (s_clash, tier, existing_load[tid], 0 if slot == old_slot else 1, slot, tid)
                if best is None or key < best:
                    best = key
                if s_clash == 0 and tier == 0 and slot == old_slot:
                    break

        if best is None:
            continue
        _s_clash, tier, _load, _not_same, new_slot, new_tid = best
        new_t = teachers[new_tid]
        _set_working_teacher(working, sid, new_tid)
        placed_map[sid] = new_slot
        current_vis[sid] = new_slot
        periods = range(new_slot, new_slot + duration)
        t_busy.update((new_tid, q) for q in periods)
        if campus:
            c_days[new_tid, new_slot // spd].add(campus)
        for q in periods:
            room_load[sec["room_type"], q] += 1
        existing_load[new_tid] += duration
        changes.append({
            "sectionId": sid,
            "classCode": sec.get("class_code"),
            "courseName": sec.get("course_name"),
            "oldTeacherId": old_tid,
            "oldTeacherName": old_t.get("name"),
            "newTeacherId": new_tid,
            "newTeacherName": new_t.get("name"),
            "newTeacherType": "GUEST",
            "reason": "fallback_guest",
            "tier": tier,
        })
    return changes


def plan_auto_repair_draft(
    data,
    visible_slots,
    overrides=None,
    mode="confirmed",
    time_limit=DEFAULT_TIME_LIMIT_SECONDS,
    assign_missing_teachers=False,
    fallback_guest_teachers=False,
):
    """Build a non-destructive repair preview draft using multi-start CP-SAT.

    Moves ONLY unlocked `chot.tuFile` and `time_source == 'auto'` sections
    (keeping `chot` manual locks, `manual` times, and real `overrides` fixed).
    Optionally assigns missing lecturers first and/or falls back stuck RESIDENT
    sections to eligible GUEST lecturers — all strictly on an isolated deepcopy.
    """
    if mode not in ("confirmed", "test"):
        raise ValueError("Chế độ sửa tự động không hợp lệ.")
    time_limit = max(5, min(60, int(time_limit)))
    start_time = monotonic()
    deadline = start_time + time_limit

    working = copy.deepcopy(data)
    working_overrides = copy.deepcopy(overrides or {})
    working_visible = dict(visible_slots or {})
    base_fp = dataset_fingerprint(data, overrides)
    before_summary = summarize_conflicts(data, visible_slots)
    accepted_sources = {"declared", "generated"} if mode == "test" else {"declared"}
    pairs = cac_cap_can_ne(working)

    # Stage 1 (optional): auto-assign missing lecturers on the isolated deepcopy
    teacher_changes = []
    if assign_missing_teachers:
        assign_budget = max(2, min(8, (deadline - monotonic()) * 0.25))
        teacher_changes.extend(
            _apply_stage_assign_missing(working, working_visible, working_overrides, mode, assign_budget)
        )

    sections = working["sections"]
    spd = working["params"]["slotsPerDay"]
    kinds = {sid: _classify_section(working, sid, working_overrides, working_visible) for sid in sections}
    groups = [tuple(sorted(g)) for g in sc.cac_nhom_hoc_chung(working)]
    grouped = {sid for g in groups for sid in g}
    groups.extend((sid,) for sid in sorted(set(sections) - grouped))

    movable_sids = set()
    target_sids = set()
    skipped = []
    skip_reasons = {
        "manual_lock": "Người dùng đã chốt tay",
        "override": "Đã ghim tay trên lưới",
        "manual_time": "Giờ nhập thủ công",
    }

    for group in groups:
        g_kinds = {sid: kinds[sid] for sid in group}
        if all(k == "external" for k in g_kinds.values()):
            continue
        if any(k in ("manual_lock", "override", "manual_time") for k in g_kinds.values()):
            for sid in group:
                k = g_kinds[sid]
                if k in skip_reasons:
                    skipped.append({
                        "sectionId": sid,
                        "classCode": sections[sid].get("class_code"),
                        "courseName": sections[sid].get("course_name"),
                        "reason": skip_reasons[k],
                    })
                elif k == "movable":
                    skipped.append({
                        "sectionId": sid,
                        "classCode": sections[sid].get("class_code"),
                        "courseName": sections[sid].get("course_name"),
                        "reason": "Học chung với lớp đã chốt/ghim tay",
                    })
            continue
        active = [sid for sid in group if g_kinds[sid] in ("movable", "unscheduled")]
        if not active:
            continue
        slots = {working_visible.get(sid) for sid in active if g_kinds[sid] == "movable"}
        if len(slots) > 1:
            for sid in active:
                skipped.append({
                    "sectionId": sid,
                    "classCode": sections[sid].get("class_code"),
                    "courseName": sections[sid].get("course_name"),
                    "reason": "Nhóm học chung đang lệch giờ nhau",
                })
            continue
        for sid in active:
            if g_kinds[sid] == "movable":
                movable_sids.add(sid)
            else:
                target_sids.add(sid)

    active_sids = movable_sids | target_sids
    if not active_sids and not teacher_changes:
        return {
            "draftId": uuid.uuid4().hex[:12],
            "mode": mode,
            "status": "NO_TARGETS",
            "baseFingerprint": base_fp,
            "timeLimitSeconds": time_limit,
            "elapsedSeconds": round(monotonic() - start_time, 2),
            "attempts": 0,
            "timeoutMessage": None,
            "beforeConflicts": before_summary,
            "afterConflicts": before_summary,
            "afterConflictsKeepPlaced": before_summary,
            "teacherChangeCount": 0, "teacherChanges": [],
            "movedCount": 0, "moved": [],
            "scheduledCount": 0, "scheduled": [],
            "waitingCount": 0, "waiting": [],
            "skippedCount": len(skipped), "skipped": skipped,
            "canConfirm": False,
        }

    # Stage 2: multi-start CP-SAT with random_seed within the remaining budget
    best_placed = None
    best_score = None
    best_status = "NO_CANDIDATES"
    best_reasons = {}
    attempts = 0
    for seed in range(MAX_MULTI_START_ATTEMPTS):
        remaining = deadline - monotonic()
        if attempts > 0 and remaining < 1.0:
            break
        per_attempt = min(max(1.5, remaining), 10.0) if seed < MAX_MULTI_START_ATTEMPTS - 1 else max(1.0, remaining)
        attempts += 1
        status_name, placed_map, reasons = _solve_time_model(
            working, working_visible, groups, movable_sids, target_sids,
            active_sids, accepted_sources, pairs, seed=seed, time_limit=per_attempt,
        )
        if best_reasons == {}:
            best_reasons = reasons
        if status_name == "NO_CANDIDATES":
            best_status = status_name
            best_reasons = reasons
            break
        if placed_map is None:
            if best_placed is None:
                best_status = status_name
            continue
        score, summary = _solution_score(working, working_visible, active_sids, movable_sids, placed_map)
        if best_score is None or score < best_score:
            best_score = score
            best_placed = placed_map
            best_status = status_name
            best_reasons = reasons
        # Early exit once completely clean
        if score[0] == 0 and score[1] == 0 and score[3] == 0:
            break

    if best_placed is None:
        best_placed = {}

    # Stage 3 (optional): fallback stuck/unplaced RESIDENT sections to GUEST lecturers
    if fallback_guest_teachers:
        teacher_changes.extend(
            _apply_stage_fallback_guest(
                working, working_visible, best_placed, active_sids,
                movable_sids, accepted_sources, mode, pairs,
            )
        )

    moved = []
    scheduled = []
    waiting = []
    after_visible = dict(working_visible)
    after_visible_keep = dict(working_visible)

    for sid in sorted(active_sids):
        sec = sections[sid]
        new_slot = best_placed.get(sid)
        if new_slot is None:
            after_visible[sid] = None
            waiting.append({
                "sectionId": sid,
                "classCode": sec.get("class_code"),
                "courseName": sec.get("course_name"),
                "reason": best_reasons.get(sid, "CONFLICT_OR_TIMEOUT"),
                "wasPlaced": sid in movable_sids,
                "oldTimeLabel": _format_time_label(working_visible[sid], sec["duration"], spd)[3] if sid in movable_sids else None,
            })
            continue

        after_visible[sid] = new_slot
        after_visible_keep[sid] = new_slot
        day, p_start, p_end, label = _format_time_label(new_slot, sec["duration"], spd)
        if sid in movable_sids:
            old_slot = working_visible[sid]
            if new_slot != old_slot:
                _od, _op1, _op2, old_label = _format_time_label(old_slot, sec["duration"], spd)
                moved.append({
                    "sectionId": sid,
                    "classCode": sec.get("class_code"),
                    "courseName": sec.get("course_name"),
                    "oldSlot": old_slot,
                    "oldTimeLabel": old_label,
                    "slot": new_slot,
                    "day": day,
                    "periodStart": p_start,
                    "periodEnd": p_end,
                    "timeLabel": label,
                    "wasImportLock": is_import_lock(sec),
                })
        else:
            scheduled.append({
                "sectionId": sid,
                "classCode": sec.get("class_code"),
                "courseName": sec.get("course_name"),
                "slot": new_slot,
                "day": day,
                "periodStart": p_start,
                "periodEnd": p_end,
                "timeLabel": label,
            })

    after_summary = summarize_conflicts(working, after_visible)
    after_keep_summary = summarize_conflicts(working, after_visible_keep)
    elapsed = round(monotonic() - start_time, 2)
    can_confirm = bool(teacher_changes or moved or scheduled or any(w["wasPlaced"] for w in waiting))

    timeout_msg = None
    if best_status in ("UNKNOWN", "NO_CANDIDATES") and not best_placed and not teacher_changes:
        timeout_msg = (
            f"Đã thử {attempts} lượt trong {elapsed}s (giới hạn {time_limit}s) "
            "nhưng không tìm được phương án phù hợp. Hãy kiểm tra giờ rảnh giảng viên hoặc bật thêm tùy chọn phân công/fallback."
        )
    elif elapsed >= time_limit * 0.95 and (after_summary["total"] > 0 or waiting):
        timeout_msg = (
            f"Đã chạm giới hạn {time_limit}s sau {attempts} lượt thử (giữ nghiệm tốt nhất): "
            f"vẫn còn {after_summary['total']} xung đột và {len(waiting)} lớp chưa xếp được."
        )

    return {
        "draftId": uuid.uuid4().hex[:12],
        "mode": mode,
        "status": best_status,
        "baseFingerprint": base_fp,
        "timeLimitSeconds": time_limit,
        "elapsedSeconds": elapsed,
        "attempts": attempts,
        "timeoutMessage": timeout_msg,
        "beforeConflicts": before_summary,
        "afterConflicts": after_summary,
        "afterConflictsKeepPlaced": after_keep_summary,
        "teacherChangeCount": len(teacher_changes),
        "teacherChanges": teacher_changes,
        "movedCount": len(moved),
        "moved": moved,
        "scheduledCount": len(scheduled),
        "scheduled": scheduled,
        "waitingCount": len(waiting),
        "waiting": waiting,
        "skippedCount": len(skipped),
        "skipped": skipped,
        "canConfirm": can_confirm,
    }
