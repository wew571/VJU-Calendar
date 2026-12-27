"""Explain residual gaps and check the materialized schedule without solver variables."""
from collections import defaultdict
from itertools import combinations

import scheduler_core as sc
from domain.availability import valid_starts_from_slots
from domain.bo_qua import la_don_vi_dieu_phoi
from domain.imported_conflict_repair import is_import_lock
from domain.joint_schedule import _test_context
from domain.nhom_sinh_vien import cac_cap_can_ne
from domain.teaching_weeks import split_rows, active
from domain.teacher_assignment import _candidate_tiers
from domain.teacher_replacement import teacher_ids, _other_conflicts
from domain.time_auto_schedule import _candidate_slots_for_section, _valid_time

MESSAGES = {
    "NO_ELIGIBLE_TEACHER": ("Chưa có giảng viên đủ điều kiện", "Bổ sung ứng viên đã duyệt cho học phần."),
    "MISSING_TEACHER": ("Chưa phân công giảng viên", "Phân công giảng viên trước khi xếp giờ."),
    "NO_CONFIRMED_WINDOW": ("Giảng viên chưa khai giờ rảnh đã xác nhận", "Yêu cầu giảng viên xác nhận giờ rảnh."),
    "NO_COMMON_WINDOW": ("Không có tiết rảnh chung", "Đối chiếu giờ rảnh của các giảng viên."),
    "NO_CONSECUTIVE_PERIODS": ("Thiếu tiết rảnh liên tiếp", "Kiểm tra thời lượng và bổ sung một khoảng rảnh liền mạch."),
    "NO_VALID_WINDOW": ("Không có khung phù hợp với giờ chốt, ngày hoặc ca học", "Kiểm tra giờ chốt, cơ sở và giới hạn ngày dạy."),
    "LOCKED_WITHOUT_TIME": ("Lớp đã chốt nhưng thiếu giờ", "Kiểm tra lại giờ chốt của lớp."),
    "HOC_CHUNG": ("Chưa khớp nhóm học chung", "Kiểm tra giảng viên, thời lượng và giờ của cả nhóm."),
    "FIXED_CONFLICT": ("Lịch có sẵn chặn các phương án", "Kiểm tra các lớp đang chặn và quyền đổi giờ."),
    "RESOURCE_COMPETITION": ("Các lớp mới cùng cần một nguồn lực", "Đối chiếu lớp cạnh tranh và bổ sung lựa chọn."),
    "SEARCH_LIMIT": ("Đã hết thời gian tìm lịch", "Thử lại với phạm vi nhỏ hơn. Chưa thể kết luận vô nghiệm."),
    "UNRESOLVED": ("Chưa xác định được nguyên nhân", "Kiểm tra các ràng buộc của lớp trước khi thử lại."),
}


def explain_waiting(section_id, trace, solver_status):
    code = trace.get("reason")
    if code == "SHARED_SESSION":
        code = "HOC_CHUNG"
    if code not in ("HOC_CHUNG", "LOCKED_WITHOUT_TIME", "MISSING_TEACHER", "NO_CONFIRMED_WINDOW"):
        if not trace["teams"]:
            code = "NO_ELIGIBLE_TEACHER"
        elif not trace["common"]:
            code = "NO_COMMON_WINDOW"
        elif not trace["consecutive"]:
            code = "NO_CONSECUTIVE_PERIODS"
        elif not trace["valid"]:
            code = "NO_VALID_WINDOW"
        elif not trace["free"] and trace.get("fixedIds"):
            code = "FIXED_CONFLICT"
        elif solver_status == "UNKNOWN":
            code = "SEARCH_LIMIT"
        elif trace.get("competingIds") and not trace.get("remaining", 0):
            code = "RESOURCE_COMPETITION"
        else:
            code = "UNRESOLVED"
    message, suggestion = MESSAGES[code]
    return dict(sectionId=section_id, code=code, message=message, suggestion=suggestion,
                solverStatus=solver_status, trace=trace)


