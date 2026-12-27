# -*- coding: utf-8 -*-
"""Gap-filling CP-SAT auto time scheduler for unscheduled sections on Manual Entry.

Places unscheduled sections into conflict-free slots while leaving all fixed,
locked, and manually overridden sections completely untouched.
"""

from collections import Counter, defaultdict
from time import monotonic

from domain.schedule_repair_scope import repair_candidates

from ortools.sat.python import cp_model

import scheduler_core as sc
from domain.availability import valid_starts_from_slots
from domain.bo_qua import la_don_vi_dieu_phoi
from domain.nhom_sinh_vien import cac_cap_can_ne
from domain.teacher_replacement import teacher_ids
from domain.time_rules import overlaps
from state import DAY_LABELS_VN


def _valid_time(data, section, slot):
    params = data["params"]
    spd = params["slotsPerDay"]
    return (
        slot is not None
        and 0 <= slot < params["numDays"] * spd
        and slot % spd + section["duration"] <= spd
    )


def _is_unscheduled(data, sid, overrides):
    section = data["sections"].get(sid)
    if section is None:
        return False
    if not sc.khoa_phai_xep(section) or la_don_vi_dieu_phoi(data, section):
        return False
    ov = (overrides or {}).get(sid)
    if ov and ov.get("slot") is not None:
        return False
    return bool(section.get("time_assumed") or section.get("original_slot") is None)


def unscheduled_sections(data, overrides=None, section_ids=None):
    """Return sorted eligible unscheduled section IDs, expanded across hoc_chung peers."""
    if section_ids is None:
        candidates = list(data["sections"].keys())
    else:
        candidates = [sid for sid in section_ids if sid in data["sections"]]

    targets = {sid for sid in candidates if _is_unscheduled(data, sid, overrides)}
    if not targets:
        return []

    for group in sc.cac_nhom_hoc_chung(data):
        if targets.intersection(group):
            for peer in group:
                if _is_unscheduled(data, peer, overrides):
                    targets.add(peer)
    return sorted(targets)


def _build_fixed_resources(data, visible_slots, excluded_sids):
    """Collect hard resource reservations from all non-target sections with a visible slot."""
    sections = data["sections"]
    teachers = data["teachers"]
    spd = data["params"]["slotsPerDay"]
    representative = sc.dai_dien_hoc_chung(data)

    teacher_fixed = Counter()
    room_fixed = Counter()
    campus_fixed = defaultdict(set)
    lesson_fixed = set()
    session_teachers = set()
    fixed_times = {}

    for sid, section in sections.items():
        if sid in excluded_sids:
            continue
        slot = (visible_slots or {}).get(sid)
        if not _valid_time(data, section, slot):
            continue
        fixed_times[sid] = (slot, section["duration"])
        campus = sc.khu_vuc(section)
        key = (representative.get(sid, sid), slot)
        periods = range(slot, slot + section["duration"])

        if sc.khoa_phai_xep(section) and key not in lesson_fixed:
            room_fixed.update((section["room_type"], q) for q in periods)
            lesson_fixed.add(key)

        day = slot // spd
        for tid in teacher_ids(section):
            if teachers.get(tid, {}).get("placeholder"):
                continue
            if (key, tid) not in session_teachers:
                teacher_fixed.update((tid, q) for q in periods)
                session_teachers.add((key, tid))
            if campus:
                campus_fixed[tid, day].add(campus)

    return teacher_fixed, campus_fixed, room_fixed, lesson_fixed, session_teachers, fixed_times


