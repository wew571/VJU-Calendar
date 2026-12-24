# -*- coding: utf-8 -*-
"""SUA TAY TREN LUOI THOI KHOA BIEU: keo-tha, bo ghim, luu thoi khoa bieu."""

import copy
import datetime

from flask import Blueprint, g, jsonify, request

from api.plan_context import plan_operation
from api.common import can_du_lieu, loi, tra_du_lieu
from domain.chot import khoa_vi_da_chot
from domain.hoc_chung import thanh_vien
from domain.imported_conflict_repair import is_import_lock
from domain.luoi import attach_ca_hai, buoi_tren_luoi, dong_bo_ket_qua, lich_ban_dau
from domain.pinning import bo_ghim_ca_nhom, detect_move_conflict
from domain.time_rules import apply_section_time, overlaps
from domain.hoan_tac import dat_moc, hoan_tac
from snapshot import PersistenceError, save_snapshot
from domain.schedule_versions import Stale
from state import DAY_LABELS_VN, STATE
from domain.teacher_replacement_draft import apply_replacement, discard_replacement

import scheduler_core as sc

bp = Blueprint("schedule", __name__)


@bp.post("/api/move-lesson")
@plan_operation("edit")
@can_du_lieu
def api_move_lesson(data):
    """Giao vu keo 1 buoi hoc sang o gio khac ('sua tay'). KHONG bi chan boi
    trung GV/het phong (dong 2 - cho phep vi pham rang buoc), nhung PHAI ghi ly
    do neu o do dang co van de. Buoi duoc GHIM (dong 1): luu vao STATE['overrides']
    de lan 'Giai lai' ke tiep CP-SAT chi con dung 1 lua chon la giu buoi nay o
    day (xem domain/pinning.py).
    Ngay sau khi luu, PATCH ngay ket qua dang cache (STATE['guestResult'] hoac
    ['residentResult']) de luoi hien vi tri moi TUC THI, khong phai cho giai lai
    moi thay doi tren man hinh.
    Authz kiểm tra vai trò, plan_operation kiểm tra chủ và phạm vi trước khi sửa."""
    body = request.get_json(force=True)
    try:
        section_id = int(body["sectionId"])
        slot = int(body["slot"])
    except (KeyError, TypeError, ValueError):
        return loi("Thiếu hoặc sai sectionId/slot.")
    reason = (body.get("reason") or "").strip() or None
    s = data["sections"].get(section_id)
    if not s:
        return loi(f"Không tìm thấy buổi #{section_id}.")

    # Lop do DON VI KHAC dieu phoi: van hien tren luoi (gio da chot, sinh vien dang
    # hoc that - xem domain/bo_qua.py) nhung khoa KHONG duoc doi gio cua ho. Chan o
    # day chu khong chi tat `draggable` o frontend: giao vu co the dang mo hai tab.
    #
    # PHAI dung TRUOC phep kiem "da chot lich": gan het lop loai nay deu co gio
    # chot san trong file, nen neu de sau thi nguoi dung nhan duoc loi "bo chot hoc
    # phan truoc khi sua gio" - lam theo xong van bi tu choi, va khong hieu tai sao.
    if not sc.khoa_phai_xep(s):
        return loi("Lớp này do đơn vị khác điều phối — khoa không đổi giờ được. "
                   "Bỏ đánh dấu “Bỏ qua” ở Dữ liệu học phần nếu muốn tự xếp.", 409)

    # Mon da chot lich = da cam ket voi giang vien -> khong keo-tha di cho khac
    # duoc nua. Chan o day chu khong chi an nut o frontend: giao vu co the dang
    # mo hai tab, ban luoi ben kia chua biet mon vua duoc chot.
    khoa = khoa_vi_da_chot(data, section_id)
    if khoa:
        return loi(khoa, 409, locked=True)

    p = data["params"]
    day, period = divmod(slot, p["slotsPerDay"])
    if not (0 <= day < p["numDays"]) or period + s["duration"] > p["slotsPerDay"]:
        return loi("Khung giờ không hợp lệ (vượt ngày hoặc vượt tiết).")
    if day > sc.max_day_index(s["teacher_type"]):
        max_label = DAY_LABELS_VN[sc.max_day_index(s["teacher_type"])]
        nhan = "Thỉnh giảng" if s["teacher_type"] == "GUEST" else "Cơ hữu"
        return loi(f"{nhan} chỉ được dạy tới {max_label}.")

    conflict = detect_move_conflict(data, section_id, slot)
    if conflict and not reason:
        return loi("Ô này đang trùng giờ giảng viên hoặc hết phòng — cần ghi lý do để xác nhận.",
                   409, conflict=conflict)

    # HOC CHUNG: keo mot thanh vien la keo CA NHOM - chung la mot buoi, de lai
    # mot lop o o cu la nhom vo va lan Giai sau bao trung gio tro lai.
    cung_buoi = thanh_vien(data, section_id) or [section_id]
    for sid_khac in cung_buoi:
        STATE["overrides"][sid_khac] = {"slot": slot, "reason": reason, "problem": conflict}
        # Ghim tay de len tren moi thu -> khong con la lop "de he thong xep lai".
        STATE["bo_ghim"].discard(sid_khac)

    for part in (STATE["guestResult"], STATE["residentResult"]):
        if part:
            part.pop("comparison", None)
    for sid in cung_buoi:
        section = data["sections"][sid]
        key = "guestResult" if section["teacher_type"] == "GUEST" else "residentResult"
        result = STATE[key]
        if result is None:
            result = lich_ban_dau(data)[0 if key == "guestResult" else 1]
            STATE[key] = result
        lesson = next((row for row in result["lessons"] if row["id"] == sid), None)
        if lesson is None:
            result["unplaced"] = [row for row in result.get("unplaced", []) if row["id"] != sid]
            result["lessons"].append(buoi_tren_luoi(data, section, slot))
            result["placedCount"] = result.get("placedCount", 0) + 1
        else:
            lesson.update(day=day, period=period, slot=slot, usedWindowLabel=sc.slot_label(slot, p["slotsPerDay"]))
    attach_ca_hai(data)

    return jsonify({
        "sectionId": section_id, "slot": slot, "day": day, "period": period,
        "reason": reason, "problem": conflict,
        "guestResult": STATE["guestResult"], "residentResult": STATE["residentResult"],
    })


