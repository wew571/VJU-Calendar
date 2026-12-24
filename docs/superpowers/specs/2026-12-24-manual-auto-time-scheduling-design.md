# Design: Immediate Auto Time Scheduling on Manual Entry (`Dữ liệu học phần`)

Date: 2026-12-24

## 1. Intent and Why

On the **Dữ liệu học phần** (`ManualEntryPage`) screen today:
- Checking **"Để hệ thống tự xếp giờ"** in `SectionEditDrawer` and clicking **Lưu** only clears the class's time (`time_assumed = True`) and leaves `Thứ/Tiết = —` without running any scheduler. From the user's perspective, checking the option and saving appears to do nothing.
- The toolbar has **"Tự động phân công giảng viên (M)"**, which runs CP-SAT and saves lecturer assignments directly to the database, but intentionally leaves auto-scheduled sections without a time (`chờ xếp giờ`).
- Running the timetable solver currently requires switching to the **Thời khoá biểu** page (`Xếp lịch tự động` / `Xếp từng bước`), which produces a preview draft rather than filling missing times directly in the table.

Users want gap-filling auto time scheduling directly on **Dữ liệu học phần**, preserving all existing scheduled/fixed/locked times and saving straight into the table and database, with toolbar behavior split by the existing **Chế độ kiểm thử (`testerMode`)** switch:
- **Normal / User mode (`testerMode = false`)**: separate buttons for lecturer assignment vs gap-filling time scheduling (scoped to visible filtered sections), plus immediate auto-scheduling on Save inside `SectionEditDrawer`.
- **Tester / Admin mode (`testerMode = true`)**: a merged one-click **"Tự động phân công & xếp giờ (K)"** button that fills all unassigned lecturers and all unscheduled times across the entire dataset in one atomic action.

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
1. Add a reusable CP-SAT gap-filling time scheduler (`webapp/domain/time_auto_schedule.py`) that finds conflict-free slots for unscheduled sections while keeping every already-scheduled, fixed, locked, and overridden section unchanged.
2. Support all VJU hard scheduling constraints in the gap-filler:
   - Single teachers and co-teaching teams (`teacher_ids`), including intersection of all co-teachers' availability windows.
   - Shared sessions (`hoc_chung`): schedule all members together on one slot, consuming one room capacity unit; align unscheduled members to a fixed member's slot when one exists.
   - Room pool capacity (`ltPool` for `LT`, `labPool` for `LAB`).
   - Student group non-overlap (`cac_cap_can_ne`).
   - Single campus per teacher per day (`khu_vuc`).
   - Campus session blocks (`khoi_ca_hoc`).
   - Availability sources by mode (`confirmed` = `declared` only; `test` = `declared` + `generated`, enforcing `max_day_index` for `generated` windows).
3. Persist results atomically in a single DB snapshot transaction with full `STATE` rollback on persistence failure, immediately synchronized to `guestResult`/`residentResult` (`dong_bo_ket_qua`).
4. Split toolbar behavior on `ManualEntryPage` via `useTesterMode()` for roles with `canManageData` (`assistant`):
   - `testerMode = false`: keep `Tự động phân công giảng viên (M)` and add `Tự động xếp giờ (N)` beside it.
   - `testerMode = true`: show one merged `Tự động phân công & xếp giờ (K)` button running both steps atomically across the entire dataset.
5. Make **"Để hệ thống tự xếp giờ"** + **Lưu** in `SectionEditDrawer` schedule immediately (using current `testerMode` to pick `confirmed` vs `test`), saving the found slot directly or keeping the section saved as waiting with a clear explanation if no conflict-free slot exists.

### Non-Goals
- Do not modify or replace `Xếp lịch tự động` (`POST /api/solve-automatic`) or `Xếp từng bước` on `SchedulePage`.
- Do not modify role page permissions (`ManualEntryPage` remains restricted to `assistant` / `manage_data`).
- Do not move or re-optimize sections that already have a committed, manual, locked, or overridden time.
- Do not replace teachers during standalone time scheduling (`assignTeachers = false`).