def _candidate_slots_for_section(
    data,
    section,
    mode,
    *,
    anchor_slot=None,
    exempt_teachers=(),
    enforce_blocks_on_anchor=False,
):
    """Return (valid_starts_set, failure_reason_or_None) for one section."""
    teachers = data["teachers"]
    tids = teacher_ids(section)
    if any(teachers.get(tid, {}).get("placeholder") for tid in tids):
        return set(), "MISSING_TEACHER"

    params = data["params"]
    spd = params["slotsPerDay"]
    duration = section["duration"]
    accepted = {"declared", "generated"} if mode == "test" else {"declared"}
    exempt = set(exempt_teachers)

    if anchor_slot is not None:
        if not _valid_time(data, section, anchor_slot):
            return set(), "NO_VALID_WINDOW"
        if enforce_blocks_on_anchor:
            blocks = sc.khoi_ca_hoc(section)
            if blocks and not sc._gon_trong_khoi(anchor_slot, duration, spd, blocks):
                return set(), "NO_VALID_WINDOW"
        non_exempt = [tid for tid in tids if tid not in exempt]
        if not non_exempt:
            return {anchor_slot}, None
        if any(teachers[tid].get("availability_source") not in accepted for tid in non_exempt):
            return set(), "NO_CONFIRMED_WINDOW"
        windows = set.intersection(
            *(set(data.get("manual_teacher_windows", {}).get(tid, [])) for tid in non_exempt)
        )
        if anchor_slot not in valid_starts_from_slots(windows, duration, spd):
            return set(), "NO_VALID_WINDOW"
        if any(
            teachers[tid].get("availability_source") == "generated"
            and anchor_slot // spd > sc.max_day_index(teachers[tid]["type"])
            for tid in non_exempt
        ):
            return set(), "NO_VALID_WINDOW"
        return {anchor_slot}, None

    if any(teachers[tid].get("availability_source") not in accepted for tid in tids):
        return set(), "NO_CONFIRMED_WINDOW"

    windows = set.intersection(
        *(set(data.get("manual_teacher_windows", {}).get(tid, [])) for tid in tids)
    )
    blocks = sc.khoi_ca_hoc(section)
    starts = set()
    for slot in valid_starts_from_slots(windows, duration, spd):
        if not _valid_time(data, section, slot):
            continue
        if any(
            teachers[tid].get("availability_source") == "generated"
            and slot // spd > sc.max_day_index(teachers[tid]["type"])
            for tid in tids
        ):
            continue
        if blocks and not sc._gon_trong_khoi(slot, duration, spd, blocks):
            continue
        starts.add(slot)
    return (starts, None) if starts else (set(), "NO_VALID_WINDOW")


def is_section_slot_valid(
    data,
    section_id,
    slot,
    visible_slots,
    overrides=None,
    mode="confirmed",
    original_teacher_ids=None,
):
    """Check whether keeping `section_id` (and its hoc_chung group) at `slot`
    satisfies all hard scheduling constraints after an edit."""
    if mode not in ("confirmed", "test"):
        raise ValueError("Chế độ xếp giờ không hợp lệ.")
    sections = data["sections"]
    section = sections.get(section_id)
    if section is None or not _valid_time(data, section, slot):
        return False

    params = data["params"]
    spd = params["slotsPerDay"]
    capacity = {"LT": params["ltPool"], "LAB": params["labPool"]}

    group = next(
        (tuple(g) for g in sc.cac_nhom_hoc_chung(data) if section_id in g),
        (section_id,),
    )
    campuses = {sc.khu_vuc(sections[x]) for x in group} - {None, ""}
    if len(campuses) > 1:
        return False
    campus = next(iter(campuses), None)

    for x in group:
        s = sections[x]
        if not _valid_time(data, s, slot):
            return False
        exempt = original_teacher_ids if (x == section_id and original_teacher_ids is not None) else (
            teacher_ids(s) if x != section_id else ()
        )
        opts, _ = _candidate_slots_for_section(
            data,
            s,
            mode,
            anchor_slot=slot,
            exempt_teachers=exempt,
            enforce_blocks_on_anchor=True,
        )
        if slot not in opts:
            return False

    from domain.teaching_weeks import overlap
    excluded = set(group) | {i for i, other in sections.items() if not overlap(section, other)}
    teacher_fixed, campus_fixed, room_fixed, _lesson_fixed, _session_teachers, fixed_times = (
        _build_fixed_resources(data, visible_slots, excluded)
    )

    duration = section["duration"]
    periods = range(slot, slot + duration)
    day = slot // spd
    room = section["room_type"]
    if any(room_fixed[room, q] >= capacity[room] for q in periods):
        return False

    tids = set().union(*(teacher_ids(sections[x]) for x in group))
    if any(teacher_fixed[tid, q] > 0 for tid in tids for q in periods):
        return False
    if campus and any(campus_fixed[tid, day] - {campus} for tid in tids):
        return False

    pairs = cac_cap_can_ne(data)
    for x in group:
        for (a, b) in pairs:
            other = b if a == x else (a if b == x else None)
            if other is None or other in excluded or other not in fixed_times:
                continue
            other_slot, other_dur = fixed_times[other]
            if overlaps(slot, sections[x]["duration"], other_slot, other_dur):
                return False
    return True