@bp.post("/api/clear-override")
@plan_operation("edit")
@can_du_lieu
def api_clear_override(data):
    """Bo ghim 1 buoi. Chi anh huong lan 'Giai lai' KE TIEP (CP-SAT duoc tu do
    chon lai cho buoi do) - khong tu lui vi tri dang hien tren luoi, giong cach
    ban ghim cung chi thuc su co hieu luc tu lan giai ke tiep. Van tra ve
    guestResult/residentResult da cap nhat (giong /api/move-lesson) de frontend
    go ngay 'nhan ghim' tren the, du vi tri chua doi."""
    body = request.get_json(force=True)
    section_id = int(body["sectionId"])
    khoa = khoa_vi_da_chot(data, section_id)
    if khoa:
        return loi(khoa, 409, locked=True)
    STATE["overrides"].pop(section_id, None)
    # Xoa khoi overrides thoi la CHUA DU voi lop co gio chot trong file: solver van
    # ghim theo original_slot/submissions nen lan giai sau lop nam nguyen cho cu.
    # Ghi vao STATE['bo_ghim'] de ca hai duong ghim cung tha lop nay ra.
    if section_id in data["sections"]:
        STATE["bo_ghim"].add(section_id)
    # HOC CHUNG: tha mot nua thi lan Giai sau mot lop bi ghim cho cu, mot lop tu do
    # chon - hai lop "cung mot buoi" khong con o cung o gio.
    cung_nhom = bo_ghim_ca_nhom(data, section_id)

    attach_ca_hai(data)
    return jsonify({
        "sectionId": section_id, "cleared": True, "hocChungAlso": cung_nhom,
        "guestResult": STATE["guestResult"], "residentResult": STATE["residentResult"],
    })


@bp.post("/api/manual/save-schedule")
@plan_operation("apply")
@can_du_lieu
def api_save_schedule(data):
    return save_selected(data)