### Anti-Goals
- Never silently move or overwrite fixed, locked (`chot`), or manually overridden sections.
- Never overwrite a section's already-saved auto time when the user only edits non-scheduling metadata (e.g. notes, expected students).
- Never introduce a hard conflict (teacher double-booking, room overflow, student group clash, cross-campus same-day teaching, split `hoc_chung` group).
- Never lose form edits in `SectionEditDrawer` when immediate auto-scheduling cannot find a slot: the section must still be saved as waiting (`time_assumed = True`) and report the exact reason.
- Never trigger single-section CP-SAT during Excel import (`domain/excel_rows.py`) or existing API callers that do not pass `scheduleNow: true`.

## 3. Approaches Considered

1. **Approach 1 (Selected for Normal / User mode — `testerMode = false`)**: Separate `Tự động xếp giờ (N)` button beside `Tự động phân công giảng viên (M)` on `ManualEntryPage`, plus immediate auto-scheduling when saving with "Để hệ thống tự xếp giờ" checked in `SectionEditDrawer`.
   - *Tradeoffs*: Keeps missing-lecturer count and missing-time count distinct and transparent; lets users filter the table (e.g. `VJU`) and fill only visible missing times; single-class saves are greedy (earlier save claims a slot first), whereas bulk `Tự động xếp giờ (N)` optimizes all targeted unscheduled sections jointly.
2. **Approach 2 (Selected for Tester / Admin mode — `testerMode = true`)**: Merged one-click `Tự động phân công & xếp giờ (K)` button on `ManualEntryPage` that runs lecturer assignment and time scheduling across the entire dataset in one atomic transaction.
   - *Tradeoffs*: Fills an entire test dataset in one click instead of step-by-step; intentionally trades away granular per-step/per-filter control in favor of speed while in tester mode.
3. **Approach 3 (Not selected)**: Keep "Để hệ thống tự xếp giờ" + Save passive and add a separate manual "Tìm & xếp giờ ngay" button inside `SectionEditDrawer`.
   - *Tradeoffs*: Preserves passive Save semantics, but leaves the exact UX friction the user reported ("ticking the option and clicking Save still does nothing").

## 4. Detailed Design

### 4.1 Backend Domain: `webapp/domain/time_auto_schedule.py`

#### Eligible Targets (`unscheduled_sections(data, overrides=None, section_ids=None)`)
A section `sid` in `data["sections"]` is an eligible unscheduled target iff:
- `sc.khoa_phai_xep(s)` is True (not `bo_qua`).
- `not la_don_vi_dieu_phoi(data, s)`.
- If `section_ids is not None`: `sid in section_ids` (before `hoc_chung` expansion).
- Does NOT already have a committed or overridden time:
  - `(overrides or {}).get(sid, {}).get("slot") is None`, AND
  - `s.get("time_assumed") or s.get("original_slot") is None`.
- Note on locked sections without time (`s.get("chot")` is truthy while still unscheduled): include in `targets` only to emit `unresolved` reason `"LOCKED_WITHOUT_TIME"`, never schedule them.
- Note on `hoc_chung` expansion: if any eligible target belongs to a `hoc_chung` group, automatically pull all other eligible unscheduled members of that group into the target set so a shared session is never half-scheduled.

#### Pure Batch Solver (`auto_schedule_times(data, visible_slots, overrides=None, section_ids=None, mode="confirmed", time_limit=10)`)
- Validates `mode in ("confirmed", "test")`. Does not mutate `data`.
- **Target set & grouping**:
  - Partition targets into shared-session groups (`sc.cac_nhom_hoc_chung(data)`) and singleton groups `(sid,)`.