def _is_movable_auto(data, sid, overrides, visible_slots):
    """True only for unlocked, non-overridden sections previously placed by auto scheduling."""
    section = data["sections"].get(sid)
    if section is None:
        return False
    if not sc.khoa_phai_xep(section) or la_don_vi_dieu_phoi(data, section):
        return False
    if section.get("chot"):
        return False
    ov = (overrides or {}).get(sid)
    if ov and ov.get("slot") is not None:
        return False
    if section.get("time_assumed") or section.get("original_slot") is None:
        return False
    if section.get("time_source") != "auto":
        return False
    return _valid_time(data, section, (visible_slots or {}).get(sid))


def _format_time_label(slot, duration, spd):
    day, period0 = divmod(slot, spd)
    return day, period0 + 1, period0 + duration, f"{DAY_LABELS_VN[day]}, tiết {period0 + 1}-{period0 + duration}"


def _solve_with_rearrange(
    data,
    visible_slots,
    overrides,
    targets,
    schedulable_targets,
    base_reasons,
    phase1_scheduled_count,
    mode,
    time_limit,
    excel_scope=None,
):
    """Rotate unlocked auto sections or a restricted Excel preview scope.

    Guarantees:
      - Every originally placed movable auto section stays placed (never dropped).
      - Only an explicit preview can open file locks. Manual locks stay fixed.
      - Strictly fewer moves via lexicographic objective (placed > stay > excel > earlier).
    """
    sections = data["sections"]
    params = data["params"]
    spd = params["slotsPerDay"]
    max_slots = params["numDays"] * spd
    capacity = {"LT": params["ltPool"], "LAB": params["labPool"]}

    all_groups = [tuple(g) for g in sc.cac_nhom_hoc_chung(data)]
    grouped = {sid for g in all_groups for sid in g}

    # Only include a movable section if its whole hoc_chung group is movable & on one slot.
    movable = set()
    for group in all_groups:
        if any(sid in schedulable_targets for sid in group):
            continue
        if all(_is_movable_auto(data, sid, overrides, visible_slots) for sid in group):
            slots = {visible_slots[sid] for sid in group}
            if len(slots) == 1:
                movable.update(group)
    for sid in sections:
        if sid not in grouped and sid not in schedulable_targets:
            if _is_movable_auto(data, sid, overrides, visible_slots):
                movable.add(sid)

    if excel_scope is not None:
        movable = set(excel_scope)
    if not movable:
        return None

    active_sids = schedulable_targets | movable
    all_groups.extend((sid,) for sid in sorted(active_sids - grouped))

    representative = sc.dai_dien_hoc_chung(data)
    teacher_fixed, campus_fixed, room_fixed, lesson_fixed, session_teachers, fixed_times = (
        _build_fixed_resources(data, visible_slots, active_sids)
    )

    model = cp_model.CpModel()
    teacher_use = defaultdict(list)
    room_use = defaultdict(list)
    campus_use = defaultdict(list)
    variables = {}
    decisions = []
    objective = []

    n_all = len(active_sids) + 1
    w_excel = n_all * max_slots
    w_stay = n_all * w_excel
    w_count = n_all * w_stay

    for group in all_groups:
        members = tuple(sid for sid in group if sid in active_sids)
        if not members:
            continue
        is_movable_group = all(sid in movable for sid in members)
        sid0 = members[0]
        section0 = sections[sid0]
        duration = section0["duration"]
        room = section0["room_type"]

        # Never split a target group whose peer is locked without a valid time.
        if not is_movable_group and any(
            base_reasons.get(x) == "LOCKED_WITHOUT_TIME"
            or (sections[x].get("chot") and not _valid_time(data, sections[x], (visible_slots or {}).get(x)))
            for x in group
        ):
            continue

        campuses = {sc.khu_vuc(sections[x]) for x in group} - {None, ""}
        if len(campuses) > 1:
            if is_movable_group:
                return None
            continue
        campus = next(iter(campuses), None)

        fixed_member_slots = {
            visible_slots[x]
            for x in group
            if x not in active_sids and _valid_time(data, sections[x], (visible_slots or {}).get(x))
        }
        if len(fixed_member_slots) > 1:
            continue

        anchor_slot = next(iter(fixed_member_slots), None)
        rep = representative.get(sid0, sid0)
        anchor_teachers = (
            {tid for (k, tid) in session_teachers if k == (rep, anchor_slot)}
            if anchor_slot is not None
            else set()
        )
        current_slot = visible_slots[sid0] if is_movable_group else None

        member_starts = {}
        failed = False
        for x in members:
            starts, fail = _candidate_slots_for_section(
                data,
                sections[x],
                mode,
                anchor_slot=anchor_slot,
                exempt_teachers=anchor_teachers,
                enforce_blocks_on_anchor=False,
            )
            if is_movable_group:
                # Preserve VJU invariant: an existing auto section may always stay at its current slot
                # even when manual_teacher_windows excludes its own teaching periods.
                starts = set(starts) | {current_slot}
            elif fail is not None:
                failed = True
                break
            member_starts[x] = starts

        if failed:
            continue

        common_slots = sorted(set.intersection(*member_starts.values()))
        if not common_slots:
            if is_movable_group:
                return None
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

            flag = model.NewBoolVar(f"rot_{sid0}_{slot}")
            flags.append(flag)
            feasible_starts.append(slot)
            decisions.append((flag, slot, members, is_movable_group))

            needed_teachers = {tid for tid in tids if (key, tid) not in session_teachers}
            for tid in needed_teachers:
                for q in periods:
                    teacher_use[tid, q].append(flag)
                if campus:
                    campus_use[tid, day, campus].append(flag)
            if new_room:
                for q in periods:
                    room_use[room, q].append(flag)

            stays = len(members) if (is_movable_group and slot == current_slot) else 0
            keeps_excel = sum(sections[x].get("excel_preferred_slot") == slot for x in members)
            weight = len(members) * w_count + stays * w_stay + keeps_excel * w_excel + (max_slots - slot)
            if excel_scope is not None:
                # One more target outweighs keeping every open reservation.
                weight = stays if is_movable_group else len(members) * (len(movable) + 1)
            objective.append(weight * flag)

        if not flags:
            if is_movable_group:
                return None
            continue

        if is_movable_group:
            # Never drop a previously scheduled auto section to make room for a new one.
            present = model.NewBoolVar(f"rot_placed_{sid0}")
            model.Add(present == 1)
            model.Add(sum(flags) == 1)
            start = model.NewIntVarFromDomain(
                cp_model.Domain.FromValues(feasible_starts), f"rot_start_{sid0}"
            )
            for flag, slot, _m, _mv in decisions[-len(flags):]:
                model.Add(start == slot).OnlyEnforceIf(flag)
            for x in members:
                variables[x] = (start, present, sections[x]["duration"], feasible_starts)
        else:
            present = model.NewBoolVar(f"rot_placed_{sid0}")
            start = model.NewIntVarFromDomain(
                cp_model.Domain.FromValues(feasible_starts), f"rot_start_{sid0}"
            )
            model.Add(sum(flags) == present)
            for flag, slot, _m, _mv in decisions[-len(flags):]:
                model.Add(start == slot).OnlyEnforceIf(flag)
            for x in members:
                variables[x] = (start, present, sections[x]["duration"], feasible_starts)

    for flags in teacher_use.values():
        model.AddAtMostOne(flags)
    for (room, period), flags in room_use.items():
        model.Add(sum(flags) <= max(0, capacity[room] - room_fixed[room, period]))
    campuses_by_day = defaultdict(list)
    for (tid, day, campus), flags in campus_use.items():
        used = model.NewBoolVar(f"rot_campus_{tid}_{day}_{campus}")
        model.AddMaxEquality(used, flags)
        campuses_by_day[tid, day].append(used)
    for flags in campuses_by_day.values():
        model.AddAtMostOne(flags)

    pairs = cac_cap_can_ne(data)
    for violation in sc._rang_buoc_nhom_sinh_vien(model, pairs, variables, fixed_times):
        model.Add(violation == 0)

    if not objective:
        return None

    model.Maximize(sum(objective))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_search_workers = 4
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None

    scheduled = []
    rearranged = []
    for flag, slot, members, is_movable_group in decisions:
        if not solver.Value(flag):
            continue
        for sid in members:
            s = sections[sid]
            day, p_start, p_end, label = _format_time_label(slot, s["duration"], spd)
            if is_movable_group:
                old_slot = visible_slots[sid]
                if slot != old_slot:
                    _od, _op1, _op2, old_label = _format_time_label(old_slot, s["duration"], spd)
                    rearranged.append({
                        "sectionId": sid,
                        "classCode": s.get("class_code"),
                        "courseName": s.get("course_name"),
                        "oldSlot": old_slot,
                        "oldTimeLabel": old_label,
                        "slot": slot,
                        "day": day,
                        "periodStart": p_start,
                        "periodEnd": p_end,
                        "timeLabel": label,
                    })
            else:
                scheduled.append({
                    "sectionId": sid,
                    "classCode": s.get("class_code"),
                    "courseName": s.get("course_name"),
                    "slot": slot,
                    "day": day,
                    "periodStart": p_start,
                    "periodEnd": p_end,
                    "timeLabel": label,
                })

    if len(scheduled) <= phase1_scheduled_count:
        return None

    scheduled.sort(key=lambda item: item["sectionId"])
    rearranged.sort(key=lambda item: item["sectionId"])
    scheduled_ids = {item["sectionId"] for item in scheduled}
    unresolved = [
        {
            "sectionId": sid,
            "classCode": sections[sid].get("class_code"),
            "courseName": sections[sid].get("course_name"),
            "reason": base_reasons.get(sid, "CONFLICT_OR_TIMEOUT"),
        }
        for sid in targets
        if sid not in scheduled_ids
    ]
    return {
        "mode": mode,
        "status": solver.StatusName(status),
        "total": len(targets),
        "scheduledCount": len(scheduled),
        "scheduled": scheduled,
        "rearrangedCount": len(rearranged),
        "rearranged": rearranged,
        "unresolved": unresolved,
    }


