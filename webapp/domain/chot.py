# -*- coding: utf-8 -*-
"""CHOT LICH THEO LOP HOC PHAN: khoa gio cua tung lop va mo ra khi can.

Chot lich la mot CAM KET voi giang vien. Moi lop hoc phan duoc chot doc lap, cac
lop con lai van de he thong xep tiep ma khong lam xe dich lop da chot.
"""

import copy
import datetime

import scheduler_core as sc
from domain.hoc_chung import thanh_vien
from domain.time_rules import apply_section_time
from state import DAY_LABELS_VN, KHONG_TRUYEN, STATE


def slot_dang_hien(data, sid):
    """Slot cua mot lop DANG HIEN tren luoi Thoi khoa bieu, theo dung thu tu uu
    tien ma man do dung: ghim tay > ket qua GD2 > ket qua GD1 > gio da ghi san o
    lop. None = lop nay chua o dau ca."""
    ov = STATE["overrides"].get(sid)
    if ov and ov.get("slot") is not None:
        return ov["slot"]
    for res in (STATE.get("residentResult"), STATE.get("guestResult")):
        for l in (res or {}).get("lessons") or []:
            if l["id"] == sid:
                return l["slot"]
    if not (data["sections"][sid].get("time_assumed")):
        return data["sections"][sid].get("original_slot")
    return None


def lop_cua_hoc_phan(data, course_id):
    return [s for s in data["sections"].values() if s.get("course_id") == course_id]


def gio_doi(s, time_info):
    """Yeu cau nay co lam DOI gio cua lop khong? time_info=None nghia la "de he
    thong tu xep" - voi lop dang co gio chot thi do CUNG la mot thay doi."""
    if time_info is None:
        return not s.get("time_assumed")
    return (bool(s.get("time_assumed"))
            or s.get("day") != time_info["day"]
            or s.get("period_start") != time_info["period_start"]
            or s.get("period_end") != time_info["period_end"])


def _nhan_lop(data, s):
    hp = data.get("courses", {}).get(s.get("course_id")) or {}
    return s.get("class_code") or hp.get("name") or f'#{s.get("id")}'


def khoa_vi_da_chot(data, section_id, time_info=KHONG_TRUYEN):
    """Loi (str) neu thao tac nay dung vao GIO cua mot lop DA CHOT - hoac None.

    Chot lich la mot cam ket voi giang vien; sua gio le tren bang sau do lam ban
    chinh thuc va ban da bao cho GV lech nhau ma khong ai thay. Muon doi gio thi
    phai BO CHOT truoc - mot thao tac co y thuc, co ghi lai.

    KHOA DUNG PHAN GIO, khong khoa ca ban ghi: sau khi nhap file van con phai sua
    ma lop sai, ten GV thieu, email, dia diem... Truyen `time_info` (dang ma
    sections.validate_section_body tra ve) de so: gio KHONG doi thi cho qua.
    """
    s = data["sections"].get(section_id)
    if s is None:
        return None
    if time_info is not KHONG_TRUYEN and not gio_doi(s, time_info):
        return None

    chot = s.get("chot")
    if chot:
        return (f"Lớp học phần “{_nhan_lop(data, s)}” đã chốt lịch "
                f"({chot.get('by')}, {(chot.get('at') or '')[:16].replace('T', ' ')}). "
                f"Bỏ chốt lớp học phần trước khi sửa giờ.")

    # HOC CHUNG: khoa lan theo NHOM. Lop nay chua chot, nhung sua gio no cung lam
    # doi gio cua thanh vien da chot vi solver ep ca nhom cung slot.
    for sid_khac in thanh_vien(data, section_id):
        if sid_khac == section_id:
            continue
        s2 = data["sections"].get(sid_khac) or {}
        chot2 = s2.get("chot")
        if chot2:
            return (f"Lớp này học chung buổi với “{_nhan_lop(data, s2)}” đã chốt lịch "
                    f"({chot2.get('by')}, {(chot2.get('at') or '')[:16].replace('T', ' ')}). "
                    f"Bỏ chốt lớp đó, hoặc tách nhóm học chung, trước khi sửa giờ.")
    return None