- **Fixed obstacles** (all sections NOT in `target_set` that have a valid slot in `visible_slots`):
  - Track `teacher_fixed[(tid, period)]`, `campus_fixed[(tid, day)]`, `room_fixed[(room_type, period)]`, `lesson_fixed` (deduplicated by `(representative, slot)`), `session_teachers` (deduplicated by `((representative, slot), tid)`), and `fixed_times[sid] = (slot, duration)`.
  - For external `bo_qua` sections (`not sc.khoa_phai_xep(section)`): still include their visible slot in `fixed_times` (student overlap), `teacher_fixed`, and `campus_fixed` (for non-placeholder teachers), but do NOT consume faculty `room_fixed` (matching `teacher_assignment.py` and `automatic_schedule.py`).
  - For fixed non-target sections with placeholder teachers: still count `room_fixed` and `fixed_times`, skip `teacher_fixed`/`campus_fixed` for placeholder teacher IDs.
- **Candidate slots per target section**:
  - Check placeholder teachers: if any `tid` in `teacher_ids(s)` has `teachers[tid].get("placeholder")`, fail with reason `"MISSING_TEACHER"`.
  - Check availability source: `accepted = {"declared", "generated"} if mode == "test" else {"declared"}`. If any `tid` in `teacher_ids(s)` has `teachers[tid].get("availability_source") not in accepted`, fail with reason `"NO_CONFIRMED_WINDOW"`.
  - Compute common free slots = intersection of `set(data.get("manual_teacher_windows", {}).get(tid, []))` across all `tid in teacher_ids(s)`.
  - Derive valid starts via `valid_starts_from_slots(common, duration, spd)`, filtered by:
    - Bounds: `0 <= slot < numDays * spd` and `slot % spd + duration <= spd`.
    - Generated-window day cap: if any `tid in teacher_ids(s)` has `availability_source == "generated"`, require `slot // spd <= sc.max_day_index(teachers[tid]["type"])`.
    - Session blocks: if `blocks = sc.khoi_ca_hoc(s)` is non-empty, require `sc._gon_trong_khoi(slot, duration, spd, blocks)`.
  - If empty, fail with reason `"NO_VALID_WINDOW"`.
- **Shared session group constraints**:
  - Check campus consistency across ALL members of the group (both fixed and target): if more than 1 non-empty campus exists, mark target members unresolved with `"SHARED_SESSION"`.
  - Check fixed members of the group: collect distinct slots `{visible_slots[x] for x in group if x not in target_set and visible_slots.get(x) is not None}`.
    - If more than 1 distinct fixed slot exists -> mark target members unresolved with `"SHARED_SESSION"`.
    - If exactly 1 fixed slot `S` exists -> restrict group candidate slots to `{S}` (and do not count an extra room unit at `S` because the fixed member already occupies that room).
    - **Fixed-anchor teacher availability exemption (codebase invariant):** In VJU-Calendar (`webapp/domain/availability.py:loi_gio_ranh_trung_gio_day`), a teacher's `manual_teacher_windows` strictly excludes slots where that teacher is already teaching (which includes `S` from the fixed `hoc_chung` peer). Therefore, when evaluating anchor slot `S` for an unscheduled member of that same shared session, any teacher `tid` already committed to that exact fixed session (`((rep, S), tid) in session_teachers`) is exempt from `availability_source`, `manual_teacher_windows`, `max_day_index`, and `khoi_ca_hoc` checks for `S` (while still ensuring `tid` has no *other* conflicting session at `S`). Any *additional* co-teacher on the unscheduled member who is not in `session_teachers` at `(rep, S)` must still pass full availability/window/day-cap/non-overlap checks, and student-group non-overlap + campus consistency still apply to all target members.
  - Intersect candidate slot sets across all target members of the group. If empty -> mark target members unresolved with `"SHARED_SESSION"` (unless a member already failed with `MISSING_TEACHER` or `NO_CONFIRMED_WINDOW`, preserve that specific reason on that member).
- **Hard CP-SAT constraints**:
  - Filter out any candidate slot for a group that directly conflicts with `teacher_fixed`, `campus_fixed`, `room_fixed` (when `new_room`), or any `fixed_times` student-pair neighbor.
  - Across target groups:
    - Teacher no-overlap per `(tid, period)` (`AddAtMostOne`).
    - Room pool capacity per `(room_type, period)`: `sum(flags) <= max(0, capacity[room_type] - room_fixed[room_type, period])`.
    - Single campus per `(tid, day)` (`AddMaxEquality` + `AddAtMostOne`).
    - Student group non-overlap (`sc._rang_buoc_nhom_sinh_vien` with `violation == 0`).