def auto_schedule_times(
    data,
    visible_slots,
    overrides=None,
    section_ids=None,
    mode="confirmed",
    time_limit=10,
    allow_rearrange=True,
    coverage_first=False,
    allow_excel_moves=False,
):
    """Pure gap-filling CP-SAT solver with optional auto-rotation fallback.

    Phase 1 fills empty slots without moving any existing section.
    If any target remains blocked by CONFLICT_OR_TIMEOUT and `allow_rearrange`
    is True, Phase 2 rotates unlocked `time_source == 'auto'` sections (keeping
    all locked/manual/overridden sections intact and never dropping a class).
    """
    if mode not in ("confirmed", "test"):
        raise ValueError("Chế độ xếp giờ không hợp lệ.")

    from domain.teaching_weeks import patterns
    if len(patterns(data)) > 1:
        from domain.joint_schedule import plan_joint
        return plan_joint(data, visible_slots, mode=mode, overrides=overrides, section_ids=section_ids,
                          allow_excel_moves=allow_excel_moves, time_limit=time_limit,
                          allow_rearrange=allow_rearrange, assign_teachers=False)["autoSchedule"]
    deadline = monotonic() + time_limit
    sections = data["sections"]
    params = data["params"]
    spd = params["slotsPerDay"]
    max_slots = params["numDays"] * spd
    capacity = {"LT": params["ltPool"], "LAB": params["labPool"]}

    targets = unscheduled_sections(data, overrides=overrides, section_ids=section_ids)
    if not targets:
        return {
            "mode": mode,
            "status": "NO_TARGETS",
            "total": 0,
            "scheduledCount": 0,
            "scheduled": [],
            "rearrangedCount": 0,
            "rearranged": [],
            "unresolved": [],
        }

    target_set = set(targets)
    reasons = {}
    schedulable_targets = set()
    for sid in targets:
        if sections[sid].get("chot"):
            reasons[sid] = "LOCKED_WITHOUT_TIME"
        else:
            schedulable_targets.add(sid)

    representative = sc.dai_dien_hoc_chung(data)
    teacher_fixed, campus_fixed, room_fixed, lesson_fixed, session_teachers, fixed_times = (
        _build_fixed_resources(data, visible_slots, schedulable_targets)
    )

    groups = [tuple(g) for g in sc.cac_nhom_hoc_chung(data)]
    grouped = {sid for group in groups for sid in group}
    groups.extend((sid,) for sid in sorted(schedulable_targets - grouped))

    model = cp_model.CpModel()
    teacher_use = defaultdict(list)
    room_use = defaultdict(list)
    campus_use = defaultdict(list)
    variables = {}
    decisions = []
    objective = []

    w_excel = (len(targets) + 1) * max_slots
    w_count = (len(targets) + 1) * w_excel

    for group in groups:
        members = tuple(sid for sid in group if sid in schedulable_targets)
        if not members:
            continue

        sid0 = members[0]
        section0 = sections[sid0]
        duration = section0["duration"]
        room = section0["room_type"]

        # Never split a hoc_chung group when any peer is locked without a valid time.
        if any(
            x in reasons
            or (sections[x].get("chot") and not _valid_time(data, sections[x], (visible_slots or {}).get(x)))
            for x in group
        ):
            for x in members:
                reasons[x] = "SHARED_SESSION"
            continue

        campuses = {sc.khu_vuc(sections[x]) for x in group} - {None, ""}
        if len(campuses) > 1:
            for x in members:
                reasons[x] = "SHARED_SESSION"
            continue
        campus = next(iter(campuses), None)

        fixed_member_slots = {
            visible_slots[x]
            for x in group
            if x not in schedulable_targets and _valid_time(data, sections[x], (visible_slots or {}).get(x))
        }
        if len(fixed_member_slots) > 1:
            for x in members:
                reasons[x] = "SHARED_SESSION"
            continue

        anchor_slot = next(iter(fixed_member_slots), None)
        rep = representative.get(sid0, sid0)
        anchor_teachers = (
            {tid for (k, tid) in session_teachers if k == (rep, anchor_slot)}
            if anchor_slot is not None
            else set()
        )

        member_starts = {}
        member_fail = {}
        for x in members:
            starts, fail = _candidate_slots_for_section(
                data,
                sections[x],
                mode,
                anchor_slot=anchor_slot,
                exempt_teachers=anchor_teachers,
                enforce_blocks_on_anchor=False,
            )
            member_starts[x] = starts
            if fail is not None:
                member_fail[x] = fail

        if member_fail:
            for x in members:
                reasons[x] = member_fail.get(x, "SHARED_SESSION")
            continue

        common_slots = sorted(set.intersection(*member_starts.values()))
        if not common_slots:
            for x in members:
                reasons[x] = "SHARED_SESSION" if len(group) > 1 else "NO_VALID_WINDOW"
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

            flag = model.NewBoolVar(f"auto_time_{sid0}_{slot}")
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

            keeps_excel = sum(sections[x].get("excel_preferred_slot") == slot for x in members)
            weight = len(members) * w_count + keeps_excel * w_excel + (max_slots - slot)
            # For simulated windows only the coverage witness matters.
            objective.append((len(members) if coverage_first else weight) * flag)

        if not flags:
            for x in members:
                reasons[x] = "CONFLICT_OR_TIMEOUT"
            continue

        present = model.NewBoolVar(f"auto_placed_{sid0}")
        start = model.NewIntVarFromDomain(
            cp_model.Domain.FromValues(feasible_starts), f"auto_start_{sid0}"
        )
        model.Add(sum(flags) == present)
        for flag, slot, _members in decisions[-len(flags):]:
            model.Add(start == slot).OnlyEnforceIf(flag)
        for x in members:
            variables[x] = (start, present, sections[x]["duration"], feasible_starts)

    for flags in teacher_use.values():
        model.AddAtMostOne(flags)
    for (room, period), flags in room_use.items():
        model.Add(sum(flags) <= max(0, capacity[room] - room_fixed[room, period]))
    campuses_by_day = defaultdict(list)
    for (tid, day, campus), flags in campus_use.items():
        used = model.NewBoolVar(f"auto_campus_{tid}_{day}_{campus}")
        model.AddMaxEquality(used, flags)
        campuses_by_day[tid, day].append(used)
    for flags in campuses_by_day.values():
        model.AddAtMostOne(flags)

    pairs = cac_cap_can_ne(data)
    for violation in sc._rang_buoc_nhom_sinh_vien(model, pairs, variables, fixed_times):
        model.Add(violation == 0)

    scheduled = []
    status_name = "NO_CANDIDATES"
    if objective:
        model.Maximize(sum(objective))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = (
            max(0, deadline - monotonic()) / 2 if allow_excel_moves else time_limit)
        solver.parameters.num_search_workers = 4
        status = solver.Solve(model)
        status_name = solver.StatusName(status)
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            for flag, slot, members in decisions:
                if solver.Value(flag):
                    day, period0 = divmod(slot, spd)
                    for sid in members:
                        s = sections[sid]
                        p_start = period0 + 1
                        p_end = period0 + s["duration"]
                        scheduled.append({
                            "sectionId": sid,
                            "classCode": s.get("class_code"),
                            "courseName": s.get("course_name"),
                            "slot": slot,
                            "day": day,
                            "periodStart": p_start,
                            "periodEnd": p_end,
                            "timeLabel": f"{DAY_LABELS_VN[day]}, tiết {p_start}-{p_end}",
                        })
            scheduled.sort(key=lambda item: item["sectionId"])

    scheduled_ids = {item["sectionId"] for item in scheduled}
    unresolved = [
        {
            "sectionId": sid,
            "classCode": sections[sid].get("class_code"),
            "courseName": sections[sid].get("course_name"),
            "reason": reasons.get(sid, "CONFLICT_OR_TIMEOUT"),
        }
        for sid in targets
        if sid not in scheduled_ids
    ]

    if allow_excel_moves:
        blocked = {item["sectionId"] for item in unresolved if item["reason"] == "CONFLICT_OR_TIMEOUT"}
        scope = set(sections if section_ids is None else section_ids) & sections.keys()
        best = None
        seen = set()
        for candidates in repair_candidates(data, blocked, scope, overrides, visible_slots):
            remaining = deadline - monotonic()
            if remaining <= 0 or frozenset(candidates) in seen:
                continue
            seen.add(frozenset(candidates))
            proposal = _solve_with_rearrange(
                data, visible_slots, overrides, targets, schedulable_targets, reasons,
                len(scheduled), mode, remaining, excel_scope=candidates)
            if proposal and (not best or (proposal["scheduledCount"], -proposal["rearrangedCount"])
                             > (best["scheduledCount"], -best["rearrangedCount"])):
                best = proposal
                best["openedCount"] = len(candidates)
                best["additionalCount"] = best["scheduledCount"] - len(scheduled)
                best["blockedIds"] = sorted(blocked)
                if best["scheduledCount"] == len(targets) and best["rearrangedCount"] <= 1:
                    break
        if best:
            return best

    if not allow_excel_moves and allow_rearrange and any(item["reason"] == "CONFLICT_OR_TIMEOUT" for item in unresolved):
        rearranged_report = _solve_with_rearrange(
            data,
            visible_slots,
            overrides,
            targets,
            schedulable_targets,
            reasons,
            len(scheduled),
            mode,
            time_limit,
        )
        if rearranged_report is not None:
            return rearranged_report

    return {
        "mode": mode,
        "status": status_name,
        "total": len(targets),
        "scheduledCount": len(scheduled),
        "scheduled": scheduled,
        "rearrangedCount": 0,
        "rearranged": [],
        "unresolved": unresolved,
    }
