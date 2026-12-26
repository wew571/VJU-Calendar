"""Restrict the Excel preview to reservations competing with waiting classes."""
from collections import Counter

import scheduler_core as sc
from domain.bo_qua import la_don_vi_dieu_phoi
from domain.imported_conflict_repair import is_import_lock
from domain.nhom_sinh_vien import cac_cap_can_ne
from domain.teacher_replacement import _conflicts, _other_conflicts, teacher_ids


def repair_candidates(data, blocked_ids, scope, overrides, visible):
    if not blocked_ids:
        return
    sections = data["sections"]
    allowed = {i for i in scope if visible.get(i) is not None
               and sc.khoa_phai_xep(sections[i])
               and not la_don_vi_dieu_phoi(data, sections[i])
               and is_import_lock(sections[i])
               and not sections[i].get("time_assumed")
               and sections[i].get("time_source") != "manual"
               and (not (overrides or {}).get(i) or overrides[i] == {
                   "slot": sections[i].get("original_slot"), "reason": "Giờ đã chốt trong file"})
               and not any(data["teachers"][t].get("placeholder") for t in teacher_ids(sections[i]))}
    # Identical code/time rows can be an unconfirmed co-teaching team.
    # Never split them while resolving an unrelated scheduling gap.
    representatives = sc.dai_dien_hoc_chung(data)
    sessions = {}
    for i, section in sections.items():
        code = (section.get("class_code") or "").strip().casefold()
        if code and visible.get(i) is not None:
            sessions.setdefault((code, visible[i]), []).append(i)
    for members in sessions.values():
        if len({representatives.get(i, i) for i in members}) > 1:
            allowed.difference_update(members)
    instructors = {tid for i in blocked_ids for tid in teacher_ids(sections[i])}
    direct = {i for i in allowed if instructors.intersection(teacher_ids(sections[i]))}
    pairs = cac_cap_can_ne(data)
    related = {other for a, b in pairs for i, other in ((a, b), (b, a)) if i in blocked_ids}
    fixed = {i: (teacher_ids(s), visible[i]) for i, s in sections.items() if visible.get(i) is not None}
    clashes, _, _ = _other_conflicts(data, fixed, pairs)
    # Opening a reservation also forces the solver to resolve its old clashes.
    # Try a smaller neighborhood first to avoid unrelated changes.
    existing = {i for pair in clashes | _conflicts(data, fixed) for i in pair}
    room_types = {sections[i]["room_type"] for i in blocked_ids}
    loads = Counter()
    for i, s in sections.items():
        slot = visible.get(i)
        if slot is not None and s["room_type"] in room_types:
            loads.update((s["room_type"], q) for q in range(slot, slot + s["duration"]))
    for i in allowed:
        s = sections[i]
        pool = data["params"]["ltPool" if s["room_type"] == "LT" else "labPool"]
        if any(loads[s["room_type"], q] >= pool for q in range(visible[i], visible[i] + s["duration"])):
            related.add(i)
    expanded = direct | (related & allowed)
    for candidates in (direct - existing, expanded - existing, direct, expanded):
        for group in sc.cac_nhom_hoc_chung(data):
            if candidates.intersection(group):
                if allowed.issuperset(group) and len({visible[i] for i in group}) == 1:
                    candidates.update(group)
                else:
                    candidates.difference_update(group)
        if candidates:
            yield candidates
