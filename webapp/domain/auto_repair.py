# -*- coding: utf-8 -*-
"""Draft-only auto-repair planner for imported/auto-scheduled timetable conflicts.

Never mutates `data` or writes to the database. Produces a preview draft that
moves ONLY unlocked `chot.tuFile` (import-locked) and `time_source == 'auto'`
sections, plus fills eligible unscheduled sections. Manually locked (`chot`
without `tuFile`), `manual`, and overridden sections are never moved.
"""

from collections import Counter, defaultdict
import hashlib
import json
import uuid

from ortools.sat.python import cp_model

import scheduler_core as sc
from domain.availability import valid_starts_from_slots
from domain.bo_qua import la_don_vi_dieu_phoi
from domain.imported_conflict_repair import is_import_lock
from domain.nhom_sinh_vien import cac_cap_can_ne
from domain.teacher_replacement import _conflicts, _other_conflicts, teacher_ids
from domain.time_auto_schedule import _format_time_label, _valid_time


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
        and (sec.get("time_assumed") or sec.get("original_slot") is None)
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


def plan_auto_repair_draft(
    data,
    visible_slots,
    overrides=None,
    mode="confirmed",
    time_limit=15,
):
    """Build a non-destructive repair preview draft using CP-SAT.

    Moves ONLY unlocked `chot.tuFile` and `time_source == 'auto'` sections
    (keeping `chot` manual locks, `manual` times, and `overrides` fixed), and
    attempts to place eligible unscheduled sections.
    """
    if mode not in ("confirmed", "test"):
        raise ValueError("Chế độ sửa tự động không hợp lệ.")

    sections = data["sections"]
    teachers = data["teachers"]
    params = data["params"]
    spd = params["slotsPerDay"]
    max_slots = params["numDays"] * spd
    capacity = {"LT": params["ltPool"], "LAB": params["labPool"]}
    accepted_sources = {"declared", "generated"} if mode == "test" else {"declared"}

    before_occ = _active_occupancy(data, visible_slots)
    pairs = cac_cap_can_ne(data)
    before_summary = summarize_conflicts(data, visible_slots)

    # Classify every section
    kinds = {sid: _classify_section(data, sid, overrides, visible_slots) for sid in sections}
    groups = [tuple(sorted(g)) for g in sc.cac_nhom_hoc_chung(data)]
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
        # Only move/schedule if all active members are movable or unscheduled
        active = [sid for sid in group if g_kinds[sid] in ("movable", "unscheduled")]
        if not active:
            continue
        slots = {visible_slots.get(sid) for sid in active if g_kinds[sid] == "movable"}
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
    if not active_sids:
        return {
            "draftId": uuid.uuid4().hex[:12],
            "mode": mode,
            "status": "NO_TARGETS",
            "baseFingerprint": dataset_fingerprint(data, overrides),
            "beforeConflicts": before_summary,
            "afterConflicts": before_summary,
            "afterConflictsKeepPlaced": before_summary,
            "movedCount": 0, "moved": [],
            "scheduledCount": 0, "scheduled": [],
            "waitingCount": 0, "waiting": [],
            "skippedCount": len(skipped), "skipped": skipped,
            "canConfirm": False,
        }

    # Build fixed obstacle reservations from all non-active sections with valid visible slots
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
                # Always allow staying at the imported/auto slot (even if teacher free form omits it)
                opts.add(current_slot)
            if any(teachers.get(tid, {}).get("placeholder") for tid in tids):
                if not opts:
                    member_fail[x] = "MISSING_TEACHER"
            elif any(teachers[tid].get("availability_source") not in accepted_sources for tid in tids):
                if not opts:
                    member_fail[x] = "NO_CONFIRMED_WINDOW"
            else:
                windows = set.intersection(
                    *(set(data.get("manual_teacher_windows", {}).get(tid, [])) for tid in tids)
                )
                blocks = sc.khoi_ca_hoc(sx)
                for slot in valid_starts_from_slots(windows, sx["duration"], spd):
                    if not _valid_time(data, sx, slot):
                        continue
                    if any(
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

    # Hard constraints: zero teacher double-booking, room pool overflow, or same-day campus split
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

    # Soft student-group non-overlap (prefer zero clashes without dropping classes needlessly)
    violations = sc._rang_buoc_nhom_sinh_vien(model, pairs, variables, fixed_times)
    if violations:
        objective.append(-w_student_ok * sum(violations))

    if not objective:
        return {
            "draftId": uuid.uuid4().hex[:12],
            "mode": mode,
            "status": "NO_CANDIDATES",
            "baseFingerprint": dataset_fingerprint(data, overrides),
            "beforeConflicts": before_summary,
            "afterConflicts": before_summary,
            "afterConflictsKeepPlaced": before_summary,
            "movedCount": 0, "moved": [],
            "scheduledCount": 0, "scheduled": [],
            "waitingCount": len(active_sids),
            "waiting": [
                {
                    "sectionId": sid,
                    "classCode": sections[sid].get("class_code"),
                    "courseName": sections[sid].get("course_name"),
                    "reason": reasons.get(sid, "CONFLICT_OR_TIMEOUT"),
                    "wasPlaced": sid in movable_sids,
                }
                for sid in sorted(active_sids)
            ],
            "skippedCount": len(skipped), "skipped": skipped,
            "canConfirm": False,
        }

    model.Maximize(sum(objective))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_search_workers = 4
    status = solver.Solve(model)
    status_name = solver.StatusName(status)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {
            "draftId": uuid.uuid4().hex[:12],
            "mode": mode,
            "status": status_name,
            "baseFingerprint": dataset_fingerprint(data, overrides),
            "beforeConflicts": before_summary,
            "afterConflicts": before_summary,
            "afterConflictsKeepPlaced": before_summary,
            "movedCount": 0, "moved": [],
            "scheduledCount": 0, "scheduled": [],
            "waitingCount": 0, "waiting": [],
            "skippedCount": len(skipped), "skipped": skipped,
            "canConfirm": False,
        }

    placed_map = {}
    for flag, slot, members in decisions:
        if solver.Value(flag):
            for sid in members:
                placed_map[sid] = slot

    moved = []
    scheduled = []
    waiting = []
    after_visible = dict(visible_slots or {})
    after_visible_keep = dict(visible_slots or {})

    for sid in sorted(active_sids):
        sec = sections[sid]
        new_slot = placed_map.get(sid)
        if new_slot is None:
            after_visible[sid] = None
            waiting.append({
                "sectionId": sid,
                "classCode": sec.get("class_code"),
                "courseName": sec.get("course_name"),
                "reason": reasons.get(sid, "CONFLICT_OR_TIMEOUT"),
                "wasPlaced": sid in movable_sids,
                "oldTimeLabel": _format_time_label(visible_slots[sid], sec["duration"], spd)[3] if sid in movable_sids else None,
            })
            continue

        after_visible[sid] = new_slot
        after_visible_keep[sid] = new_slot
        day, p_start, p_end, label = _format_time_label(new_slot, sec["duration"], spd)
        if sid in movable_sids:
            old_slot = visible_slots[sid]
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

    after_summary = summarize_conflicts(data, after_visible)
    after_keep_summary = summarize_conflicts(data, after_visible_keep)
    can_confirm = bool(moved or scheduled or any(w["wasPlaced"] for w in waiting))

    return {
        "draftId": uuid.uuid4().hex[:12],
        "mode": mode,
        "status": status_name,
        "baseFingerprint": dataset_fingerprint(data, overrides),
        "beforeConflicts": before_summary,
        "afterConflicts": after_summary,
        "afterConflictsKeepPlaced": after_keep_summary,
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