def chot_lop_hoc_phan(data, section_id, nguoi, ghi_chu):
    """Chot lich mot lop: lay gio dang hien, ghi thanh gio chinh thuc va ghim lai.

    Ghim qua STATE['overrides'] chu khong chi ghi gio vao lop: overrides la co che
    manh nhat o CA HAI pha (xem domain/pinning.py) nen giai lai bao nhieu lan lop
    nay cung dung yen. `truoc` luu trang thai gio de bo chot tra lai dung nhu cu.
    """
    s = data["sections"].get(section_id)
    if s is None:
        return "Không tìm thấy lớp học phần."
    if s.get("chot"):
        return "Lớp học phần này đã được chốt."

    slot = slot_dang_hien(data, section_id)
    if slot is None:
        return "Chưa chốt được: lớp học phần này chưa có giờ. Hãy xếp hoặc nhập giờ trước."

    truoc = {
        "day": s.get("day"), "periodStart": s.get("period_start"),
        "periodEnd": s.get("period_end"), "timeAssumed": bool(s.get("time_assumed")),
    }
    day, period0 = divmod(slot, data["params"]["slotsPerDay"])
    teacher = data["teachers"][s["teacher_id"]]
    apply_section_time(data, section_id, teacher, s["duration"], {
        "day": day, "period_start": period0 + 1,
        "period_end": period0 + s["duration"],
    })
    STATE["overrides"][section_id] = {
        "slot": slot, "reason": "Đã chốt lịch lớp học phần", "problem": None,
    }
    STATE["bo_ghim"].discard(section_id)
    s["chot"] = {
        "at": datetime.datetime.now().isoformat(timespec="seconds"),
        "by": (nguoi or "").strip() or "Giáo vụ",
        "note": (ghi_chu or "").strip(),
        "truoc": truoc,
    }
    return None


def bo_chot_lop_hoc_phan(data, section_id):
    """Mo lai mot lop da chot, go ghim va tra gio ve trang thai truoc khi chot."""
    s = data["sections"][section_id]
    chot = s.get("chot") or {}
    cu = chot.get("truoc")
    STATE["overrides"].pop(section_id, None)
    teacher = data["teachers"][s["teacher_id"]]
    if cu is None or cu.get("timeAssumed") or cu.get("day") is None:
        apply_section_time(data, section_id, teacher, s["duration"], None)
        STATE["bo_ghim"].add(section_id)
    else:
        apply_section_time(data, section_id, teacher, s["duration"], {
            "day": cu["day"], "period_start": cu["periodStart"],
            "period_end": cu["periodEnd"],
        })
        STATE["bo_ghim"].discard(section_id)
    s.pop("chot", None)


def chuyen_chot_hoc_phan_cu(data):
    """Chuyen snapshot cu co course.chot thanh section.chot ma khong mat lich su."""
    for course_id, course in data.get("courses", {}).items():
        chot_cu = course.get("chot")
        if not chot_cu:
            continue
        truoc = chot_cu.get("truoc") or {}
        metadata = {k: v for k, v in chot_cu.items() if k not in ("truoc", "soLop")}
        for s in lop_cua_hoc_phan(data, course_id):
            if s.get("chot"):
                continue
            s["chot"] = {**metadata, "truoc": truoc.get(str(s["id"]))}
        course.pop("chot", None)


