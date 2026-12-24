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