- **Objective**:
  - Primary: maximize number of scheduled target sections (`len(members) * W_COUNT`).
  - Secondary tie-breakers (strictly smaller than `W_COUNT`):
    1. Prefer matching `excel_preferred_slot` if present (`keeps_excel * W_EXCEL`).
    2. Prefer earlier slot index deterministically (`-(slot)` or `(max_slots - slot)` scaled below `W_EXCEL`) for reproducible, predictable scheduling.
- **Return report**:
  ```python
  {
      "mode": mode,
      "status": status_name,  # OPTIMAL / FEASIBLE / NO_TARGETS / NO_CANDIDATES / ...
      "total": len(targets),
      "scheduledCount": len(scheduled),
      "scheduled": [
          {
              "sectionId": sid,
              "classCode": s.get("class_code"),
              "courseName": s.get("course_name"),
              "slot": slot,
              "day": day,
              "periodStart": period0 + 1,
              "periodEnd": period0 + s["duration"],
              "timeLabel": f"{DAY_LABELS_VN[day]}, tiết {period0 + 1}-{period0 + s['duration']}",
          },
          ...
      ],
      "unresolved": [
          {
              "sectionId": sid,
              "classCode": s.get("class_code"),
              "courseName": s.get("course_name"),
              "reason": reason,  # MISSING_TEACHER | NO_CONFIRMED_WINDOW | NO_VALID_WINDOW | SHARED_SESSION | LOCKED_WITHOUT_TIME | CONFLICT_OR_TIMEOUT
          },
          ...
      ],
  }
  ```

#### Applying Scheduled Times Helper
When committing scheduled results onto `working`:
- For each item in `report["scheduled"]`:
  - `teacher = working["teachers"][section["teacher_id"]]`
  - `time_info = {"day": item["day"], "period_start": item["periodStart"], "period_end": item["periodEnd"]}`
  - Call `apply_section_time(working, sid, teacher, section["duration"], time_info)`
  - Set `section["time_source"] = "auto"`
  - `STATE["overrides"].pop(sid, None)` and `STATE["bo_ghim"].discard(sid)` (auto-scheduled times are official saved times with `time_source="auto"`, not manual pin overrides, matching `api/schedule.py:_apply_automatic` and `pinning.py:ghim_gio_da_chot`).
  - Keep `section["chot"]` absent (not locked) and leave `schedule_status` untouched (only `save-schedule` sets `schedule_status`).

### 4.2 Backend API & Authorization

1. **`webapp/api/authz.py`**:
   - Register `"manual_section.api_auto_schedule_times": "manage_data"` in `_ENDPOINT_CAPABILITIES`.

2. **New endpoint `POST /api/manual/sections/auto-schedule-times`** (`webapp/api/manual_section.py`):
   - Request JSON:
     - `mode`: `"confirmed"` (default) | `"test"`
     - `sectionIds`: optional `list[int]` or `null` (when `null`/omitted -> all eligible unscheduled sections in the dataset).
     - `assignTeachers`: optional `bool` (default `False`).
   - Validation: reject invalid `mode`, non-bool `assignTeachers`, or non-list/non-int `sectionIds` with `400`.
   - Execution on `working = copy.deepcopy(data)`:
     - Save `previous` snapshot of `STATE` keys: `("data", "guestResult", "residentResult", "overrides", "bo_ghim", "teacher_replacement_draft")`.
     - If `assignTeachers` is `True`:
       - Compute `visible` and `fixed` from `working`, call `assign_unassigned(working, visible, fixed, mode=mode)`.
       - Apply all resulting lecturer assignments to `working` (same logic as `api_assign_unassigned`, keeping fixed slots fixed and auto sections still unscheduled for step 2).
     - Recompute `visible` from `working` (reflecting any newly assigned teachers and current grid slots), call `auto_schedule_times(working, visible, overrides=STATE["overrides"], section_ids=section_ids, mode=mode)`.
     - If neither assignments nor scheduled times changed anything: return `tra_du_lieu(data, autoSchedule=schedule_report, **( {"autoAssignment": assign_report} if assignTeachers else {} ))` without touching DB/STATE.
     - Apply scheduled times onto `working`, clear `STATE["teacher_replacement_draft"] = None`, sync grid via `dong_bo_ket_qua(working, changed_sids)`, set `initial = True` and pop `teacherRepair`/`automaticSchedule` on `guestResult`/`residentResult`.
     - Commit via `save_snapshot(raise_on_error=True)`. On any non-`PersistenceError` exception, restore `STATE.update(previous)` and return `409`.
     - Return `tra_du_lieu(working, autoSchedule=schedule_report, **( {"autoAssignment": assign_report} if assignTeachers else {} ))`.