def bo_chot_doi_gio_va_chot_lai(
    data,
    section_id,
    slot,
    *,
    nguoi=None,
    reason=None,
    confirm_manual_lock=False,
):
    """Atomic 1-buoc cho man Thoi khoa bieu: bo chot -> doi gio -> khoa chot lai.

    - Chi dung cho lop do khoa xep (khong dung cho lop don vi khac dieu phoi).
    - Dong bo toan bo thanh vien trong cung nhom Hoc chung.
    - Lop chot tu dong khi Nhap tu Excel (tuFile=True): cho chay thang.
    - Lop chot tay boi nguoi dung (!tuFile): bat buoc confirm_manual_lock=True,
      neu chua xac nhan tra ve 409 kem danh sach lop dang chot de UI hien popup
      xac nhan 1 buoc ngay tai cho.
    - Neu bat ky buoc nao loi, rollback nguyen trang STATE.
    """
    from domain.hoan_tac import dat_moc
    from domain.luoi import attach_ca_hai, dong_bo_ket_qua
    from domain.pinning import detect_move_conflict
    from snapshot import save_snapshot

    s = data.get("sections", {}).get(section_id)
    if s is None:
        return None, (f"Không tìm thấy lớp học phần id={section_id}.", 400, {})

    if not sc.khoa_phai_xep(s):
        return None, (
            "Lớp này do đơn vị khác điều phối — khoa không đổi giờ được. "
            "Bỏ đánh dấu “Bỏ qua” ở Dữ liệu học phần nếu muốn tự xếp.",
            409,
            {},
        )

    p = data["params"]
    spd = p["slotsPerDay"]
    day, period = divmod(slot, spd)
    cung_buoi = thanh_vien(data, section_id) or [section_id]

    for sid in cung_buoi:
        sec = data["sections"].get(sid)
        if not sec:
            continue
        if not (0 <= day < p["numDays"]) or period + sec["duration"] > spd:
            return None, ("Khung giờ không hợp lệ (vượt ngày hoặc vượt tiết).", 400, {})
        if day > sc.max_day_index(sec["teacher_type"]):
            max_label = DAY_LABELS_VN[sc.max_day_index(sec["teacher_type"])]
            nhan = "Thỉnh giảng" if sec["teacher_type"] == "GUEST" else "Cơ hữu"
            return None, (f"{nhan} chỉ được dạy tới {max_label}.", 400, {})

    locked_sids = [sid for sid in cung_buoi if data["sections"].get(sid, {}).get("chot")]
    manual_locks = []
    for sid in locked_sids:
        sec = data["sections"][sid]
        chot = sec.get("chot") or {}
        if not chot.get("tuFile"):
            manual_locks.append({
                "sectionId": sid,
                "classCode": _nhan_lop(data, sec),
                "by": chot.get("by") or "Giáo vụ",
                "at": chot.get("at") or "",
                "note": chot.get("note") or "",
                "tuFile": False,
            })

    if manual_locks and not confirm_manual_lock:
        return None, (
            "Lớp học phần đã được chốt tay trước đó. Xác nhận để tự bỏ chốt, dời giờ mới rồi chốt lại.",
            409,
            {"needsManualLockConfirm": True, "lockedSections": manual_locks},
        )

    clean_reason = (reason or "").strip() or None
    conflict = detect_move_conflict(data, section_id, slot)
    if conflict and not clean_reason:
        return None, (
            "Ô này đang trùng giờ giảng viên hoặc hết phòng — cần ghi lý do để xác nhận.",
            409,
            {"conflict": conflict},
        )

    # Backup toan bo STATE de rollback neu bat ky buoc nao loi giua chung.
    backup = {
        "data": copy.deepcopy(STATE["data"]),
        "overrides": copy.deepcopy(STATE["overrides"]),
        "bo_ghim": set(STATE["bo_ghim"]),
        "guestResult": copy.deepcopy(STATE["guestResult"]),
        "residentResult": copy.deepcopy(STATE["residentResult"]),
        "moc_hoan_tac": copy.deepcopy(STATE.get("moc_hoan_tac")),
    }

    try:
        dat_moc(f"Trước khi dời & chốt lại {_nhan_lop(data, s)}", persist=False)
        old_slots = {sid: slot_dang_hien(data, sid) for sid in cung_buoi}
        old_chots = {sid: copy.deepcopy(data["sections"][sid].get("chot")) for sid in locked_sids}

        # Buoc 1: Bo chot tat ca thanh vien dang chot trong nhom.
        for sid in locked_sids:
            bo_chot_lop_hoc_phan(data, sid)

        # Buoc 2: Doi gio cho ca nhom hoc chung (hoac lop don le).
        for sid in cung_buoi:
            sec = data["sections"][sid]
            teacher = data["teachers"][sec["teacher_id"]]
            apply_section_time(data, sid, teacher, sec["duration"], {
                "day": day,
                "period_start": period + 1,
                "period_end": period + sec["duration"],
            })
            STATE["overrides"][sid] = {
                "slot": slot,
                "reason": clean_reason or "Đã dời và chốt lại",
                "problem": conflict,
            }
            STATE["bo_ghim"].discard(sid)

        # Buoc 3: Khoa chot lai dung cac thanh vien von dang chot.
        new_label = sc.slot_label(slot, spd)
        signer = (nguoi or "").strip() or "Trợ lý khoa"
        for sid in locked_sids:
            old_c = old_chots.get(sid) or {}
            old_slot = old_slots.get(sid)
            old_label = sc.slot_label(old_slot, spd) if old_slot is not None else None
            move_note = f"Dời từ {old_label} sang {new_label}" if old_label else f"Dời sang {new_label}"
            old_note = (old_c.get("note") or "").strip()
            parts = []
            if old_note and old_note != "Giờ đã chốt trong file":
                parts.append(old_note)
            parts.append(move_note)
            if clean_reason:
                parts.append(f"Lý do: {clean_reason}")
            err = chot_lop_hoc_phan(data, sid, signer, " · ".join(parts))
            if err:
                raise RuntimeError(err)
            if old_c.get("truoc") is not None:
                data["sections"][sid]["chot"]["truoc"] = old_c["truoc"]
            if conflict:
                STATE["overrides"][sid]["problem"] = conflict

        dong_bo_ket_qua(data, cung_buoi)
        attach_ca_hai(data)
        save_snapshot(metadata={"moc_hoan_tac": STATE["moc_hoan_tac"]})
    except Exception:
        STATE.update(backup)
        raise

    course = data.get("courses", {}).get(s.get("course_id")) or {}
    return {
        "sectionId": section_id,
        "slot": slot,
        "day": day,
        "period": period,
        "relockedSectionIds": locked_sids,
        "movedSectionIds": cung_buoi,
        "classCode": s.get("class_code"),
        "courseName": course.get("name"),
    }, None
