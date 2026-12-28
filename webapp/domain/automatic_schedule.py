"""Plan guest and resident classes together, with optional Excel times."""

from collections import Counter, defaultdict
from time import monotonic

from ortools.sat.python import cp_model

import scheduler_core as sc
from domain.availability import valid_starts_from_slots
from domain.bo_qua import la_don_vi_dieu_phoi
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


def _fallback_week_windows(data, section, team):
    """Standard Mon–Fri teaching window used ONLY in preview/tester mode when a teacher has no declared/generated windows."""
    params = data["params"]
    spd = params["slotsPerDay"]
    max_day = min(4, params["numDays"] - 1, *(sc.max_day_index(data["teachers"][tid]["type"]) for tid in team))
    return {d * spd + p for d in range(max_day + 1) for p in range(spd)}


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
    blocks = sc.khoi_ca_hoc(section)
    for team in teams:
        accepted = sources if team == current else {"declared"}
        missing_src = any(data["teachers"][tid].get("availability_source") not in accepted for tid in team)
        if missing_src:
            # In tester/preview mode, let unconfirmed Excel-imported teachers move
            # inside Mon–Fri session blocks instead of locking Đổi giờ = 0 and dropping classes.
            if not (tester_mode and team == current):
                continue
            windows = _fallback_week_windows(data, section, team)
            using_fallback = True
        else:
            windows = set.intersection(*(set(data.get("manual_teacher_windows", {}).get(tid, [])) for tid in team))
            using_fallback = False
        has_windows = True
        for slot in valid_starts_from_slots(windows, duration, spd):
            if not _valid_time(data, section, slot):
                continue
            if not using_fallback and any(data["teachers"][tid].get("availability_source") == "generated"
                   and slot // spd > sc.max_day_index(data["teachers"][tid]["type"]) for tid in team):
                continue
            if blocks and not sc._gon_trong_khoi(slot, duration, spd, blocks):
                continue
            options.add((slot, team))
    return options, "NO_VALID_WINDOW" if has_windows else "NO_CONFIRMED_WINDOW"


def _slot_quality(slot, duration, spd):
    """Deterministic tie-breaker (0..80): prefer Mon–Fri, daytime blocks, compact early week."""
    day, p0 = divmod(slot, spd)
    weekday_bonus = 40 if day < 5 else 0
    daytime_bonus = 20 if p0 + duration <= 10 else 0
    compact_bonus = max(0, 20 - day * 2 - (p0 // 4))
    return weekday_bonus + daytime_bonus + compact_bonus


def _slot_vn(slot, duration, spd):
    day, p0 = divmod(slot, spd)
    thu = "CN" if day == 6 else f"Thứ {day + 2}"
    return f"{thu}, tiết {p0 + 1}–{p0 + duration}"


def _diagnose_waiting_item(data, sid, reason, options, placed, capacity, pairs, spd, representative):
    sections = data["sections"]
    section = sections[sid]
    if reason == "MISSING_TEACHER":
        return (
            "Chưa phân công giảng viên thực tế.",
            "Chọn GV ở mục “Giảng viên kỳ này”, hoặc tích “Bỏ qua lớp này” nếu đơn vị khác xếp.",
            ["teacher"],
        )
    if reason == "NO_CONFIRMED_WINDOW":
        return (
            "Giảng viên chưa khai giờ rảnh đã xác nhận.",
            "Bấm “Sửa lớp” → “Giờ dạy” cạnh tên GV để khai khung giờ rảnh (hoặc bật Chế độ kiểm thử để xem thử).",
            ["teacher"],
        )
    if reason == "NO_VALID_WINDOW":
        return (
            f"Giờ rảnh đã khai không đủ {section['duration']} tiết liên tiếp hợp lệ (cùng buổi, đúng ngày cho phép).",
            "Mở “Giờ dạy” của GV để bổ sung khung giờ rảnh hoặc giảm số tiết / buổi.",
            ["teacher", "time"],
        )
    if reason == "SHARED_SESSION":
        return (
            "Nhóm học chung chưa có chung 1 ô giờ hợp lệ hoặc khác cơ sở.",
            "Kiểm tra lại địa điểm/giờ của cả nhóm, hoặc tách nhóm học chung.",
            ["time", "location"],
        )
    if reason == "INVALID_MANUAL_TIME":
        return (
            "Giờ đã chốt tay bị thiếu hoặc vượt khung tiết.",
            "Bỏ chốt lớp rồi chọn lại dải tiết hợp lệ trong bảng tuần.",
            ["time"],
        )

    # CONSTRAINTS: inspect candidate options against the FULL placed schedule (fixed + solver-placed).
    t_hits, c_hits, r_hits, s_hits = [], [], [], []
    occ_teacher = defaultdict(list)
    occ_room = Counter()
    occ_campus = defaultdict(set)
    occ_lesson = set()
    group_partners = defaultdict(list)
    for (a, b), label in pairs.items():
        if a == sid and b in placed:
            group_partners[sid].append((b, label))
        elif b == sid and a in placed:
            group_partners[sid].append((a, label))
    for fid, (ftids, fslot) in placed.items():
        fsec = sections[fid]
        if not sc.khoa_phai_xep(fsec):
            continue
        f_campus = sc.khu_vuc(fsec)
        f_key = (representative.get(fid, fid), fslot)
        f_periods = range(fslot, fslot + fsec["duration"])
        if f_key not in occ_lesson:
            occ_room.update((fsec["room_type"], q) for q in f_periods)
            occ_lesson.add(f_key)
        for tid in ftids:
            if data["teachers"].get(tid, {}).get("placeholder"):
                continue
            for q in f_periods:
                occ_teacher[tid, q].append(fid)
            if f_campus:
                occ_campus[tid, fslot // spd].add(f_campus)

    campus = sc.khu_vuc(section)
    room = section["room_type"]
    dur = section["duration"]
    sample_opts = sorted(options)[:36]
    for slot, tids in sample_opts:
        key = (representative.get(sid, sid), slot)
        periods = range(slot, slot + dur)
        day = slot // spd
        t_clash = next((fid for tid in tids for q in periods
                        for fid in occ_teacher.get((tid, q), [])
                        if (representative.get(fid, fid), placed[fid][1]) != key), None)
        if t_clash is not None:
            t_hits.append(f"trùng GV với “{sections[t_clash].get('class_code') or sections[t_clash].get('course_name')}” ({_slot_vn(slot, dur, spd)})")
            continue
        if campus and any(occ_campus[tid, day] - {campus} for tid in tids):
            c_hits.append(f"GV đã dạy cơ sở khác trong ngày ({_slot_vn(slot, dur, spd)})")
            continue
        if key not in occ_lesson and any(occ_room[room, q] >= capacity[room] for q in periods):
            r_hits.append(f"kín phòng {room} ({_slot_vn(slot, dur, spd)})")
            continue
        for partner_id, label in group_partners.get(sid, []):
            p_slot = placed[partner_id][1]
            p_dur = sections[partner_id]["duration"]
            if not (slot + dur <= p_slot or p_slot + p_dur <= slot):
                p_name = sections[partner_id].get("class_code") or sections[partner_id].get("course_name")
                s_hits.append(f"trùng SV {label} với “{p_name}” ({_slot_vn(p_slot, p_dur, spd)})")
                break

    def _uniq(items):
        return list(dict.fromkeys(items))[:2]

    reasons_txt, fields = [], []
    if t_hits:
        reasons_txt.append("; ".join(_uniq(t_hits)))
        fields.extend(["teacher", "time"])
    if s_hits:
        reasons_txt.append("; ".join(_uniq(s_hits)))
        fields.extend(["time", "cohort"])
    if c_hits:
        reasons_txt.append("; ".join(_uniq(c_hits)))
        fields.extend(["location", "time"])
    if r_hits:
        reasons_txt.append("; ".join(_uniq(r_hits)))
        fields.append("time")

    if reasons_txt:
        detail = " · ".join(reasons_txt) + "."
        fix = (
            "Đổi sang ô trống gợi ý, nới giờ rảnh GV"
            + (", hoặc đổi địa điểm cùng cơ sở" if c_hits else "")
            + (", hoặc kiểm tra học ghép / bỏ qua lớp PĐT" if s_hits else "")
            + (", hoặc tăng số phòng trong Cấu hình" if r_hits else "")
            + "."
        )
        return detail, fix, list(dict.fromkeys(fields))
    return (
        "Mọi khung giờ ứng viên đều đụng với các lớp khác đang giữ chỗ.",
        "Bấm “Sửa lớp” để chọn giờ trống, nới giờ rảnh GV hoặc bỏ chốt lớp đang cản.",
        ["time", "teacher"],
    )


def _student_cliques(pairs, active):
    """Cover conflict edges with cliques, preserving parallel-course exceptions."""
    neighbors = defaultdict(set)
    for a, b in pairs:
        if a in active and b in active:
            neighbors[a].add(b)
            neighbors[b].add(a)
    for a in sorted(neighbors):
        while neighbors[a]:
            group = [a]
            candidates = neighbors[a].copy()
            while candidates:
                b = min(candidates)
                group.append(b)
                candidates.intersection_update(neighbors[b])
            # Remove only edges enforced by this clique. Remaining edges
            # are covered in later iterations, even across multiple cohorts.
            for sid in group:
                neighbors[sid].difference_update(group)
            yield group


def plan_automatic_schedule(data, scope, baseline_slots, tester_mode=False, time_limit=20):
    started = monotonic()
    sections, params = data["sections"], data["params"]
    spd = params["slotsPerDay"]
    capacity = {"LT": params["ltPool"], "LAB": params["labPool"]}
    pairs = cac_cap_can_ne(data)
    baseline = {sid: (teacher_ids(sections[sid]), slot) for sid, slot in baseline_slots.items()
                if _valid_time(data, sections[sid], slot)}
    manual = {sid for sid in scope if sections[sid].get("chot") and not is_import_lock(sections[sid])}
    # Keep placeholder / externally coordinated classes that already have a valid Excel
    # time pinned in place instead of silently dropping them from the timetable.
    fixed_placeholder = {
        sid for sid in scope - manual
        if sid in baseline and any(data["teachers"][tid].get("placeholder") for tid in baseline[sid][0])
    }
    fixed = {sid: assignment for sid, assignment in baseline.items()
             if sid not in scope or sid in manual or sid in fixed_placeholder}
    mutable = scope - manual - fixed_placeholder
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
            if data["teachers"].get(tid, {}).get("placeholder"):
                continue
            if (key, tid) not in session_teachers:
                teacher_fixed.update((tid, q) for q in periods)
                session_teachers.add((key, tid))
            if campus:
                campus_fixed[tid, slot // spd].add(campus)

    accepted_sources = {"declared", "generated"} if tester_mode else {"declared"}
    used_fallback_windows = False
    model = cp_model.CpModel()
    teacher_use, room_use, campus_use = defaultdict(list), defaultdict(list), defaultdict(list)
    decisions = []
    student_use = defaultdict(lambda: defaultdict(list))
    blocked = defaultdict(set)
    for a, b in pairs:
        for x, y in ((a, b), (b, a)):
            if x in mutable and y in fixed:
                start = fixed[y][1]
                blocked[x].update(range(start, start + sections[y]["duration"]))
    reasons = dict.fromkeys(manual - fixed.keys(), "INVALID_MANUAL_TIME")
    options_by_sid = {}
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
            if tester_mode and any(
                data["teachers"][tid].get("availability_source") not in accepted_sources
                for tid in teacher_ids(sections[x])
                if not data["teachers"][tid].get("placeholder")
            ):
                used_fallback_windows = True
            member_options[x] = options
            options_by_sid[x] = options
            reasons[x] = "CONSTRAINTS" if options else reason
        if len(group) == 1:
            options = [(slot, {sid: tids}) for slot, tids in sorted(member_options[sid])]
        else:
            common = set.intersection(*({slot for slot, _ in opts} for opts in member_options.values()))
            options = [(slot, {x: teacher_ids(sections[x]) for x in members}) for slot in sorted(common)]
            if not common or len(required_slots) > 1:
                for x in members:
                    reasons[x] = "SHARED_SESSION"

        flags = []
        forbidden = set().union(*(blocked[x] for x in members))
        for slot, teams in options:
            if required_slots and required_slots != {slot}:
                continue
            key = representative.get(sid, sid), slot
            periods = range(slot, slot + duration)
            if not forbidden.isdisjoint(periods):
                continue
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
            for x in members:
                for q in periods:
                    student_use[x][q].append(flag)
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
            # Each tier outweighs the best total of all tiers below it;
            # _slot_quality (0..80) breaks ties toward Mon–Fri daytime compact blocks.
            weight = (
                len(members) * 100 * n**3
                + keeps_excel * 100 * n**2
                + keeps_teacher * 100 * n
                + keeps_current * 100
                + _slot_quality(slot, duration, spd)
            )
            objective.append(weight * flag)
        if flags:
            model.AddAtMostOne(flags)

    # One choice already encodes a complete session. Reuse its literal for
    # every occupied period instead of introducing start/order variables.
    for group in _student_cliques(pairs, student_use):
        by_period = defaultdict(list)
        for x in group:
            for q, choices in student_use[x].items():
                by_period[q].extend(choices)
        for choices in by_period.values():
            if len(choices) > 1:
                model.AddAtMostOne(choices)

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
        "waiting": [
            {
                "sectionId": sid,
                "classCode": sections[sid].get("class_code"),
                "courseName": sections[sid].get("course_name"),
                "reason": reasons.get(sid, "CONSTRAINTS"),
                **dict(zip(("detail", "fix", "focusFields"), _diagnose_waiting_item(
                    data, sid, reasons.get(sid, "CONSTRAINTS"),
                    options_by_sid.get(sid, set()), assignments, capacity, pairs, spd,
                    representative,
                ))),
            }
            for sid in waiting
        ],
        "unassigned": unassigned, "splitGroups": split_groups,
        "usedFallbackWindows": used_fallback_windows,
        "keptExternalCount": sum(la_don_vi_dieu_phoi(data, sections[sid]) for sid in fixed_placeholder),
        "canSave": bool(scope) and not (waiting or unassigned or split_groups)
                   and after == outside_errors and not tester_mode,
        "testerMode": tester_mode, "solverStatus": solver.StatusName(status),
        "elapsedSeconds": round(monotonic() - started, 2),
    }