3. **Extended `POST /api/manual/section` and `PATCH /api/manual/section/<int:section_id>`** (`webapp/api/manual_section.py`):
   - Accept optional `scheduleNow: bool = False`, `revalidateAutoSchedule: bool = False`, and `scheduleMode: "confirmed" | "test" = "confirmed"`.
   - Validate types/values (return `400` if invalid).
   - When both `scheduleNow` and `revalidateAutoSchedule` are `False` (default): behavior is 100% unchanged for Excel import, Postman scripts, and existing tests.
   - When `scheduleNow` is `True` and `time_info is None` (auto-schedule requested) and the section is not `bo_qua`, not `donViDieuPhoi`, and not `chot`:
     - Operate on a rollback-safe copy of `STATE` (`data`, `guestResult`, `residentResult`, `overrides`, `bo_ghim`, `teacher_replacement_draft`).
     - Create/update section as usual with `time_info=None`, `time_source="auto"`, clearing override for `sid`.
     - **Shared-session peer preservation on `PATCH`:** Only call `lan_gio_sang_nhom(working, sid, None)` to clear `hoc_chung` peers when the edited section *previously had a fixed/committed time* (`not current.get("time_assumed")`) and was explicitly switched to auto (which `khoa_vi_da_chot` already guards against `chot` peers). If `current` was *already* unscheduled (`current.get("time_assumed")`), do NOT wipe any fixed or `chot` `hoc_chung` peer — leave peers intact so `auto_schedule_times` aligns `sid` to the fixed peer's slot `S` (or solves unscheduled peers together).
     - Compute `visible` slots (excluding stale preview/old slot for `sid` and any peers just cleared so the section does not block itself).
     - Call `auto_schedule_times(working, visible, overrides=working_overrides, section_ids=[sid], mode=scheduleMode)`.
     - If `schedule_report["scheduled"]`: apply found slot(s) to `working` with `time_source="auto"`, `time_assumed=False`.
     - If not scheduled: keep section saved with `time_assumed=True, time_source="auto"`.
     - Run `dong_bo_ket_qua` and `save_snapshot(raise_on_error=True)` once atomically.
     - Return `tra_du_lieu(working, autoSchedule=schedule_report)`.
   - When `revalidateAutoSchedule` is `True` on `PATCH` (section already has a committed `time_source == "auto"` slot, is unlocked, and scheduling-relevant fields changed — `teacherIds`, `location`, `thCredits`/`room_type`, `program`, `cohort`, or `teachingMode`):
     - Using the same hard-constraint checker in `time_auto_schedule.py`, check if the section's existing slot (and any `hoc_chung` peers) still satisfies all hard constraints (teacher availability/windows/day-cap, teacher no-overlap, room capacity, student-group non-overlap, single campus per day, campus session blocks).
     - If still valid: keep the exact existing slot untouched (zero unexpected jump) and save normally.
     - If no longer valid/conflict-free: clear `sid` (and unlocked `hoc_chung` peers) and immediately run `auto_schedule_times(..., section_ids=[sid], mode=scheduleMode)` to move to a new conflict-free slot (or leave saved as waiting with `autoSchedule` report explaining why).

