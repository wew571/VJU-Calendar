"""Inspect the inputs allowed by each solver, without solving or changing STATE."""
import scheduler_core as sc
from domain import pham_vi as pv
from domain.automatic_schedule import _options, _valid_time
from domain.bo_qua import la_don_vi_dieu_phoi
from domain.imported_conflict_repair import is_import_lock
from domain.teacher_replacement import teacher_ids


def check_readiness(data, scope, mode, tester_mode=False):
    sections = data["sections"]
    inside = {sid for sid in pv.sids_thuoc(data, scope) if sc.khoa_phai_xep(sections[sid])}
    issues = []

    def issue(sid, reason, teacher=None, blocking=False):
        s = sections[sid]
        issues.append({"sectionId": sid, "classCode": s.get("class_code"),
                       "courseName": s.get("course_name"), "reason": reason,
                       "severity": "blocking" if blocking else "warning",
                       "teacherId": teacher, "action": "teacher" if teacher is not None else "section"})

    if mode == "steps":
        # Only these sections block the guest phase. Residents may still be
        # assigned in the second phase, which has different availability rules.
        for s in sc.guest_sections_can_thu_gio(data, chi_xet=inside):
            tid = s["teacher_id"]
            if data["teachers"][tid].get("placeholder"):
                issue(s["id"], "MISSING_TEACHER", blocking=True)
            else:
                issue(s["id"], "NO_CONFIRMED_WINDOW" if s.get("availability_assumed")
                      else "NO_VALID_WINDOW", tid, blocking=True)
        for sid in sorted(inside):
            s = sections[sid]
            if s["teacher_type"] == "RESIDENT" and any(
                    data["teachers"][t].get("placeholder") for t in teacher_ids(s)):
                issue(sid, "MISSING_TEACHER")
    else:
        groups = [set(g) for g in sc.cac_nhom_hoc_chung(data) if inside.intersection(g)]
        grouped = set().union(*groups)
        slots = {}
        for sid in sorted(inside):
            s = sections[sid]
            tids = teacher_ids(s)
            if s.get("chot") and not is_import_lock(s):
                if any(data["teachers"][t].get("placeholder") for t in tids):
                    issue(sid, "MISSING_TEACHER")
                if s.get("time_assumed") or not _valid_time(data, s, s.get("original_slot")):
                    issue(sid, "INVALID_MANUAL_TIME")
                    slots[sid] = set()
                else:
                    slots[sid] = {s["original_slot"]}
                continue
            options, reason = _options(data, s, tester_mode, sid not in grouped)
            slots[sid] = {slot for slot, _ in options}
            if not options:
                if reason == "MISSING_TEACHER" and la_don_vi_dieu_phoi(data, s) and not s.get("time_assumed") and _valid_time(data, s, s.get("original_slot")):
                    continue
                sources = {"declared", "generated"} if tester_mode else {"declared"}
                target = next((t for t in tids if data["teachers"][t].get("availability_source")
                               not in sources), tids[0])
                issue(sid, reason, None if reason == "MISSING_TEACHER" else target)
        for group in groups:
            campuses = {sc.khu_vuc(sections[sid]) for sid in group} - {None, ""}
            # A skipped external section still reserves its recorded time.
            members = group & inside
            common = set.intersection(*(slots[sid] for sid in members))
            for sid in group - inside:
                s = sections[sid]
                if not s.get("time_assumed") and _valid_time(data, s, s.get("original_slot")):
                    common.intersection_update({s["original_slot"]})
            if len(campuses) > 1 or not common:
                for sid in sorted(members):
                    issue(sid, "SHARED_SESSION")

    affected = len({item["sectionId"] for item in issues})
    return {"mode": mode, "scope": scope, "total": len(inside), "affected": affected,
            "issues": issues, "testerMode": tester_mode,
            "canRun": bool(inside) and not any(i["severity"] == "blocking" for i in issues)}