def _rows(data, slots):
    return {i: (teacher_ids(x), slots.get(i, x.get("original_slot")))
            for i, x in data["sections"].items()
            if slots.get(i, x.get("original_slot")) is not None}


def _blockers(data, rows, peers, sid, team, start):
    return set().union(*(_weekly_blockers(data, subset, peers, sid, team, start)
                         for w, subset in split_rows(data, rows) if active(data["sections"][sid], w)))


def _weekly_blockers(data, rows, peers, sid, team, start):
    sections = data["sections"]
    x = sections[sid]
    spd = data["params"]["slotsPerDay"]
    campus = sc.khu_vuc(x)
    occupied = set(range(start, start + x["duration"]))
    rooms = defaultdict(set)
    blocked = set()
    cap = data["params"]["ltPool" if x["room_type"] == "LT" else "labPool"]
    reps = sc.dai_dien_hoc_chung(data)
    for j, (other, slot) in rows.items():
        if reps.get(j, j) == reps.get(sid, sid):
            continue
        y = sections[j]
        overlap = occupied.intersection(range(slot, slot + y["duration"]))
        if set(team).intersection(other) and (overlap or (
                slot // spd == start // spd and campus and sc.khu_vuc(y) not in (None, campus))):
            blocked.add(j)
        if overlap and j in peers:
            blocked.add(j)
        if sc.khoa_phai_xep(y) and x["room_type"] == y["room_type"]:
            for q in overlap:
                rooms[q].add(reps.get(j, j))
    for ids in rooms.values():
        if len(ids) >= cap:
            blocked.update(ids)
    return blocked


def annotate_waiting(data, visible, reports):
    """Replay only waiting rows. Counts after common periods are (team, start) pairs."""
    staff = reports.get("autoAssignment", {})
    times = reports.get("autoSchedule", {})
    waiting = times.get("unresolved", []) + staff.get("unresolved", [])
    if not waiting:
        return
    mode = (times or staff)["mode"]
    if mode == "test" and "jointStats" in reports:
        data, _ = _test_context(data, visible, set(data["sections"]))
    sections = data["sections"]
    tiers = _candidate_tiers(data, mode) if staff else {}
    spd = data["params"]["slotsPerDay"]
    fixed = _rows(data, visible)
    for move in times.get("rearranged", []):
        i = move["sectionId"]
        fixed[i] = (teacher_ids(sections[i]), move["slot"])
    all_rows = dict(fixed)
    for item in times.get("scheduled", []) + staff.get("assignments", []):
        i = item["sectionId"]
        if item.get("slot") is not None:
            all_rows[i] = ((item["teacherId"],) if "teacherId" in item else teacher_ids(sections[i]), item["slot"])
    pairs = cac_cap_can_ne(data)
    status = reports.get("jointStats", {}).get("solverStatus", (times or staff)["status"])
    sources = {"declared", "generated"} if mode == "test" else {"declared"}
    for item in waiting:
        i = item["sectionId"]
        x = sections[i]
        peers = {b if a == i else a for a, b in pairs if i in (a, b)}
        teams = [(t,) for t in tiers[i]] if i in tiers else [teacher_ids(x)]
        trace = dict(reason=item["reason"], teams=len(teams), common=0, consecutive=0,
                     valid=0, free=0, remaining=0, duration=x["duration"],
                     source=x.get("duration_source"), excelRow=(x.get("excel_time_info") or {}).get("row"))
        blocked, competing = set(), set()
        anchor = visible.get(i)
        if (teams and trace["reason"] == "NO_AVAILABLE_CANDIDATE"
                and all(any(data["teachers"][t].get("availability_source") not in sources for t in team)
                        for team in teams)):
            trace["reason"] = "NO_CONFIRMED_WINDOW"
        for team in teams:
            common = set.intersection(*(set(data["manual_teacher_windows"].get(t, [])) for t in team))
            trace["common"] += len(common)
            trace["consecutive"] += len(valid_starts_from_slots(common, x["duration"], spd))
            starts, _ = _candidate_slots_for_section(
                data, dict(x, teacher_ids=team, teacher_id=team[0]), mode,
                anchor_slot=anchor, enforce_blocks_on_anchor=i in tiers)
            trace["valid"] += len(starts)
            for q in starts:
                ids = _blockers(data, fixed, peers, i, team, q)
                if ids:
                    blocked.update(ids)
                    continue
                trace["free"] += 1
                ids = _blockers(data, all_rows, peers, i, team, q)
                competing.update(ids)
                trace["remaining"] += int(not ids)
        trace.update(fixedIds=sorted(blocked), competingIds=sorted(competing))
        info = explain_waiting(i, trace, staff["status"] if not times or (
            "jointStats" not in reports and item in staff.get("unresolved", [])) else status)
        info["blockingClasses"] = list(dict.fromkeys(
            sections[j].get("class_code") or f"#{j}" for j in sorted(blocked | competing)))
        if mode == "confirmed":
            missing = sorted({t for team in teams for t in team
                              if not data["teachers"][t].get("placeholder")
                              and (data["teachers"][t].get("availability_source") != "declared"
                                   or not data["manual_teacher_windows"].get(t))})
            info["missingTeacherIds"] = missing
            if missing:
                names = ", ".join(data["teachers"][t]["name"] for t in missing)
                info["suggestion"] += f" Chưa có giờ rảnh đã xác nhận của {names}."
        item["diagnostic"] = info


def _conflicts(data, rows):
    errors, loads = set(), {}
    for w, subset in split_rows(data, rows):
        conflicts, rooms = _weekly_conflicts(data, subset)
        errors.update((w, *key) for key in conflicts)
        loads.update({(w, *k): n for k, n in rooms.items()})
    return errors, loads


def _weekly_conflicts(data, rows):
    students, rooms, campuses = _other_conflicts(data, rows, cac_cap_can_ne(data))
    result = {("students", a, b) for a, b in students} | {("campus", *key) for key in campuses}
    reps = sc.dai_dien_hoc_chung(data)
    occupancy = defaultdict(set)
    at = defaultdict(list)
    for i, (team, slot) in rows.items():
        campus = sc.khu_vuc(data["sections"][i])
        for t in team:
            if not data["teachers"][t].get("placeholder"):
                if campus:
                    at[t, slot // data["params"]["slotsPerDay"]].append((i, campus))
                for q in range(slot, slot + data["sections"][i]["duration"]):
                    occupancy[t, q].add(reps.get(i, i))
    for (t, q), ids in occupancy.items():
        result.update(("teacher", t, q, a, b) for a, b in combinations(sorted(ids), 2))
    for key, visits in at.items():
        result.update(("travel", *key, a, b) for (a, x), (b, y) in combinations(sorted(visits), 2) if x != y)
    return result, rooms


def validate_proposal(before, proposal, scope, *, mode="confirmed", old_slots=None, new_slots=None,
                      domains=None, excel_moves=(), overrides=None, joint=False):
    """Validate actual rows and assignments, independently of the search and its objective."""
    old, new = before["sections"], proposal["sections"]
    if old.keys() != new.keys() or before["teachers"].keys() != proposal["teachers"].keys():
        return {"ok": False, "errors": ["STRUCTURE"]}
    errors = set()
    left, right = _rows(before, old_slots or {}), _rows(proposal, new_slots or {})
    slots = {i: v[1] for i, v in left.items()}
    context = _test_context(before, slots, scope)[0] if joint and mode == "test" else before
    pools = _candidate_tiers(context, mode)
    windows = before["manual_teacher_windows"]
    reps = sc.dai_dien_hoc_chung(before)
    spd = before["params"]["slotsPerDay"]
    for tid, teacher in before["teachers"].items():
        if tid in (domains or {}) and proposal["teachers"][tid] != teacher:
            free = set(proposal["manual_teacher_windows"].get(tid, []))
            if (proposal["teachers"][tid].get("availability_source") != "generated"
                    or not free.issubset(domains[tid])
                    or any(tid in team and not free.isdisjoint(range(q, q + new[i]["duration"]))
                           for i, (team, q) in right.items())):
                errors.add("AVAILABILITY")
        if tid not in (domains or {}) and (
                proposal["manual_teacher_windows"].get(tid) != windows.get(tid)
                or proposal["teachers"][tid] != teacher):
            errors.add("AVAILABILITY")
    for i, x in old.items():
        y = new[i]
        if i not in scope and (x != y or left.get(i) != right.get(i)):
            errors.add("OUT_OF_SCOPE")
        if x.get("week_pattern", "all") != y.get("week_pattern", "all"):
            errors.add("WEEK_PATTERN")
        if x["duration"] != y["duration"]:
            errors.add("DURATION")
        if i in left and (i not in right or (x.get("original_slot") is not None
                                             and (y.get("original_slot") is None or y.get("time_assumed")))):
            errors.add("LOST_MEETING")
        team = teacher_ids(y)
        if (y["teacher_id"] != team[0] or any(t not in before["teachers"] for t in team)
                or (team != teacher_ids(x) and (len(team) != 1 or team[0] not in pools.get(i, {})))):
            errors.add("TEACHER")
            continue
        if i not in right or (left.get(i) == right.get(i) and
                              all(x.get(k) == y.get(k) for k in ("original_slot", "period_start", "period_end", "day"))):
            continue
        q = right[i][1]
        if not sc.khoa_phai_xep(x) or la_don_vi_dieu_phoi(before, x):
            errors.add("OUT_OF_SCOPE")
        if q != slots.get(i):
            ov = (overrides or {}).get(i)
            if i in excel_moves:
                if (not is_import_lock(x) or x.get("time_source") == "manual"
                        or (ov and ov != {"slot": x.get("original_slot"), "reason": "Giờ đã chốt trong file"})):
                    errors.add("LOCKED")
            elif x.get("chot") or ov or (i in left and not x.get("time_assumed") and x.get("time_source") != "auto"):
                errors.add("LOCKED")
        if (not _valid_time(before, y, q) or y.get("time_assumed")
                or (y.get("original_slot"), y.get("day"), y.get("period_start"), y.get("period_end"))
                != (q, q // spd, q % spd + 1, q % spd + x["duration"])):
            errors.add("DURATION")
        shared = {j for j in left if j != i and reps.get(j, j) == reps.get(i, i) and slots[j] == q}
        blocks = sc.khoi_ca_hoc(context["sections"][i])
        if not shared and blocks and not sc._gon_trong_khoi(q, x["duration"], spd, blocks):
            errors.add("BLOCK")
        for t in team:
            if any(t in left[j][0] for j in shared):
                continue
            teacher = before["teachers"][t]
            simulated = t in (domains or {}) or teacher.get("availability_source") == "generated"
            allowed = (domains or {}).get(t, windows.get(t, []))
            if (teacher.get("placeholder") or (simulated and (mode != "test" or q // spd > sc.max_day_index(teacher["type"])))
                    or (not simulated and teacher.get("availability_source") != "declared")
                    or not set(range(q, q + x["duration"])).issubset(allowed)):
                errors.add("AVAILABILITY")
    for group in sc.cac_nhom_hoc_chung(before):
        if any(left.get(i) != right.get(i) for i in group) and len({right.get(i, ((), None))[1] for i in group}) > 1:
            errors.add("SHARED_SESSION")
    was, old_rooms = _conflicts(before, left)
    now, new_rooms = _conflicts(proposal, right)
    if now - was or any(n > old_rooms.get(k, 0) for k, n in new_rooms.items()):
        errors.add("NEW_CONFLICT")
    return {"ok": not errors, "errors": sorted(errors)}