def save_selected(data):
    """'Lưu thời khoá biểu': đóng băng kết quả đang xem trên lưới (ghim tay >
    Giai đoạn 2 > Giai đoạn 1, đúng thứ tự ưu tiên detect_move_conflict/
    attach_override_metadata dùng) THÀNH dữ liệu chính thức của lớp học phần -
    ghi lại qua apply_section_time() (hàm nhập tay/import đang dùng, không tự
    viết lại), để cột Thứ/Tiết BĐ/Tiết KT ở màn 'Dữ liệu học phần' khớp với
    lưới. Không xoá guestResult/residentResult/overrides - chỉ sao chép giá trị
    sang sections, màn Thời khoá biểu hiển thị như cũ sau khi lưu."""
    if g.get("applying"):
        from domain.pham_vi import sids_thuoc
        scope = g.applying["scope"]
        if g.get("review_only") or g.get("publishing"):
            scope = dict(scope, programOnly=True)
        g.apply_ids = sids_thuoc(data, scope)
        if (g.get("review_only") or g.get("publishing")) and not g.apply_ids:
            return loi("Không có buổi riêng của chương trình để công bố.", 409)
        if g.get("publishing") or g.get("review_only"):
            from state import OFFICIAL
            # Draft metadata outside the program can predate another publication.
            STATE["overrides"] = {sid: ov for sid, ov in OFFICIAL["overrides"].items() if sid not in g.apply_ids} | {
                sid: ov for sid, ov in STATE["overrides"].items() if sid in g.apply_ids}
        options = g.applying["payload"]["options"]
        if options.get("testerMode") or options.get("importedRepairTestMode"):
            return loi("Phương án kiểm thử chỉ được xem.", 409)
    draft = STATE.get("teacher_replacement_draft")
    if draft and g.get("applying"):
        changes = set(draft.get("assignments", {})) | {item["sectionId"] for item in draft.get("changes", [])}
        if changes - g.apply_ids:
            return loi("Có thay đổi ngoài phạm vi được phép.", 403)
    if not draft:
        return _save_schedule(data)
    if draft.get("kind") == "automatic" and not draft["canSave"]:
        return loi("Chỉ lưu được phương án chính thức đã xếp đủ lớp, đủ giảng viên và hết xung đột trong phạm vi xếp.", 409)
    previous = {key: STATE[key] for key in ("data", "guestResult", "residentResult", "teacher_replacement_draft", "overrides", "bo_ghim")}
    working = copy.deepcopy(data)
    try:
        STATE["overrides"] = copy.deepcopy(previous["overrides"])
        STATE["bo_ghim"] = set(previous["bo_ghim"])
        if draft.get("kind") == "automatic":
            changed_teachers = _apply_automatic(working, draft["assignments"], g.current_user["username"])
            STATE.update(data=working, teacher_replacement_draft=None,
                         guestResult=copy.deepcopy(previous["guestResult"]),
                         residentResult=copy.deepcopy(previous["residentResult"]))
            STATE["residentResult"].pop("automaticSchedule", None)
            return _save_schedule(working, strict=True, replacement_count=changed_teachers,
                                  section_ids=draft["assignments"].keys())
        apply_replacement(working, g.current_user["username"])
        STATE["data"] = working
        STATE["guestResult"] = copy.deepcopy(STATE["guestResult"])
        STATE["residentResult"] = copy.deepcopy(STATE["residentResult"])
        STATE["teacher_replacement_draft"] = None
        STATE["residentResult"].pop("teacherRepair", None)
        return _save_schedule(working, strict=True, replacement_count=sum(
            item["fromTeacherId"] != item["toTeacherId"] for item in draft["changes"]),
            imported_count=sum(item.get("importedRepair", False) for item in draft["changes"]))
    except (PersistenceError, Stale):
        raise
    except Exception as exc:
        STATE.update(previous)
        return loi(f"Không thể lưu đề xuất xử lý xung đột: {exc}", 409)


def _apply_automatic(data, assignments, username):
    changed_teachers = 0
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    for sid, (team, slot) in assignments.items():
        section = data["sections"][sid]
        old_slot, old_teacher = section.get("original_slot"), section["teacher_id"]
        if is_import_lock(section) and slot != old_slot:
            section.setdefault("excel_preferred_slot", old_slot)
            section.pop("chot")
        if slot != old_slot or section.get("time_assumed"):
            section["time_source"] = "auto"
        if team[0] != old_teacher:
            changed_teachers += 1
            section.update(teacher_id=team[0], teacher_ids=list(team))
            section["replacement_teacher_ids"] = list(dict.fromkeys(
                [tid for tid in section.get("replacement_teacher_ids", []) if tid != team[0]] + [old_teacher]))
            data.setdefault("teacher_replacement_history", []).append({
                "sectionId": sid, "fromTeacherId": old_teacher, "toTeacherId": team[0],
                "fromSlot": old_slot, "toSlot": slot, "savedBy": username, "savedAt": now,
            })
        STATE["overrides"].pop(sid, None)
        STATE["bo_ghim"].discard(sid)
    return changed_teachers


