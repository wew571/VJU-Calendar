"""Validate the merged grid, including fixed lessons outside the selected scope."""
import scheduler_core as sc
from domain.automatic_schedule import _valid_time
from domain.imported_conflict_repair import is_import_lock
from domain.nhom_sinh_vien import cac_cap_can_ne
from domain.schedule_comparison import _counts
from domain.teacher_replacement import teacher_ids


def _grid(data):
    return {sid: (teacher_ids(s), s["original_slot"]) for sid, s in data["sections"].items()
            if not s.get("time_assumed") and s.get("original_slot") is not None}


def validate_application(before, after, inside):
    previous, applied = _grid(before), _grid(after)
    waiting = inside - applied.keys()
    if waiting:
        return f"Còn {len(waiting)} buổi chưa có giờ trong phạm vi. Hãy hoàn tất xếp lịch."
    for sid in inside:
        team, _ = applied[sid]
        if not team or any(tid not in after["teachers"] or after["teachers"][tid].get("placeholder")
                           for tid in team):
            return "Còn buổi chưa được phân công giảng viên trong phạm vi."
    for sid, section in before["sections"].items():
        if previous.get(sid) == applied.get(sid):
            continue
        if sid not in inside or (section.get("chot") and not is_import_lock(section)):
            return "Không thể thay đổi lớp đã chốt hoặc ngoài phạm vi."
        if sid not in applied or not _valid_time(after, section, applied[sid][1]):
            return "Khung giờ không hợp lệ."
        if any(after["teachers"][tid].get("availability_source") == "generated"
               for tid in applied[sid][0]):
            return "Không thể áp dụng lịch dựa trên giờ giả lập."
    for group in sc.cac_nhom_hoc_chung(after):
        if inside.intersection(group) and len({applied.get(i, (None, None))[1] for i in group}) > 1:
            return "Các lớp học chung phải cùng khung giờ."
    counts, _ = _counts(after, applied, inside, cac_cap_can_ne(after))
    if any(counts.values()):
        return "Lịch còn xung đột giảng viên, sinh viên, phòng hoặc cơ sở. Hãy kiểm tra lại."


def restore_payload(plan):
    """Replay compatible slots on today's inputs. Never resurrect obsolete teacher data."""
    from domain import pham_vi, schedule_versions
    from domain.luoi import _goi_ket_qua, buoi_tren_luoi, attach_ca_hai
    from domain.schedule_comparison import grid_assignments
    from state import isolated_state

    payload = plan["payload"]
    results = payload["results"]
    with isolated_state() as work:
        data = work["data"]
        inside = pham_vi.sids_thuoc(data, plan["scope"])
        old = grid_assignments(payload, results["guestResult"], results["residentResult"])
        current = _grid(data)
        if payload["params"] != data["params"]:
            raise ValueError("Cấu hình đã thay đổi. Hãy xếp lại.")
        for sid in inside & old.keys():
            team, slot = old[sid]
            s, prior = data["sections"][sid], payload["sections"][sid]
            if (team != teacher_ids(s) or any(prior.get(k) != s.get(k) for k in ("course_id", "duration"))
                    or not _valid_time(data, s, slot)):
                raise ValueError("Buổi học hoặc giảng viên đã đổi. Hãy xếp lại.")
            if current.get(sid) == old[sid]:
                continue
            if s.get("chot") or any(
                data["teachers"][tid].get("availability_source") != "declared" or
                not set(range(slot, slot + s["duration"])).issubset(data["manual_teacher_windows"].get(tid, []))
                for tid in team
            ):
                raise ValueError("Giờ đã chốt hoặc không còn phù hợp với giờ rảnh hiện tại.")
            current[sid] = old[sid]
            work["overrides"][sid] = {"slot": slot, "reason": "Khôi phục phương án", "problem": None}
        for key, kind in (("guestResult", "GUEST"), ("residentResult", "RESIDENT")):
            lessons = [buoi_tren_luoi(data, data["sections"][sid], slot)
                       for sid, (_, slot) in current.items() if data["sections"][sid]["teacher_type"] == kind]
            work[key] = _goi_ket_qua(data, kind, lessons)
        work["pham_vi"] = plan["scope"]
        attach_ca_hai(data)
        return schedule_versions.capture(work, {**payload["options"], "phase": "restored"})
