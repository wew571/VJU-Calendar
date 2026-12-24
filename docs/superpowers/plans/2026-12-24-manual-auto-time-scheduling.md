# Manual Entry Auto Time Scheduling Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add immediate, conflict-free, gap-filling auto time scheduling directly on the **Dữ liệu học phần** (`ManualEntryPage`) toolbar and inside `SectionEditDrawer`, with toolbar behavior split by `testerMode` (separate buttons in normal mode, merged one-click assign+schedule button in tester mode).

**Architecture:** Introduce a pure CP-SAT domain module (`webapp/domain/time_auto_schedule.py`) that places unscheduled sections into conflict-free slots while preserving all fixed/locked/overridden times. Expose it via `POST /api/manual/sections/auto-schedule-times` (supporting optional atomic lecturer assignment + time scheduling) and opt-in `scheduleNow`/`revalidateAutoSchedule` flags on `POST`/`PATCH /api/manual/section`, then wire the mode-split toolbar and immediate Save feedback in `ManualEntryPage` and `SectionEditDrawer`.

**Tech Stack:** Python 3.10+, Flask, Google OR-Tools (CP-SAT), SQLAlchemy, pytest (`py -m pytest`), React 19, Vite, Vitest, Testing Library.

**Spec:** [2026-12-24-manual-auto-time-scheduling-design.md](file:///D:/Code/Hub/VJU-Calendar/docs/superpowers/specs/2026-12-24-manual-auto-time-scheduling-design.md)

## Global Constraints

- Only roles with `manage_data` capability (`assistant`) may call `/api/manual/sections/auto-schedule-times` and see the auto-assign / auto-schedule toolbar buttons on `ManualEntryPage`.
- Existing fixed, manually entered, locked (`chot`), and manually overridden (`STATE["overrides"]`) sections must never be moved or overwritten by gap-filling auto-scheduling.
- Auto-scheduled times are saved via `apply_section_time` with `time_source = "auto"`, `time_assumed = False`, no `chot` lock, no `STATE["overrides"]` pin, and `schedule_status` left untouched.
- All database commits for auto-scheduling use `save_snapshot(raise_on_error=True)` inside a rollback-safe transaction restoring `STATE["data"]`, `guestResult`, `residentResult`, `overrides`, `bo_ghim`, and `teacher_replacement_draft` on failure.
- Backward compatibility: `POST/PATCH /api/manual/section` without `scheduleNow`/`revalidateAutoSchedule` and `POST /api/manual/sections/assign-unassigned` retain 100% existing behavior.
- Availability rules: `mode = "confirmed"` accepts only `availability_source == "declared"`; `mode = "test"` accepts `{"declared", "generated"}` and enforces `slot // spd <= sc.max_day_index(teacher["type"])` whenever any teacher's window is `"generated"`.
- No hard conflicts may ever be introduced: teacher/co-teacher no-overlap, `LT`/`LAB` room capacity, student group non-overlap (`cac_cap_can_ne`), single campus per teacher per day (`khu_vuc`), campus session blocks (`khoi_ca_hoc`), and shared-session (`hoc_chung`) alignment.

## Review Focus

1. **Unscheduled save when no slot exists (missing teacher, undeclared window, or full conflict):** `POST`/`PATCH /api/manual/section` with `scheduleNow: true` must still save the user's form changes as waiting (`time_assumed = True`) and return the explicit unresolved reason so the UI informs the user instead of failing or staying silent. -> Pinned in Task 2 & Task 4.
2. **Co-teaching team where one teacher lacks confirmed availability or windows do not intersect:** must evaluate ALL `teacher_ids` (not only primary `teacher_id`) and report `NO_CONFIRMED_WINDOW` / `NO_VALID_WINDOW`. -> Pinned in Task 1.
3. **Filtered `ManualEntryPage` toolbar in Normal mode vs Tester mode:** Normal mode `Tự động xếp giờ (N)` must only send `sectionIds` of visible filtered unscheduled classes, whereas Tester mode `Tự động phân công & xếp giờ (K)` must run across the entire dataset (`assignTeachers: true`, no `sectionIds` filter) even when a table filter is active. -> Pinned in Task 4.
4. **Editing an already-unscheduled `hoc_chung` member whose peer is fixed or `chot`:** `PATCH` with `scheduleNow: true` must preserve the fixed/`chot` peer (no `lan_gio_sang_nhom(..., None)`) and align the unscheduled member to the anchor slot using the fixed-anchor teacher exemption. -> Pinned in Task 1 & Task 2.
5. **Atomic rollback on persistence error during combined `assignTeachers=True` + time scheduling:** if `save_snapshot(raise_on_error=True)` fails, neither teacher assignments nor scheduled times remain in `STATE`. -> Pinned in Task 2.

---

## File Structure

- **Create `webapp/domain/time_auto_schedule.py`**: pure domain module with `unscheduled_sections`, `is_section_slot_valid`, and `auto_schedule_times` (CP-SAT gap-filler supporting co-teaching, `hoc_chung`, room pools, student pairs, campuses, session blocks, and `confirmed`/`test` modes).
- **Modify `webapp/api/authz.py`**: register `"manual_section.api_auto_schedule_times": "manage_data"`.
- **Modify `webapp/api/manual_section.py`**: extract shared lecturer-assignment/time-application helpers, add `POST /api/manual/sections/auto-schedule-times`, and extend `POST /api/manual/section` & `PATCH /api/manual/section/<int:section_id>` with opt-in `scheduleNow`, `revalidateAutoSchedule`, and `scheduleMode`.
- **Modify `frontend/src/services/schedulerService.js`**: add `autoScheduleTimes`.
- **Modify `frontend/src/context/AppDataContext.jsx`**: expose `autoScheduleTimes` and enrich manual section save log messages with `autoSchedule` results.
- **Modify `frontend/src/presentation/manual/SectionEditDrawer.jsx`**: read `useTesterMode()`, update waiting notice copy, send `scheduleNow` / `revalidateAutoSchedule` on Save, and pass `res?.autoSchedule` to `onAutoScheduleResult`.
- **Modify `frontend/src/presentation/pages/ManualEntryPage.jsx`**: split toolbar by `testerMode` (2 buttons in normal mode vs 1 merged button in tester mode), add confirmation dialogs, and display unified assignment + time-scheduling report banners (including single-class Save feedback).
- **Create `test/backend/test_time_auto_schedule.py`**: unit tests for `webapp/domain/time_auto_schedule.py`.
- **Create `test/backend/test_api_auto_schedule_times.py`**: API integration, authz, transaction rollback, and `SectionEditDrawer` save-path tests.
- **Modify `test/frontend/SectionEditDrawer.test.jsx`**: add tests for `scheduleNow`, `revalidateAutoSchedule`, metadata preservation, duplicate preservation, and updated waiting notice copy.
- **Modify `test/frontend/ManualEntryPage.auto-assign.test.jsx`** and **create `test/frontend/ManualEntryPage.auto-schedule.test.jsx`**: test normal mode split buttons (filtered scoping), tester mode merged full-dataset button, confirmation dialogs, and report banners.

---

### Task 1: Gap-filling CP-SAT time auto-scheduler domain (`webapp/domain/time_auto_schedule.py`)

**Files:**
- Create: `webapp/domain/time_auto_schedule.py`
- Test: `test/backend/test_time_auto_schedule.py`

**Interfaces:**
- Consumes: `scheduler_core` (`khoa_phai_xep`, `cac_nhom_hoc_chung`, `dai_dien_hoc_chung`, `khu_vuc`, `khoi_ca_hoc`, `_gon_trong_khoi`, `max_day_index`, `_rang_buoc_nhom_sinh_vien`), `domain.availability.valid_starts_from_slots`, `domain.bo_qua.la_don_vi_dieu_phoi`, `domain.nhom_sinh_vien.cac_cap_can_ne`, `domain.teacher_replacement.teacher_ids`, `state.DAY_LABELS_VN`.
- Produces:
  - `unscheduled_sections(data: dict, overrides: dict | None = None, section_ids: Iterable[int] | None = None) -> list[int]`
  - `is_section_slot_valid(data: dict, section_id: int, slot: int, visible_slots: dict[int, int | None], overrides: dict | None = None, mode: str = "confirmed") -> bool`
  - `auto_schedule_times(data: dict, visible_slots: dict[int, int | None], overrides: dict | None = None, section_ids: Iterable[int] | None = None, mode: str = "confirmed", time_limit: int = 10) -> dict`

- [ ] **Step 1: Write failing unit tests in `test/backend/test_time_auto_schedule.py`**

Cover every constraint and edge case from the spec and Review Focus:
- `test_confirmed_schedules_declared_only_and_preserves_input_data`: schedules declared teacher into non-conflicting slot; rejects generated teacher in `confirmed` mode (`NO_CONFIRMED_WINDOW`); does not mutate `data`.
- `test_tester_mode_allows_generated_windows_and_enforces_day_cap`: in `mode="test"`, schedules using `generated` windows while rejecting Saturday slots for `RESIDENT` generated windows (`max_day_index("RESIDENT") == 4`).
- `test_coteaching_requires_all_teachers_confirmed_and_window_intersection`: 2-teacher section fails with `NO_CONFIRMED_WINDOW` when 2nd co-teacher is undeclared, fails with `NO_VALID_WINDOW` when windows do not overlap, and succeeds on the intersection when both are free.
- `test_respects_room_pool_student_pairs_campus_and_session_blocks`: verifies hard rejection of `LT`/`LAB` overflow, `cac_cap_can_ne` student clash (including external `bo_qua` fixed section that blocks students without consuming a faculty room), teacher cross-campus on same day (`Hòa Lạc` vs `Mỹ Đình`), and `khoi_ca_hoc` block boundaries.
- `test_shared_session_schedules_together_and_aligns_to_fixed_anchor`:
  1. Two unscheduled `hoc_chung` sections solve to the same slot using only 1 room capacity unit when `ltPool == 1`.
  2. One fixed `hoc_chung` section at slot `S` taught by teacher `T` (whose `manual_teacher_windows` excludes `S` per VJU invariant, or is empty) + one unscheduled `hoc_chung` section also taught by `T` aligns to `S` without double-counting room or rejecting `T` on `S`; conflicting campuses or two different fixed slots yield `SHARED_SESSION`.
- `test_scoping_section_ids_and_locked_or_placeholder_reasons`: passing `section_ids=[sid]` schedules only that section (plus unscheduled `hoc_chung` peers); placeholder teacher yields `MISSING_TEACHER`; `chot` section without time yields `LOCKED_WITHOUT_TIME`; section with manual override slot is excluded from targets and treated as fixed obstacle.
- `test_is_section_slot_valid_detects_conflicts_and_valid_slots`: returns `True` when slot still satisfies all hard constraints after a benign edit, and `False` when changing teacher, campus, room type (`LT` → `LAB` with `labPool=0`), or student group causes a conflict or invalid session block.

- [ ] **Step 2: Run tests to verify they fail**

Run: `py -m pytest test/backend/test_time_auto_schedule.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'domain.time_auto_schedule'`

- [ ] **Step 3: Implement `webapp/domain/time_auto_schedule.py`**

Implement:
- `unscheduled_sections(data, overrides=None, section_ids=None)`: return sorted section IDs matching `sc.khoa_phai_xep(s)`, `not la_don_vi_dieu_phoi(data, s)`, `(overrides or {}).get(sid, {}).get("slot") is None`, and `(s.get("time_assumed") or s.get("original_slot") is None)`, filtered by `section_ids` when provided, then expanded to include all eligible unscheduled peers in any touched `hoc_chung` group.
- Internal helper `_build_fixed_resources(data, visible_slots, excluded_sids)` computing `(teacher_fixed, campus_fixed, room_fixed, lesson_fixed, session_teachers, fixed_times)` cleanly for both `auto_schedule_times` and `is_section_slot_valid`:
  - For non-excluded sections with valid `slot = visible_slots.get(sid)`:
    - Always record `fixed_times[sid] = (slot, duration)`.
    - For non-placeholder teachers in `teacher_ids(s)`: record `teacher_fixed[(tid, q)]` (deduplicated per `(rep, slot, tid)` via `session_teachers`) and `campus_fixed[(tid, day)]`.
    - Only when `sc.khoa_phai_xep(s)`: record `room_fixed[(room_type, q)]` (deduplicated per `(rep, slot)` via `lesson_fixed`).
- Internal helper `_candidate_slots_for_section(data, section, mode, anchor_slot=None, anchor_teachers=())`:
  - Enforce `MISSING_TEACHER`, `NO_CONFIRMED_WINDOW`, `NO_VALID_WINDOW`, `khoi_ca_hoc`, and generated-window `max_day_index`.
  - When `anchor_slot is not None`: exempt teachers in `anchor_teachers` (`((rep, anchor_slot), tid) in session_teachers`) from `availability_source` / `manual_teacher_windows` / `max_day_index` / `khoi_ca_hoc` checks for `anchor_slot`, while still validating any additional co-teacher not in `anchor_teachers`.
- `is_section_slot_valid(data, section_id, slot, visible_slots, overrides=None, mode="confirmed")`:
  - Check bounds, placeholder teachers, campus consistency across `hoc_chung` peers, `_candidate_slots_for_section` for the section (and unlocked `hoc_chung` peers) against `_build_fixed_resources` excluding `section_id` and its `hoc_chung` peers (so moving/checking doesn't conflict with itself), teacher/room/campus/student-pair conflicts at `slot`.
- `auto_schedule_times(data, visible_slots, overrides=None, section_ids=None, mode="confirmed", time_limit=10)`:
  - Validate `mode in ("confirmed", "test")`; raise `ValueError("Chế độ xếp giờ không hợp lệ.")` otherwise.
  - Build CP-SAT model over target groups (singletons and `hoc_chung` groups) with hard constraints (`AddAtMostOne` teacher periods, room capacity minus `room_fixed`, single campus per `(tid, day)`, `sc._rang_buoc_nhom_sinh_vien` with `violation == 0`).
  - Maximize `len(members) * W_COUNT + keeps_excel * W_EXCEL + (max_slots - slot)` where `W_EXCEL = (len(targets) + 1) * max_slots` and `W_COUNT = (len(targets) + 1) * W_EXCEL`, guaranteeing primary cardinality > Excel preference > deterministic earliest slot.
  - Return exact report dict `{mode, status, total, scheduledCount, scheduled, unresolved}` with formatted `timeLabel`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `py -m pytest test/backend/test_time_auto_schedule.py -v`
Expected: PASS (all tests in `test_time_auto_schedule.py`)

- [ ] **Step 5: Commit**

```bash
git add webapp/domain/time_auto_schedule.py test/backend/test_time_auto_schedule.py
git commit -m "feat: add gap-filling CP-SAT auto time scheduler domain"
```

---

### Task 2: Manual API endpoints, opt-in immediate Save scheduling, and authorization (`webapp/api/authz.py`, `webapp/api/manual_section.py`)

**Files:**
- Modify: `webapp/api/authz.py:45-55`
- Modify: `webapp/api/manual_section.py:1-233`
- Test: `test/backend/test_api_auto_schedule_times.py`

**Interfaces:**
- Consumes: `domain.time_auto_schedule` (`auto_schedule_times`, `is_section_slot_valid`), `domain.teacher_assignment.assign_unassigned`, `domain.time_rules.apply_section_time`, `domain.luoi` (`dong_bo_ket_qua`, `slot_dang_hien`), `domain.pinning` (`ghim_theo_gio_form`, `lan_gio_sang_nhom`), `domain.hoc_chung.thanh_vien`, `domain.bo_qua.la_don_vi_dieu_phoi`.
- Produces:
  - `POST /api/manual/sections/auto-schedule-times` with body `{mode?: "confirmed"|"test", sectionIds?: int[]|null, assignTeachers?: bool}` returning `tra_du_lieu(..., autoSchedule=report, [autoAssignment=assign_report])`.
  - Extended `POST /api/manual/section` and `PATCH /api/manual/section/<int:section_id>` accepting optional `{scheduleNow?: bool, revalidateAutoSchedule?: bool, scheduleMode?: "confirmed"|"test"}` returning `tra_du_lieu(..., [autoSchedule=report])`.

- [ ] **Step 1: Write failing API tests in `test/backend/test_api_auto_schedule_times.py`**

Cover every API contract, authz rule, and Review Focus item:
- `test_auto_schedule_times_confirmed_scopes_to_section_ids_and_persists`: `POST /api/manual/sections/auto-schedule-times` with `mode="confirmed"` and `sectionIds=[sid_a]` schedules `sid_a` with `time_source="auto"`, `time_assumed=False`, no `chot`, no `overrides` pin, persists to DB, syncs `guestResult`/`residentResult`, and leaves `sid_b` (not in `sectionIds`) unscheduled.
- `test_auto_schedule_times_with_assign_teachers_commits_both_atomically`: `POST /api/manual/sections/auto-schedule-times` with `mode="test", assignTeachers=True` assigns placeholder teachers AND schedules unscheduled sections (including newly assigned ones) in one request, returning both `autoAssignment` and `autoSchedule`, persisted in DB.
- `test_auto_schedule_times_rolls_back_both_steps_on_save_error`: monkeypatch `save_snapshot` to return `False`; verify `409` and full rollback of `STATE["data"]` (neither teacher assignment nor scheduled time remains), `guestResult`, `residentResult`, `overrides`, `bo_ghim`, and `teacher_replacement_draft`.
- `test_auto_schedule_times_rejects_invalid_payload_and_unauthorized_role`: `400` on invalid `mode`/`sectionIds`/`assignTeachers`; `403` for `viewer` or `gdct` (only `assistant` / `manage_data` allowed).
- `test_post_and_patch_section_schedule_now_schedules_or_saves_waiting_with_reason`:
  1. `POST /api/manual/section` with `autoSchedule=True, scheduleNow=True, scheduleMode="confirmed"` on declared teacher immediately schedules & saves (`timeAssumed=False`, `timeSource="auto"`, `autoSchedule.scheduledCount == 1`).
  2. `POST /api/manual/section` with `autoSchedule=True, scheduleNow=True, scheduleMode="confirmed"` on undeclared teacher STILL creates and persists the section (`timeAssumed=True`, `day=None`) and returns `autoSchedule.unresolved[0].reason == "NO_CONFIRMED_WINDOW"`.
  3. `PATCH /api/manual/section/<id>` switching a manual-time section to `autoSchedule=True, scheduleNow=True` immediately finds and saves a new auto time.
- `test_patch_unscheduled_hoc_chung_member_schedule_now_aligns_without_wiping_fixed_peer`: fixed/`chot` peer A at slot `S` taught by `T` + unscheduled peer B taught by `T` -> `PATCH` on B with `autoSchedule=True, scheduleNow=True` leaves A untouched (still `chot` at `S`) and aligns B to `S` (`timeSource="auto"`, `timeAssumed=False`).
- `test_patch_revalidate_auto_schedule_keeps_valid_slot_and_moves_conflicting_slot`:
  1. Section with saved `time_source="auto"` at slot `S` edited with `revalidateAutoSchedule=True` where new `program` has no conflict -> keeps exact slot `S` (no `autoSchedule` move).
  2. Same section edited with `revalidateAutoSchedule=True` changing `teacherIds` to a teacher busy at `S` (or `location` conflicting with same-day campus) -> moves automatically to a conflict-free slot and returns `autoSchedule.scheduledCount == 1` (or marks waiting with reason if none exists).

- [ ] **Step 2: Run tests to verify they fail**

Run: `py -m pytest test/backend/test_api_auto_schedule_times.py -v`
Expected: FAIL (404/403 on `/api/manual/sections/auto-schedule-times` and missing `autoSchedule` response fields)

- [ ] **Step 3: Update `webapp/api/authz.py` and `webapp/api/manual_section.py`**

In `webapp/api/authz.py`:
- Add `"manual_section.api_auto_schedule_times": "manage_data"` right beside `"manual_section.api_assign_unassigned": "manage_data"`.

In `webapp/api/manual_section.py`:
- Extract two private helpers so `api_assign_unassigned`, `api_auto_schedule_times`, `api_manual_add_section`, and `api_manual_update_section` stay DRY:
  - `_apply_teacher_assignments(working, assignments, mode, username)` (reused by both `api_assign_unassigned` and `api_auto_schedule_times` when `assignTeachers=True`).
  - `_apply_scheduled_times(working, scheduled, overrides, bo_ghim)` calling `apply_section_time`, setting `time_source = "auto"`, popping `overrides[sid]`, and discarding `bo_ghim.discard(sid)`.
  - `_snapshot_state()` returning shallow/deep backup of `("data", "guestResult", "residentResult", "overrides", "bo_ghim", "teacher_replacement_draft")` for clean atomic rollback.
  - `_validate_schedule_options(body)` validating `scheduleNow` (`bool`), `revalidateAutoSchedule` (`bool`), and `scheduleMode` (`"confirmed" | "test"`).
- Implement `api_auto_schedule_times(data)` at `@bp.post("/api/manual/sections/auto-schedule-times")`.
- Extend `api_manual_add_section(data)` and `api_manual_update_section(data, section_id)`:
  - When `scheduleNow=True` and `time_info is None` and `sc.khoa_phai_xep(sec)` and `not la_don_vi_dieu_phoi(working, sec)` and `not sec.get("chot")`:
    - On `PATCH`, only call `lan_gio_sang_nhom(working, section_id, None)` when `not current.get("time_assumed")` (explicit transition from scheduled to auto); when `current.get("time_assumed")` is already True, leave fixed/`chot` `hoc_chung` peers intact.
    - Build `visible` slots excluding `section_id` and any unscheduled peers that were cleared, call `auto_schedule_times(..., section_ids=[sid], mode=schedule_mode)`, apply scheduled slots if found, sync grid, save snapshot atomically, and return `tra_du_lieu(working, autoSchedule=report)`.
  - On `PATCH` when `revalidateAutoSchedule=True` and `time_info is not None` and `current.get("time_source") == "auto"` and `not current.get("chot")` and `not khoa_vi_da_chot(working, section_id)`:
    - Compute target `slot` from `time_info`, build `visible` from `working`, check `is_section_slot_valid(working, section_id, slot, visible, overrides=working_overrides, mode=schedule_mode)`.
    - If `True`: save normally keeping the slot (no `autoSchedule` needed).
    - If `False`: clear `section_id` (and unlocked `hoc_chung` peers via `apply_section_time(..., None)`), run `auto_schedule_times(..., section_ids=[section_id], mode=schedule_mode)`, apply if found (otherwise keep waiting), sync grid, save snapshot atomically, and return `tra_du_lieu(working, autoSchedule=report)`.

- [ ] **Step 4: Run new and existing backend tests**

Run: `py -m pytest test/backend/test_api_auto_schedule_times.py test/backend/test_time_auto_schedule.py test/backend/test_api_auto_schedule_origin.py test/backend/test_teacher_assignment.py -v`
Expected: PASS (all tests green, zero regressions in legacy auto-schedule origin or teacher-assignment contracts)

- [ ] **Step 5: Commit**

```bash
git add webapp/api/authz.py webapp/api/manual_section.py test/backend/test_api_auto_schedule_times.py
git commit -m "feat: add manual auto-schedule-times API and opt-in immediate save scheduling"
```

---

### Task 3: Frontend service, context, and `SectionEditDrawer` immediate Save scheduling

**Files:**
- Modify: `frontend/src/services/schedulerService.js:55-68`
- Modify: `frontend/src/context/AppDataContext.jsx:410-460,540-558`
- Modify: `frontend/src/presentation/manual/SectionEditDrawer.jsx:1-40,140-390,690-750`
- Test: `test/frontend/SectionEditDrawer.test.jsx`

**Interfaces:**
- Consumes: Task 2 endpoints `POST /api/manual/sections/auto-schedule-times`, `POST /api/manual/section`, `PATCH /api/manual/section/<id>`, and `useTesterMode()` from `@/lib/tester-mode`.
- Produces:
  - `schedulerService.autoScheduleTimes(payload)`
  - `useAppData().autoScheduleTimes(payload)`
  - `SectionEditDrawer` prop `onAutoScheduleResult?: (report: object | null) => void`

- [ ] **Step 1: Write failing Vitest tests in `test/frontend/SectionEditDrawer.test.jsx`**

Add tests inside `SectionEditDrawer` suite:
- `tự xếp giờ ngay khi lưu lớp đang chờ xếp theo chế độ hiện tại và trả báo cáo về trang cha`:
  - Normal mode (`setTesterMode(false)`): saving waiting section (`timeAssumed: true, day: null`) sends `autoSchedule: true, timeSource: "auto", scheduleNow: true, scheduleMode: "confirmed"` and calls `onAutoScheduleResult(report)`.
  - Tester mode (`setTesterMode(true)`): saving waiting section sends `scheduleNow: true, scheduleMode: "test"` and shows tester-mode wording in the `"Đang chờ xếp"` notice.
- `chuyển từ giờ nhập tay sang để hệ thống tự xếp gửi scheduleNow khi lưu`: unchecking/rechecking `Để hệ thống tự xếp giờ` on a manual-time section and clicking `Lưu` sends `autoSchedule: true, scheduleNow: true, scheduleMode: "confirmed"`.
- `sửa trường ảnh hưởng lịch trên lớp đã lưu giờ tự động gửi revalidateAutoSchedule`: editing `location` or `teacherIds` on `makeSection({ timeSource: "auto", timeAssumed: false })` sends `day/periodStart/periodEnd, timeSource: "auto", revalidateAutoSchedule: true, scheduleMode: "confirmed"` without `autoSchedule`.
- `sửa metadata không ảnh hưởng lịch trên lớp đã lưu giờ tự động không gửi scheduleNow hay revalidateAutoSchedule` (also keep existing test passing).
- `nhân bản thêm buổi khác không tự gửi scheduleNow`: clicking `Thêm buổi khác` sends `autoSchedule: true` WITHOUT `scheduleNow`.

- [ ] **Step 2: Run Vitest to verify new tests fail**

Run: `cd frontend; npx vitest run ../test/frontend/SectionEditDrawer.test.jsx`
Expected: FAIL (missing `scheduleNow`, `revalidateAutoSchedule`, and `onAutoScheduleResult`)

- [ ] **Step 3: Implement changes in `schedulerService.js`, `AppDataContext.jsx`, and `SectionEditDrawer.jsx`**

In `frontend/src/services/schedulerService.js`:
- Export `autoScheduleTimes = (payload = {}) => apiPost("/api/manual/sections/auto-schedule-times", payload);`.

In `frontend/src/context/AppDataContext.jsx`:
- Add `autoScheduleTimes = useCallback((payload) => runAction(() => scheduler.autoScheduleTimes(payload), { onSuccess: apDungPhanHoi, messageFn, errorPrefix: "Tự động xếp giờ thất bại" }), [runAction, apDungPhanHoi])` with `messageFn` summarizing `autoAssignment` (when present) and `autoSchedule` (`Đã tự động xếp giờ X/Y lớp.`).
- Export `autoScheduleTimes` in context `value`.
- Update `addManualSection` / `updateManualSection` `messageFn` to include scheduled `timeLabel` when `res?.autoSchedule?.scheduled?.[0]` exists, or note `"chưa tự xếp được giờ"` when `res?.autoSchedule?.unresolved?.length > 0`.

In `frontend/src/presentation/manual/SectionEditDrawer.jsx`:
- Import `useTesterMode` from `@/lib/tester-mode`, accept optional `onAutoScheduleResult` prop.
- Update waiting notice under `Để hệ thống tự xếp giờ` to match the spec copy (`Đang chờ xếp. Khi bấm Lưu...` for normal vs tester mode).
- Compute `schedulingFieldsChanged(section, form)` comparing normalized `teacherIds`, `location`, `thCredits` (`Number(v || 0) > 0`), `program` (`programForSave`), `cohort` (`joinPair(splitCohorts)`), and `teachingMode`.
- In `handleSave`:
  - When `form.autoSchedule && (!hasDisplayedTime || section?.timeAssumed || section?.timePreview)`: set `payload.autoSchedule = true`, `payload.timeSource = "auto"`, `payload.scheduleNow = true`, `payload.scheduleMode = testerMode ? "test" : "confirmed"`.
  - Else when `section && form.autoSchedule && !timeLocked && !section.timeAssumed && !section.timePreview && schedulingFieldsChanged(section, form)`: set `payload.revalidateAutoSchedule = true`, `payload.scheduleMode = testerMode ? "test" : "confirmed"`.
  - Capture `res = await (section ? updateManualSection(...) : addManualSection(...))` and call `onAutoScheduleResult?.(res?.autoSchedule ?? null)` before `onClose()`.

- [ ] **Step 4: Run Vitest to verify tests pass**

Run: `cd frontend; npx vitest run ../test/frontend/SectionEditDrawer.test.jsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/services/schedulerService.js frontend/src/context/AppDataContext.jsx frontend/src/presentation/manual/SectionEditDrawer.jsx test/frontend/SectionEditDrawer.test.jsx
git commit -m "feat: run immediate auto-time scheduling on SectionEditDrawer save"
```

---

### Task 4: `ManualEntryPage` mode-split toolbar, dialogs, report banner, and full verification

**Files:**
- Modify: `frontend/src/presentation/pages/ManualEntryPage.jsx:1-130,360-420,510-632`
- Modify: `test/frontend/ManualEntryPage.auto-assign.test.jsx`
- Create: `test/frontend/ManualEntryPage.auto-schedule.test.jsx`

**Interfaces:**
- Consumes: `useAppData().autoScheduleTimes`, `useAppData().assignUnassignedTeachers`, `useTesterMode()`, `SectionEditDrawer` `onAutoScheduleResult`.
- Produces: Complete user-facing toolbar and feedback flow on `ManualEntryPage`.

- [ ] **Step 1: Update `test/frontend/ManualEntryPage.auto-assign.test.jsx` and write failing tests in `test/frontend/ManualEntryPage.auto-schedule.test.jsx`**

In `test/frontend/ManualEntryPage.auto-assign.test.jsx`:
- Keep normal-mode (`testerMode = false`) tests verifying `Tự động phân công giảng viên (1)` + confirmation + cancel + viewer hiding.
- Update the `testerMode = true` test to assert the approved mode-split design: shows merged `Tự động phân công & xếp giờ (K)` instead of separate buttons, opens tester-mode confirmation dialog, and calls `autoScheduleTimes({ mode: "test", assignTeachers: true })` upon confirmation, rendering both lecturer assignment and time scheduling results in the report banner.

In `test/frontend/ManualEntryPage.auto-schedule.test.jsx`:
- `chế độ bình thường hiện riêng nút Tự động xếp giờ theo bộ lọc đang hiển thị`:
  - With 3 unscheduled classes (`VJU2009`, `VJU2007`, `MTH101`) and 1 fixed class (`VJU2002`): initially shows `Tự động phân công giảng viên (0)` and `Tự động xếp giờ (3)`.
  - Typing `"VJU"` into search updates button to `Tự động xếp giờ (2)`.
  - Clicking -> confirmation dialog -> confirming calls `autoScheduleTimes({ mode: "confirmed", sectionIds: [id1, id2] })` (NOT `MTH101`) and renders scheduled `classCode → timeLabel` and unresolved Vietnamese reasons (`NO_CONFIRMED_WINDOW` → `"Giảng viên chưa khai giờ rảnh đã xác nhận"`).
- `chế độ kiểm thử gộp thành 1 nút chạy toàn bộ dữ liệu kể cả khi đang lọc`:
  - With `setTesterMode(true)` and active search filter `"VJU"`, button shows `Tự động phân công & xếp giờ (K)` counting ALL distinct unassigned/unscheduled classes across the full dataset, and confirming calls `autoScheduleTimes({ mode: "test", assignTeachers: true })` without `sectionIds`.
- `hiện thông báo kết quả xếp giờ trả về từ SectionEditDrawer khi lưu đơn lẻ`:
  - When `SectionEditDrawer` invokes `onAutoScheduleResult` with an unresolved single-section report (`NO_CONFIRMED_WINDOW`), `ManualEntryPage` renders the amber Notice explaining why the saved class remained waiting.
- `không hiện nút xếp giờ tự động cho vai trò không có quyền quản lý dữ liệu` (`role="viewer"`).

- [ ] **Step 2: Run Vitest to verify new tests fail**

Run: `cd frontend; npx vitest run ../test/frontend/ManualEntryPage.auto-assign.test.jsx ../test/frontend/ManualEntryPage.auto-schedule.test.jsx`
Expected: FAIL

- [ ] **Step 3: Implement toolbar split, dialogs, and unified report banner in `frontend/src/presentation/pages/ManualEntryPage.jsx`**

- Read `autoScheduleTimes` from `useAppData()`.
- Compute:
  - `unassignedIds`: all non-`boQua`, non-`donViDieuPhoi` single-placeholder section IDs in `classes` (`unassignedCount = unassignedIds.length`).
  - `isUnscheduledSection = (c) => !c.boQua && !c.donViDieuPhoi && !c.sectionChot && Boolean(c.timeAssumed)`.
  - `visibleUnscheduledIds`: `visible.filter(isUnscheduledSection).map((c) => c.sectionId)`.
  - `allUnscheduledIds`: `classes.filter(isUnscheduledSection).map((c) => c.sectionId)`.
  - `fullAutoCount`: `new Set([...unassignedIds, ...allUnscheduledIds]).size`.
- Add dialog state (`scheduleOpen`, `scheduling`, `scheduleError`, `timeScheduleReport`) and handlers:
  - `handleAutoScheduleVisible`: calls `autoScheduleTimes({ mode: "confirmed", sectionIds: visibleUnscheduledIds })`, sets `timeScheduleReport(result.autoSchedule)`, closes dialog.
  - `handleAutoPrepareFull`: calls `autoScheduleTimes({ mode: "test", assignTeachers: true })`, sets `assignmentReport(result.autoAssignment ?? null)` and `timeScheduleReport(result.autoSchedule ?? null)`, closes dialog.
- Toolbar rendering inside `{canAssign && (...)}`:
  - If `!testerMode`:
    - `Tự động phân công giảng viên ({unassignedCount})` (existing button & dialog, `mode: "confirmed"`).
    - `Tự động xếp giờ ({visibleUnscheduledIds.length})` (icon `CalendarClock`, disabled when `loading || visibleUnscheduledIds.length === 0 || !autoScheduleTimes`).
  - If `testerMode`:
    - Single merged button `Tự động phân công & xếp giờ ({fullAutoCount})` (icon `Wand2`, disabled when `loading || fullAutoCount === 0 || !autoScheduleTimes`).
- Add `TIME_SCHEDULE_REASONS` Vietnamese mapping for `MISSING_TEACHER`, `NO_CONFIRMED_WINDOW`, `NO_VALID_WINDOW`, `SHARED_SESSION`, `LOCKED_WITHOUT_TIME`, `CONFLICT_OR_TIMEOUT`.
- Render `timeScheduleReport` Notice (amber when `unresolved.length > 0`, emerald/slate when all scheduled) with `"Đóng kết quả"` button, and pass `onAutoScheduleResult={setTimeScheduleReport}` to `SectionEditDrawer`.

- [ ] **Step 4: Run targeted Vitest suites**

Run: `cd frontend; npx vitest run ../test/frontend/ManualEntryPage.auto-assign.test.jsx ../test/frontend/ManualEntryPage.auto-schedule.test.jsx ../test/frontend/SectionEditDrawer.test.jsx`
Expected: PASS

- [ ] **Step 5: Run full verification suites (backend pytest + API regression + frontend Vitest + production build)**

Run:
1. `py -m pytest test/backend -q`
2. `py test/runtests.py`
3. `cd frontend; npm test`
4. `cd frontend; npm run build`

Expected: ALL 4 commands exit 0 with 100% tests passing and clean production build.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/presentation/pages/ManualEntryPage.jsx test/frontend/ManualEntryPage.auto-assign.test.jsx test/frontend/ManualEntryPage.auto-schedule.test.jsx
git commit -m "feat: add mode-split auto time scheduling toolbar and report banner on ManualEntryPage"
```