def _save_schedule(data, strict=False, replacement_count=0, imported_count=0, section_ids=None):
    if STATE["guestResult"] is None and STATE["residentResult"] is None:
        return loi("Chưa có kết quả xếp để lưu.")

    if section_ids is None:
        section_ids = g.get("apply_ids")
    slots_per_day = data["params"]["slotsPerDay"]

    lessons_by_id = {}
    for res in (STATE["guestResult"], STATE["residentResult"]):
        if res:
            for l in res["lessons"]:
                lessons_by_id[l["id"]] = l

    saved_count = 0
    for sid, s in data["sections"].items():
        if section_ids is not None and sid not in section_ids:
            continue
        ov = STATE["overrides"].get(sid)
        slot = ov["slot"] if ov else None
        if slot is None:
            lesson = lessons_by_id.get(sid)
            if lesson is not None:
                slot = lesson["slot"]
        if slot is None:
            continue  # buoi chua tung duoc xep/ghim - giu nguyen, khong dung vao

        day, period0 = divmod(slot, slots_per_day)
        teacher = data["teachers"][s["teacher_id"]]
        was_auto = bool(s.get("time_assumed") or s.get("time_source") == "auto")
        apply_section_time(data, sid, teacher, s["duration"], {
            "day": day, "period_start": period0 + 1,
            "period_end": period0 + s["duration"],
        })
        if was_auto:
            s["time_source"] = "auto"
        saved_count += 1

    # Trang thai lich cho TOAN BO lop (khong chi cac lop vua luu) - quet trung
    # gio GV tren vi tri THUC vua ghi, dung lai cong thuc overlaps() o time_rules.
    by_teacher = {}
    for s in data["sections"].values():
        if s.get("day") is not None:
            for tid in s.get("teacher_ids") or [s["teacher_id"]]:
                by_teacher.setdefault(tid, []).append(s)

    problem_ids = set()
    for group in by_teacher.values():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                # HOC CHUNG: hai lop cung nhom la MOT buoi, cung gio la DUNG Y -
                # khong phai trung gio.
                if sc.cung_nhom_hoc_chung(data, a["id"], b["id"]):
                    continue
                slot_a = a["day"] * slots_per_day + (a["period_start"] - 1)
                slot_b = b["day"] * slots_per_day + (b["period_start"] - 1)
                if overlaps(slot_a, a["duration"], slot_b, b["duration"]):
                    problem_ids.add(a["id"])
                    problem_ids.add(b["id"])

    problem_count = missing_count = 0
    for s in data["sections"].values():
        if section_ids is not None and s["id"] not in section_ids:
            continue
        if s["id"] in problem_ids:
            s["schedule_status"] = "problem"
            problem_count += 1
        elif s.get("day") is None:
            s["schedule_status"] = "missing"
            missing_count += 1
        else:
            s["schedule_status"] = "scheduled"

    # Gio vua duoc ghi thanh gio CHINH THUC cua lop - dong bo lai luoi de nhan/
    # ten/giai doan cua tung buoi khop voi ban vua luu (vi tri khong doi: chinh
    # vi tri dang hien vua duoc sao sang sections).
    if g.get("applying"):
        from domain.plan_validation import validate_application
        from state import OFFICIAL
        error = validate_application(OFFICIAL["data"], data, g.apply_ids)
        if error:
            return loi(error, 409)
        if g.get("review_only"):
            return jsonify(valid=True)
        STATE["guestResult"], STATE["residentResult"] = lich_ban_dau(data)
        STATE["pham_vi"] = None
        STATE["bo_ghim"] = set()
        attach_ca_hai(data)
    else:
        dong_bo_ket_qua(data)
    checkpoint = dat_moc("lần lưu thời khoá biểu", persist=False)
    metadata = {"moc_hoan_tac": checkpoint}
    if g.get("publishing"):
        from api.publication import capture_publication
        metadata["published_schedule"] = capture_publication()
    saved = save_snapshot(metadata=metadata)
    if strict and not saved:
        raise RuntimeError("Database không xác nhận lưu dữ liệu.")
    return tra_du_lieu(data, savedCount=saved_count, problemCount=problem_count,
                       missingCount=missing_count, replacementSavedCount=replacement_count,
                       importedRepairSavedCount=imported_count)


@bp.post("/api/manual/hoan-tac")
@can_du_lieu
def api_hoan_tac(data):
    """"Huy thay doi": tra toan bo ve dung trang thai cua lan LUU gan nhat (hoac
    luc vua nap file, neu chua luu lan nao).

    Khac han "Bo ghim" (mot buoi) va nut "Huy" o banner keo-tha (mot buoi CHUA
    luu): cai nay quay lai CA MAN - gio cua moi lop, ghim, trang thai chot, nhom
    hoc chung va ca luoi dang hien."""
    discard_replacement()
    tt, err = hoan_tac()
    if err:
        return loi(err)
    return tra_du_lieu(STATE["data"], hoanTacVe=tt, phamVi=STATE.get("pham_vi"))