### 4.3 Frontend Services, Context, and UI

1. **`frontend/src/services/schedulerService.js`**:
   - Add `autoScheduleTimes = (payload = {}) => apiPost("/api/manual/sections/auto-schedule-times", payload)`.

2. **`frontend/src/context/AppDataContext.jsx`**:
   - Add `autoScheduleTimes` action wrapping `scheduler.autoScheduleTimes(payload)`:
     - Applies response via `apDungPhanHoi`.
     - Logs a concise Vietnamese summary (covering both lecturer assignment and time scheduling when `autoAssignment` is present, or time scheduling alone).
   - Expose `autoScheduleTimes` in context value.
   - Update `addManualSection` / `updateManualSection` log messages to append scheduled time info when `res.autoSchedule?.scheduledCount > 0` (or note waiting if `res.autoSchedule?.unresolved?.length > 0`).

3. **`frontend/src/presentation/pages/ManualEntryPage.jsx`**:
   - Compute:
     - `unassignedCount`: existing calculation across all `classes`.
     - `visibleUnscheduledIds`: `visible.filter((c) => !c.boQua && !c.donViDieuPhoi && !c.sectionChot && c.timeAssumed).map((c) => c.sectionId)`.
     - `allUnscheduledIds`: same filter across all `classes`.
     - `fullAutoCount`: count of unique section IDs across `unassignedIds` and `allUnscheduledIds`.
   - **Toolbar rendering (`canAssign`)**:
     - **When `!testerMode` (Normal / User mode — Cách 1)**:
       - Button 1: `Tự động phân công giảng viên ({unassignedCount})` (existing dialog & behavior, `mode: "confirmed"`).
       - Button 2: `Tự động xếp giờ ({visibleUnscheduledIds.length})` (disabled when `loading || visibleUnscheduledIds.length === 0 || !autoScheduleTimes`). Clicking opens confirmation dialog describing how many currently displayed unscheduled classes will be scheduled using confirmed teacher availability, keeping all existing times intact. Confirming calls `autoScheduleTimes({ mode: "confirmed", sectionIds: visibleUnscheduledIds })`.
     - **When `testerMode` (Tester / Admin mode — Cách 2)**:
       - Single merged button: `Tự động phân công & xếp giờ ({fullAutoCount})` (disabled when `loading || fullAutoCount === 0 || !autoScheduleTimes`). Clicking opens confirmation dialog stating Tester Mode will run across the **entire dataset** in one shot: assign teachers to `{unassignedCount}` unassigned classes (using generated availability and course/program fallbacks) and auto-schedule times for all unscheduled classes (`{allUnscheduledIds.length}` currently waiting plus any newly assigned), keeping all existing fixed/locked times untouched. Confirming calls `autoScheduleTimes({ mode: "test", assignTeachers: true })`.
   - **Report Banner**:
     - Unified or paired result notice displaying:
       - `assignmentReport` (if present): same format as today.
       - `timeScheduleReport` (if present): heading `Đã tự động xếp giờ {scheduledCount}/{total} lớp{mode === "test" ? " (kiểm thử)" : ""}.`, list of scheduled items (`classCode → timeLabel`), and list of unresolved items with clear Vietnamese reason labels (plus a "Đóng kết quả" button).
     - Receives `onAutoScheduleResult` from `SectionEditDrawer` so single-class Save feedback also appears immediately in this banner (especially helpful when Save couldn't schedule the class and needs to show the reason).

4. **`frontend/src/presentation/manual/SectionEditDrawer.jsx`**:
   - Read `const testerMode = useTesterMode();`.
   - Update waiting notice text under **"Để hệ thống tự xếp giờ"**:
     - Keep `"Đang chờ xếp."` prefix so intent is unmistakable, followed by:
       - `!testerMode`: `"Khi bấm Lưu, hệ thống sẽ tự tìm và lưu một khung giờ trống phù hợp theo giờ rảnh đã xác nhận; nếu chưa xếp được, lớp vẫn lưu ở trạng thái chờ xếp."`
       - `testerMode`: `"Khi bấm Lưu (chế độ kiểm thử), hệ thống sẽ tự tìm và lưu một khung giờ trống phù hợp (dùng cả giờ rảnh sinh tự động); nếu chưa xếp được, lớp vẫn lưu ở trạng thái chờ xếp."`
   - Keep existing `setDuration` slot-clearing behavior unchanged. For other scheduling-relevant edits (`teacherIds`, `location`, `thCredits`, `program`, `cohort`, `teachingMode`) on a section that already has a saved `timeSource === "auto"` slot (`!timeAssumed && !timeLocked`), keep the displayed slot in the form and pass `revalidateAutoSchedule: true, scheduleMode: testerMode ? "test" : "confirmed"` on Save so the backend preserves the slot if it remains conflict-free and automatically reschedules only when the edit makes it invalid or conflicting.
   - In `handleSave`:
     - When `form.autoSchedule && (!hasDisplayedTime || section?.timeAssumed || section?.timePreview)`:
       - Include `autoSchedule: true`, `timeSource: "auto"`, `scheduleNow: true`, `scheduleMode: testerMode ? "test" : "confirmed"` in `payload`.
     - Else when `section && form.autoSchedule && !timeLocked && !section.timeAssumed && !section.timePreview` and any scheduling-relevant field (`teacherIds`, `location`, `thCredits`, `program`, `cohort`, `teachingMode`) changed compared to `section`:
       - Include `revalidateAutoSchedule: true`, `scheduleMode: testerMode ? "test" : "confirmed"` alongside the existing `day`/`periodStart`/`periodEnd` and `timeSource: "auto"`.
     - On success, call `onAutoScheduleResult?.(res?.autoSchedule ?? null)` before `onClose()`.
   - In `handleDuplicate` ("Thêm buổi khác"): keep `autoSchedule: true` WITHOUT `scheduleNow` so the new duplicated meeting opens in the drawer ready for edits before the user clicks Save.

## 5. Calls Made by Designer (for User Verification)

- **Scope of `Tự động xếp giờ (N)` in Normal mode**: defaults to currently displayed/filtered unscheduled sections (`visible`, matching `Xoá giờ (N)` WYSIWYG behavior — when no filter is active, this equals all unscheduled sections). In Tester mode, the merged `Tự động phân công & xếp giờ (K)` runs across the entire dataset ("1 phát khai full luôn").
- **Form behavior in Tester mode**: `SectionEditDrawer` also auto-schedules immediately on Save in Tester mode (using `scheduleMode: "test"`), keeping single-section editing consistent with Normal mode.
- **Editing scheduling-relevant fields on a saved auto-time section**: when `Để hệ thống tự xếp giờ` is checked (unlocked, already saved) and the user changes `teacherIds`, `location`, `thCredits` (LT ↔ LAB), `program`, `cohort`, or `teachingMode`, the backend validates whether the existing slot still satisfies all hard constraints; it keeps the slot untouched if valid and automatically reschedules only if the edit creates a conflict or invalid campus block. Metadata-only edits (notes, expected students, etc.) always keep the saved auto time untouched.
- **Fixed-anchor `hoc_chung` teacher exemption**: when aligning an unscheduled `hoc_chung` member to a fixed peer's slot `S`, any teacher already committed to that fixed session is exempt from `manual_teacher_windows` validation for `S` (matching VJU-Calendar's invariant that teaching slots are excluded from free-time windows).
- **Unscheduled preview sections (`timePreview`)**: treated as unscheduled targets because their time has not been committed to the database yet.

## 6. Left to the Builder

- Exact Lucide icon selection for the new toolbar button (`CalendarClock` or `Clock` or `Wand2`) and minor dialog copy polish.
- Refactoring shared helper utilities between `teacher_assignment.py` and `time_auto_schedule.py` (e.g., applying lecturer assignments cleanly without duplicating code in `api/manual_section.py`).
- Test fixtures and test file organization across `test/backend/` and `test/frontend/`.
