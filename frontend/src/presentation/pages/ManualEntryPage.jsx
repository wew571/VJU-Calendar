import { useEffect, useMemo, useRef, useState } from "react";
import { CalendarClock, Download, Eraser, Eye, EyeOff, Lock, Plus, RotateCcw, TriangleAlert, Upload, Wand2 } from "lucide-react";
import { useAppData } from "../../context/AppDataContext";
import SectionEditDrawer from "../manual/SectionEditDrawer";
import TeacherEditDrawer from "../manual/TeacherEditDrawer";
import CourseEditDrawer from "../manual/CourseEditDrawer";
import ImportExcelDialog from "../manual/ImportExcelDialog";
import ExportExcelDialog from "../manual/ExportExcelDialog";
import ChotSectionDialog from "../manual/ChotCourseDialog";
import { FilterSelect } from "@/components/shared/filter-select";
import { ListSearch } from "@/components/shared/list-search";
import { Notice } from "@/components/shared/notice";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import SectionTable, { STATUS_META } from "../manual/SectionTable";
import { useTesterMode } from "@/lib/tester-mode";
import { getRoleDefinition } from "../../constants/roles";

const PAGE_STEP = 25;

export const DEFAULT_MANUAL_VIEW_STATE = {
  search: "",
  programFilter: "",
  cohortFilter: "",
  hienBoQua: false,
  statusFilter: "",
  chotFilter: "",
  targetSectionIds: null,
};

// STATUS_META dung chung voi bang - xem manual/SectionTable.jsx.
const STATUS_OPTIONS = Object.entries(STATUS_META).map(([value, m]) => ({
  value,
  label: m.label,
}));

// Loc theo TRANG THAI CHOT cua hoc phan - khac han "Trang thai" o tren (von noi
// ve gio cua tung lop). Giao vu chot dan tung mon nen phai tra loi duoc ngay
// "con nhung mon nao chua chot".
const CHOT_OPTIONS = [
  { value: "chua", label: "Chưa chốt lịch" },
  { value: "roi", label: "Đã chốt lịch" },
];

const TIME_SCHEDULE_REASONS = {
  MISSING_TEACHER: "Chưa có giảng viên",
  NO_CONFIRMED_WINDOW: "Giảng viên chưa khai giờ rảnh đã xác nhận",
  NO_VALID_WINDOW: "Không có khung giờ rảnh đủ số tiết / đúng khối ca",
  SHARED_SESSION: "Lớp học chung chưa khớp khung giờ / cơ sở",
  LOCKED_WITHOUT_TIME: "Lớp đang chốt lịch nhưng chưa có giờ",
  CONFLICT_OR_TIMEOUT: "Chưa xếp được giờ trong lượt tìm kiếm này",
};

function WaitingReason({ item }) {
  const d = item.diagnostic;
  if (!d) return TIME_SCHEDULE_REASONS[item.reason] || "Chưa xếp được giờ phù hợp";
  const t = d.trace;
  const source = { peer: "ước tính theo lớp cùng học phần", semester: "ước tính từ giờ học kỳ",
    default: "thời lượng mặc định", explicit: "số tiết đã nhập", structured: "giờ trong Excel" }[t?.source];
  return <>
    {d.message}. {d.suggestion}
    {!!d.blockingClasses?.length && <div>Lớp liên quan · {d.blockingClasses.join(", ")}</div>}
    {t && <details className="mb-2">
      <summary className="cursor-pointer">Xem cách lọc phương án{t.excelRow ? ` · dòng Excel ${t.excelRow}` : ""}</summary>
      <p>{t.teams} nhóm GV · {t.common} tiết rảnh cộng theo nhóm · cần {t.duration} tiết liên tiếp{source && " (" + source + ")"}.</p>
      <p>Số phương án theo nhóm GV và giờ bắt đầu · {t.consecutive} đủ tiết → {t.valid} đúng ca và ngày → {t.free} tránh lịch có sẵn → {t.remaining} tránh cả lớp mới.</p>
    </details>}
  </>;
}

function ScheduleSummary({ summary: s, quality, preview = false }) {
  if (!s) return null;
  return <div className="rounded-md border p-2 text-sm">
    <strong>{s.simulation ? "Lịch kiểm thử · cần xác minh trước khi dùng" : "Theo giờ rảnh đã xác nhận"}</strong>
    <p>Đủ giờ {s.withTime}/{s.total} · Có giảng viên {s.withTeacher}/{s.total} · Còn chờ {s.waiting}</p>
    <p>Thời lượng ước tính {s.estimated} buổi · {preview ? "Sẽ đổi giờ" : "Đã đổi giờ"} {s.changes} buổi</p>
    {quality?.after && <p>
      Toàn lịch · Tải cao nhất {quality.after.maxLoad} tiết/GV/tuần · Tổng ngày dạy {quality.after.teacherDays}
      {" · "}Tiết trống giữa buổi học của các nhóm SV {quality.after.studentGaps}
      {quality.after.weekTypes === 2 && " (tổng ngày và tiết trống tính trên hai tuần lẻ/chẵn)"}
    </p>}
  </div>;
}

const isUnscheduledSection = (c) => !c.boQua && !c.donViDieuPhoi && !c.sectionChot && Boolean(c.timeAssumed);

// Thay the "Nhap lieu thu cong" don gian cu (2 form roi rac, khong co khai niem
// "hoc phan" tach rieng): bang tong quan mirror 29 cot Excel + click 1 dong mo
// side-panel (SectionEditDrawer) de hoan thien du lieu. Day la NGUON DUY NHAT
// dua ca day sang "Thoi khoa bieu" thay cho tai Excel.
//
// BANG tom tat giu nguyen CSS cu (.xls-*): cau truc dua tren file Excel goc,
// hien 17 cot voi header 2 tang va rowSpan merge-xuong. Padding
// px-3 py-3 cua shadcn Table se lam no phinh gap may lan va mat cong dung. Chi
// phan khung (thanh loc, trang thai, nut) chuyen sang design system.
export default function ManualEntryPage({
  role,
  viewState,
  onViewStateChange,
  focusRequest,
  onFocusHandled, onReturnToCheck, onReturnToSchedule,
}) {
  const { data, loading, initManual, doClearManualTimes, doBoChotSection,
          doBoHocChung, doBoQua, assignUnassignedTeachers, autoScheduleTimes,
          getSectionConflicts, previewAutoRepair, confirmAutoRepair, discardAutoRepair } = useAppData();
  const canEdit = role !== "viewer";
  const canAssign = Boolean(getRoleDefinition(role).canManageData);
  const testerMode = useTesterMode();
  const [confirmedJoint, setConfirmedJoint] = useState(false);
  const [localViewState, setLocalViewState] = useState(DEFAULT_MANUAL_VIEW_STATE);
  const currentViewState = { ...DEFAULT_MANUAL_VIEW_STATE, ...(viewState ?? localViewState) };
  const updateViewState = (patch) => {
    const next = typeof patch === "function" ? patch(currentViewState) : { ...currentViewState, ...patch };
    setLocalViewState(next);
    onViewStateChange?.(next);
  };
  const {
    search, programFilter, cohortFilter, hienBoQua, statusFilter, chotFilter, targetSectionIds,
  } = currentViewState;
  const setSearch = (searchValue) => updateViewState({ search: searchValue, targetSectionIds: null });
  const setProgramFilter = (value) => updateViewState({ programFilter: value });
  const setCohortFilter = (value) => updateViewState({ cohortFilter: value });
  const setHienBoQua = (value) => updateViewState({ hienBoQua: value });
  const setStatusFilter = (value) => updateViewState({ statusFilter: value });
  const setChotFilter = (value) => updateViewState({ chotFilter: value });

  // Da BO lenh refreshData() luc mount o day: AppDataProvider nay nap du lieu
  // ngay khi mo app cho MOI trang, khong rieng trang nay. Giu lai chi lam goi
  // /api/data hai lan o lan tai dau tien.

  // Lop do DON VI KHAC dieu phoi va da bam bo qua: an khoi bang - do dung la cai
  // giao vu muon. Van mo xem lai duoc de bo danh dau khi nham.
  // Lop hoc phan dang mo hop thoai chot (null = dong).
  const [chotSection, setChotSection] = useState(null);
  const [boChotSection, setBoChotSection] = useState(null);
  const [limit, setLimit] = useState(PAGE_STEP);
  // { type: "section"|"teacher"|"course", id: number|"new" } | null (dong) - moi
  // domain co 1 form rieng (SectionEditDrawer/TeacherEditDrawer/CourseEditDrawer),
  // mo dung form theo O nguoi dung click trong bang, khong dong tat ca vao 1 form.
  const [drawer, setDrawer] = useState(null);
  const [drawerIssues, setDrawerIssues] = useState([]);
  const [drawerFromSchedule, setDrawerFromSchedule] = useState(false);
  const [teacherPopupId, setTeacherPopupId] = useState(null);
  const [importOpen, setImportOpen] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const [assignOpen, setAssignOpen] = useState(false);
  const [assigning, setAssigning] = useState(false);
  const [assignError, setAssignError] = useState(null);
  const [assignmentReport, setAssignmentReport] = useState(null);
  const [previewMoves, setPreviewMoves] = useState(false);
  const [previewOptions, setExcelPreview] = useState(null);
  const [preferCloser, setPreferCloser] = useState(false);
  const excelPreview = preferCloser && previewOptions?.alternative ? previewOptions.alternative : previewOptions;
  const [scheduleOpen, setScheduleOpen] = useState(false);
  const [scheduling, setScheduling] = useState(false);
  const [scheduleError, setScheduleError] = useState(null);
  const [timeScheduleReport, setTimeScheduleReport] = useState(null);
  const [conflicts, setConflicts] = useState(null);
  const [repairWarnOpen, setRepairWarnOpen] = useState(false);
  const [repairTestMode, setRepairTestMode] = useState(testerMode);
  const [repairAssignMissing, setRepairAssignMissing] = useState(false);
  const [repairFallbackGuest, setRepairFallbackGuest] = useState(false);
  const [repairDraft, setRepairDraft] = useState(null);
  const [repairDraftOpen, setRepairDraftOpen] = useState(false);
  const [clearWaiting, setClearWaiting] = useState(false);
  const [repairing, setRepairing] = useState(false);
  const [repairError, setRepairError] = useState(null);
  const [repairCommittedNote, setRepairCommittedNote] = useState(null);

  const isManualMode = data?.sourceLabel === "Nhập liệu thủ công";
  const classes = data?.classes || [];

  useEffect(() => {
    setRepairTestMode(testerMode);
  }, [testerMode]);

  useEffect(() => {
    if (!canAssign || !getSectionConflicts || classes.length === 0) {
      setConflicts(null);
      return;
    }
    let cancelled = false;
    getSectionConflicts()
      .then((res) => {
        if (cancelled) return;
        setConflicts(res?.conflicts ?? null);
        setRepairDraft(res?.draft ?? null);
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [canAssign, getSectionConflicts, data]);

  const handleBuildRepairDraft = async () => {
    if (repairing || !previewAutoRepair) return;
    setRepairing(true);
    setRepairError(null);
    setRepairCommittedNote(null);
    try {
      const res = await previewAutoRepair({
        mode: repairTestMode ? "test" : "confirmed",
        assignMissingTeachers: repairAssignMissing,
        fallbackGuestTeachers: repairFallbackGuest,
        timeLimitSeconds: 30,
      });
      setRepairDraft(res?.draft ?? null);
      setClearWaiting(false);
      setRepairWarnOpen(false);
      setRepairDraftOpen(true);
    } catch (error) {
      setRepairError(error.message);
    } finally {
      setRepairing(false);
    }
  };

  const handleConfirmRepairDraft = async () => {
    if (repairing || !repairDraft || !confirmAutoRepair) return;
    setRepairing(true);
    setRepairError(null);
    try {
      const res = await confirmAutoRepair(repairDraft.draftId, clearWaiting);
      const d = res?.appliedRepair ?? repairDraft;
      setConflicts(res?.conflicts ?? null);
      setRepairDraft(null);
      setRepairDraftOpen(false);
      setClearWaiting(false);
      setRepairCommittedNote(
        `Đã ghi bản sửa tự động vào database: `
        + (d.teacherChangeCount ? `đổi GV ${d.teacherChangeCount} lớp, ` : "")
        + `đổi giờ ${d.movedCount} lớp, xếp mới ${d.scheduledCount} lớp`
        + (clearWaiting && d.waiting?.some((w) => w.wasPlaced)
          ? `, đưa ${d.waiting.filter((w) => w.wasPlaced).length} lớp chưa gỡ được về chờ xếp.`
          : "."),
      );
    } catch (error) {
      setRepairError(error.message);
    } finally {
      setRepairing(false);
    }
  };

  const handleDiscardRepairDraft = async () => {
    if (repairing || !discardAutoRepair) return;
    setRepairing(true);
    setRepairError(null);
    try {
      await discardAutoRepair();
      setRepairDraft(null);
      setRepairDraftOpen(false);
      setClearWaiting(false);
    } catch (error) {
      setRepairError(error.message);
    } finally {
      setRepairing(false);
    }
  };

  const draftWasPlacedWaiting = (repairDraft?.waiting || []).filter((w) => w.wasPlaced);
  const canApplyDraft = Boolean(
    repairDraft && (
      repairDraft.teacherChangeCount > 0
      || repairDraft.movedCount > 0
      || repairDraft.scheduledCount > 0
      || (clearWaiting && draftWasPlacedWaiting.length > 0)
    ),
  );
  const draftAfterConflicts = repairDraft
    ? (clearWaiting ? repairDraft.afterConflicts : (repairDraft.afterConflictsKeepPlaced || repairDraft.afterConflicts))
    : null;
  const formatConflictParts = (c) => {
    if (!c) return "";
    const parts = [];
    if (c.teachers) parts.push(`${c.teachers} trùng giảng viên`);
    if (c.students) parts.push(`${c.students} trùng nhóm sinh viên`);
    if (c.campuses) parts.push(`${c.campuses} lệch cơ sở`);
    if (c.rooms) parts.push(`${c.rooms} trùng phòng`);
    if (c.blockIssues) parts.push(`${c.blockIssues} lệch khối/ngày`);
    return parts.join(" · ");
  };
  const placeholderIds = new Set((data?.teachers || []).filter((t) => t.isPlaceholder).map((t) => t.id));
  const unassignedIds = classes
    .filter((c) => {
      const ids = c.teacherIds ?? [c.teacherId];
      return !c.boQua && !c.donViDieuPhoi && ids.length === 1 && placeholderIds.has(ids[0]);
    })
    .map((c) => c.sectionId);
  const unassignedCount = unassignedIds.length;
  const allUnscheduledIds = classes.filter(isUnscheduledSection).map((c) => c.sectionId);
  const fullAutoCount = new Set([...unassignedIds, ...allUnscheduledIds]).size;

  const handleAssignAll = async () => {
    if (assigning) return;
    setAssigning(true);
    setAssignError(null);
    try {
      const result = await assignUnassignedTeachers("confirmed");
      setAssignmentReport(result.autoAssignment);
      setAssignOpen(false);
    } catch (error) {
      setAssignError(error.message);
    } finally {
      setAssigning(false);
    }
  };
  const handledFocusRef = useRef(null);

  useEffect(() => {
    if (!focusRequest || handledFocusRef.current === focusRequest.seq) return;
    const ids = new Set(focusRequest.targets.map((target) => String(target.id)));
    const targets = classes.filter((item) => ids.has(String(item.sectionId)));
    if (targets.length !== ids.size) return;
    handledFocusRef.current = focusRequest.seq;
    updateViewState({
      search: focusRequest.targets.map((target) => target.classCode || `#${target.id}`).join(", "),
      targetSectionIds: focusRequest.targets.map((target) => target.id),
      programFilter: programFilter && targets.every((item) => (item.programParts ?? []).includes(programFilter)) ? programFilter : "",
      cohortFilter: cohortFilter && targets.every((item) => (item.cohortParts ?? []).includes(cohortFilter)) ? cohortFilter : "",
      statusFilter: statusFilter && targets.every((item) => item.status === statusFilter) ? statusFilter : "",
      chotFilter: chotFilter && targets.every((item) => chotFilter === "roi" ? item.sectionChot : !item.sectionChot) ? chotFilter : "",
      hienBoQua: hienBoQua || targets.some((item) => item.boQua),
    });
    setLimit(Math.max(PAGE_STEP, targets.length));
    const target = focusRequest.targets[0];
    if (canAssign && target?.action) {
      setDrawerIssues(target.issues || []);
      setDrawerFromSchedule(true);
      setDrawer(target.action === "teacher"
        ? { type: "teacher", id: target.teacherId }
        : { type: "section", id: target.id });
    }
    onFocusHandled?.(focusRequest.seq);
  }, [focusRequest?.seq, classes]);

  // O GHEP ("BCSE+MJM", "VJU2023+VJU2024") = lop cua CA HAI -> danh sach chon la
  // cac ma DON (backend tach san o programParts/cohortParts). Nho vay chon "BCSE"
  // ra ca lop "BCSE+MJM", va het canh "VJU2023+VJU2024" voi "VJU2024+VJU2023"
  // nam thanh hai muc gan giong nhau trong danh sach.
  const programs = useMemo(
    () => [...new Set(classes.flatMap((c) => c.programParts ?? []))].sort(),
    [classes],
  );

  // Khoa (cot "Khóa", vd VJU2026) - lay tu chinh du lieu dang co, khong chot cung
  // danh sach: moi ky file lai co khoa moi. Sap giam dan de khoa moi nhat len dau.
  const cohorts = useMemo(
    () => [...new Set(classes.flatMap((c) => c.cohortParts ?? []))].sort().reverse(),
    [classes],
  );

  const visible = useMemo(() => {
    const q = search.trim().toLowerCase();
    const targetIds = targetSectionIds ? new Set(targetSectionIds.map(String)) : null;
    return classes.filter((c) => {
      if (targetIds && !targetIds.has(String(c.sectionId))) return false;
      if (c.boQua && !hienBoQua) return false;
      if (programFilter && !(c.programParts ?? []).includes(programFilter)) return false;
      if (cohortFilter && !(c.cohortParts ?? []).includes(cohortFilter)) return false;
      if (statusFilter && c.status !== statusFilter) return false;
      if (chotFilter === "roi" && !c.sectionChot) return false;
      if (chotFilter === "chua" && c.sectionChot) return false;
      if (targetIds || !q) return true;
      if (q.startsWith("#")) {
        const idQuery = q.slice(1).trim();
        return /^\d+$/.test(idQuery) && String(c.sectionId) === String(Number(idQuery));
      }
      return [c.courseName, c.classCode, c.teacherName, String(c.sectionId)]
        .some((v) => (v || "").toLowerCase().includes(q));
    });
  }, [classes, search, programFilter, cohortFilter, statusFilter, chotFilter, hienBoQua, targetSectionIds]);

  // Hai con so cho khoi "don vi khac dieu phoi" ngay tren bang.
  const soBoQua = useMemo(() => classes.filter((c) => c.boQua).length, [classes]);
  const soDeXuatBoQua = useMemo(
    () => classes.filter((c) => c.donViDieuPhoi && !c.boQua).length,
    [classes],
  );
  const visibleUnscheduledIds = useMemo(
    () => visible.filter(isUnscheduledSection).map((c) => c.sectionId),
    [visible],
  );
  const closeSchedule = () => {
    if (scheduling) return;
    if (excelPreview) {
      autoScheduleTimes({ discardExcelMoves: excelPreview.id }).catch(() => {});
    }
    setExcelPreview(null);
    setPreviewMoves(false);
    setScheduleOpen(false);
  };
  const handleAutoSchedule = async () => {
    if (scheduling) return;
    setScheduling(true);
    setScheduleError(null);
    try {
      const payload = testerMode
        ? { mode: "test", assignTeachers: true }
        : confirmedJoint ? { mode: "confirmed", assignTeachers: true }
        : { mode: "confirmed", sectionIds: visibleUnscheduledIds };
      if (testerMode && previewMoves) payload.previewExcelMoves = true;
      const result = await autoScheduleTimes(excelPreview ? { confirmExcelMoves: excelPreview.id } : payload);
      if (result?.excelPreview) {
        setPreferCloser(false);
        setExcelPreview(result.excelPreview);
        return;
      }
      setExcelPreview(null);
      setPreviewMoves(false);
      setAssignmentReport((testerMode || confirmedJoint) && result?.autoAssignment?.total ? result.autoAssignment : null);
      setTimeScheduleReport(result?.autoSchedule || null);
      setScheduleOpen(false);
    } catch (error) {
      setScheduleError(error.message);
    } finally {
      setScheduling(false);
    }
  };
  const shown = visible.slice(0, limit);

  // Tooltip nhom hoc chung phai goi lop bang MA LOP, khong phai id noi bo (#317)
  // - dung quy uoc chung cua du an (xem adapters/problemInbox.js).
  const maLopTheoId = useMemo(
    () => new Map(classes.map((c) => [c.sectionId, c.classCode])),
    [classes],
  );
  const tenLop = (sid) => maLopTheoId.get(sid) || `#${sid}`;

  const tienDoChot = useMemo(() => {
    const tong = classes.length;
    const roi = classes.filter((c) => c.sectionChot).length;
    return { tong, roi, con: tong - roi };
  }, [classes]);

  const handleBoChot = (c) => (e) => {
    e.stopPropagation();
    setBoChotSection(c);
  };

  const confirmBoChot = async () => {
    if (!boChotSection) return;
    try {
      await doBoChotSection(boChotSection.sectionId);
      setBoChotSection(null);
    } catch {
      return;
    }
  };

  const handleStart = async () => {
    if (data && (data.numSections > 0 || data.numTeachers > 0)) {
      const ok = window.confirm(
        "Bắt đầu học kỳ mới sẽ XÓA HẾT dữ liệu hiện tại (kể cả dữ liệu đã nạp từ Excel). Tiếp tục?",
      );
      if (!ok) return;
    }
    await initManual();
    setDrawer(null);
  };

  // Xoa gio hang loat: CHINH XAC cac lop dang hien theo bo loc/tim kiem hien
  // tai (visible, chua cat trang limit) - WYSIWYG, khong phai toan bo du lieu.
  const handleClearTimes = async () => {
    if (visible.length === 0) return;
    const ok = window.confirm(
      `Xoá giờ (Thứ/Tiết đầu/Tiết cuối) của ${visible.length} lớp đang hiển thị? ` +
      `Các lớp này sẽ chuyển về "để hệ thống tự xếp". Không hoàn tác được.`,
    );
    if (!ok) return;
    await doClearManualTimes(visible.map((c) => c.sectionId));
  };

  const openSection = (id) => (e) => { e?.stopPropagation(); setDrawer({ type: "section", id }); };
  const openTeacher = (id) => (e) => { e?.stopPropagation(); setDrawer({ type: "teacher", id }); };
  const openCourse = (id) => (e) => { e?.stopPropagation(); setDrawer({ type: "course", id }); };

  const selectedSection = drawer?.type === "section" && drawer.id !== "new"
    ? classes.find((c) => c.sectionId === drawer.id) || null
    : null;
  const selectedTeacherId = teacherPopupId ?? (drawer?.type === "teacher" ? drawer.id : null);
  const selectedTeacher = selectedTeacherId != null && selectedTeacherId !== "new"
    ? (data?.teachers || []).find((t) => t.id === selectedTeacherId) || null
    : null;
  const selectedCourse = drawer?.type === "course" && drawer.id !== "new"
    ? (data?.courses || []).find((c) => c.id === drawer.id) || null
    : null;

  return (
    // KHONG boc trong the: bang mirror 29 cot da rong hon man hinh san, ngoi
    // trong the co padding + vien chi lam no cuon ngang som hon can thiet.
    // AppLayout duoc goi voi bleed=true cho trang nay (xem BLEED_PAGES trong
    // App.jsx) nen vung noi dung khong con padding - thanh cong cu va bang tu lo
    // le trai/phai cua rieng chung.
    //
    // CHIEM TRON chieu cao con lai (AppLayout duoc goi voi fullHeight=true cho
    // trang nay): canh bao va thanh cong cu la flex item co dinh, BANG lay het
    // phan con lai va tu cuon - co the bang moi "dong bang" duoc hang tieu de va
    // 5 cot dau (xem .xls-scroll trong styles.css).
    <div className="flex min-h-0 flex-1 flex-col">
      {onReturnToCheck && <div className="px-4 pt-2">
        <Button size="sm" variant="outline" disabled={loading} onClick={onReturnToCheck}>
          Quay lại kiểm tra xếp lịch
        </Button>
      </div>}
      {(!canEdit || (canEdit && !isManualMode)) && (
        <div className="shrink-0 px-4 pt-3 md:px-6">
          {!canEdit && (
            <Notice tone="slate" icon={Eye}>
              Vai trò "Xem thôi" — không thể sửa.
            </Notice>
          )}
          {canEdit && !isManualMode && (
            <Notice tone="amber" icon={TriangleAlert}>
              Chưa ở chế độ nhập liệu — bấm "Bắt đầu học kỳ mới".
            </Notice>
          )}
        </div>
      )}

      <div className="flex min-h-0 flex-1 flex-col">
        {/* Thanh cong cu LUON hien: bang co toi vai tram lop, cuon xuong ma mat
            o tim/bo loc/nut thi phai cuon nguoc len moi lam tiep duoc.

            Truoc day dat `sticky top-(--page-header-h)` vi ca trang cuon chung.
            Nay trang la mot cot flex chiem tron chieu cao, cuon doc do CHINH
            bang lo (xem fullHeight trong AppLayout) - thanh nay chi can la flex
            item khong co lai (`shrink-0`) la da dung yen, khong can sticky nua. */}
        <div className="glass-toolbar shrink-0 border-b">
        <div className="flex flex-wrap items-center gap-2 px-4 py-3 md:px-6">
          <h2 className="mr-1 text-sm font-semibold">
            Lớp đã nhập ({visible.length}
            {visible.length !== classes.length && `/${classes.length}`})
          </h2>

          <ListSearch
            value={search}
            onChange={setSearch}
            placeholder="Tìm mã lớp, học phần, GV, #id"
            className="w-full sm:w-64"
          />
          <FilterSelect
            label="Mọi chương trình"
            searchable
            value={programFilter || null}
            options={programs}
            onChange={(v) => setProgramFilter(v ?? "")}
          />
          <FilterSelect
            label="Mọi khoá"
            searchable
            value={cohortFilter || null}
            options={cohorts}
            onChange={(v) => setCohortFilter(v ?? "")}
          />
          <FilterSelect
            label="Mọi trạng thái"
            value={statusFilter || null}
            options={STATUS_OPTIONS}
            onChange={(v) => setStatusFilter(v ?? "")}
          />
          <FilterSelect
            label="Mọi tình trạng chốt lịch"
            value={chotFilter || null}
            options={CHOT_OPTIONS}
            onChange={(v) => setChotFilter(v ?? "")}
          />
          {/* Tien do tinh tren CA KY, khong theo bo loc dang hien: dem tung lop
              hoc phan vi moi lop co khoa doc lap. */}
          {tienDoChot.tong > 0 && (
            <button
              type="button"
              data-slot="button"
              data-variant="outline"
              className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs"
              title={`${tienDoChot.roi} lớp đã chốt lịch, còn ${tienDoChot.con} chưa chốt. Bấm để lọc.`}
              onClick={() => setChotFilter(chotFilter === "chua" ? "" : "chua")}
            >
              <Lock className="size-3.5" />
              Chốt lịch{" "}
              <strong className="tabular-nums">
                {tienDoChot.roi}/{tienDoChot.tong}
              </strong>{" "}
              lớp
              {tienDoChot.con > 0 && (
                <span className="text-amber-700">· còn {tienDoChot.con}</span>
              )}
            </button>
          )}

          <div className="ml-auto flex flex-wrap items-center gap-2">
            {canAssign && (testerMode ? (
              <Button
                variant="outline"
                size="sm"
                disabled={loading || fullAutoCount === 0 || !autoScheduleTimes}
                onClick={() => { setConfirmedJoint(false); setScheduleError(null); setScheduleOpen(true); }}
                title="Chế độ kiểm thử: phân công giảng viên còn trống và tự động xếp giờ cho toàn bộ dữ liệu trong một lượt"
              >
                <Wand2 className="size-4" />
                Tự động phân công &amp; xếp giờ ({fullAutoCount})
              </Button>
            ) : (
              <>
                <Button variant="outline" size="sm" disabled={loading || !fullAutoCount || !autoScheduleTimes}
                  onClick={() => { setConfirmedJoint(true); setScheduleError(null); setScheduleOpen(true); }}>
                  Xếp theo giờ GV đã xác nhận
                </Button>
                <Button variant="outline" size="sm" disabled={loading || unassignedCount === 0 || !assignUnassignedTeachers}
                  onClick={() => { setAssignError(null); setAssignOpen(true); }}>
                  <Wand2 className="size-4" />
                  Tự động phân công giảng viên ({unassignedCount})
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={loading || visibleUnscheduledIds.length === 0 || !autoScheduleTimes}
                  onClick={() => { setConfirmedJoint(false); setScheduleError(null); setScheduleOpen(true); }}
                  title={`Tự động xếp giờ trống không xung đột cho ${visibleUnscheduledIds.length} lớp chưa có giờ đang hiển thị`}
                >
                  <CalendarClock className="size-4" />
                  Tự động xếp giờ ({visibleUnscheduledIds.length})
                </Button>
              </>
            ))}
            {canEdit && isManualMode && (
              <>
                <Button variant="outline" size="sm" onClick={() => setDrawer({ type: "teacher", id: "new" })} title="Thêm giảng viên mới">
                  <Plus className="size-4" />
                  Giảng viên
                </Button>
                <Button variant="outline" size="sm" onClick={() => setDrawer({ type: "course", id: "new" })}>
                  <Plus className="size-4" />
                  Học phần
                </Button>
                <Button size="sm" onClick={() => setDrawer({ type: "section", id: "new" })}>
                  <Plus className="size-4" />
                  Thêm lớp
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={loading || visible.length === 0}
                  onClick={handleClearTimes}
                  title={`Đặt lại Thứ/Tiết đầu/Tiết cuối của ${visible.length} lớp đang hiển thị thành "để hệ thống tự xếp"`}
                >
                  <Eraser className="size-4" />
                  Xoá giờ ({visible.length})
                </Button>
              </>
            )}
            {canEdit && (
              <Button
                variant="outline"
                size="sm"
                disabled={loading}
                onClick={() => setImportOpen(true)}
                title="Nạp file kế hoạch giảng dạy (.xlsx) của kỳ cũ vào form"
              >
                <Upload className="size-4" />
                Nhập từ Excel
              </Button>
            )}
            {classes.length > 0 && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setExportOpen(true)}
                title="Xuất Dữ liệu học phần ra file .xlsx theo khuôn FATE"
              >
                <Download className="size-4" />
                Xuất file
              </Button>
            )}
            {canEdit && (
              <Button
                variant="outline"
                size="sm"
                className="text-destructive"
                disabled={loading}
                onClick={handleStart}
                title="Xóa hết dữ liệu hiện tại và bắt đầu lại"
              >
                <RotateCcw className="size-4" />
                {loading ? "Đang xử lý…" : "Bắt đầu học kỳ mới"}
              </Button>
            )}
          </div>
        </div>

        {/* Chu giai cho ba vung nen trong bang: bam vao vung nao mo form nao.
            O mau lay DUNG mau nen cua vung (bien --xls-z-*), khong go tay lai -
            de doi mau vung thi chu giai tu theo. Nam TRONG khoi sticky de cuon
            sau van con doc duoc. */}
        <div className="text-muted-foreground flex flex-wrap items-center gap-x-4 gap-y-1 border-t px-4 py-1.5 text-[11px] md:px-6">
          <span className="font-medium">Bấm vào ô để mở form:</span>
          <span className="inline-flex items-center gap-1.5">
            <span className="xls-swatch xls-z-course" aria-hidden="true" />
            4 cột đầu → <strong className="text-foreground font-medium">Học phần</strong>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="xls-swatch xls-z-teacher" aria-hidden="true" />
            nhóm “Thông tin giảng viên” → <strong className="text-foreground font-medium">Giảng viên</strong>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="xls-swatch" aria-hidden="true" />
            các cột còn lại → <strong className="text-foreground font-medium">Lớp học phần</strong>
          </span>
        </div>
        </div>

        {/* LOP DO DON VI KHAC DIEU PHOI - o giang vien khong ghi ten nguoi ma ghi
            "Phong Dao tao dieu phoi"/"JLE dieu phoi". Do la mon chung (Triet hoc,
            GDTC, tieng Nhat...) don vi khac lo, khoa khong xep. Tren du lieu that
            la 66 dong khong lien quan, va 55 trong so do dang CHAN nut Giai.
            Xem webapp/domain/bo_qua.py. */}
        {canEdit && soDeXuatBoQua > 0 && (
          <Notice tone="amber" icon={EyeOff}>
            <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span>
                <strong>{soDeXuatBoQua} lớp</strong> do đơn vị khác điều phối (ô giảng
                viên ghi "Phòng Đào tạo điều phối" / "JLE điều phối") — khoa không xếp
                những lớp này.
              </span>
              <Button
                size="sm"
                variant="outline"
                disabled={loading}
                onClick={() => doBoQua(null, true)}
                title="Ẩn khỏi danh sách và loại khỏi thuật toán. Dữ liệu vẫn còn, hiện lại được."
              >
                <EyeOff className="size-4" />
                Bỏ qua {soDeXuatBoQua} lớp
              </Button>
            </span>
          </Notice>
        )}

        {soBoQua > 0 && (
          <Notice tone="slate" icon={EyeOff}>
            <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span>
                Đang bỏ qua <strong>{soBoQua} lớp</strong> do đơn vị khác điều phối —
                không hiện trong danh sách, không đưa vào thuật toán. Dữ liệu vẫn còn
                và vẫn xuất ra Excel được.
              </span>
              <Button size="sm" variant="ghost" onClick={() => setHienBoQua(!hienBoQua)}>
                {hienBoQua ? "Ẩn lại" : "Xem"}
              </Button>
              {canEdit && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={loading}
                  onClick={() => doBoQua(null, false)}
                  title="Đưa toàn bộ các lớp này trở lại danh sách và thuật toán"
                >
                  <Eye className="size-4" />
                  Hiện lại tất cả
                </Button>
              )}
            </span>
          </Notice>
        )}

        {canAssign && (conflicts?.hasIssues || repairDraft) && (
          <Notice tone="amber" icon={TriangleAlert}>
            <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span>
                {conflicts?.hasIssues ? (
                  <>
                    <strong>Phát hiện {conflicts.total} xung đột/cảnh báo</strong> ({formatConflictParts(conflicts)}).{" "}
                  </>
                ) : null}
                {repairDraft ? (
                  <span>Đang có <strong>bản tạm sửa tự động</strong> chờ xác nhận (chưa ghi vào database).</span>
                ) : (
                  <span>Có thể chạy sửa tự động để dựng bản tạm trước khi ghi vào database.</span>
                )}
              </span>
              {repairDraft ? (
                <>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={loading || repairing}
                    onClick={() => { setRepairError(null); setRepairDraftOpen(true); }}
                  >
                    <Wand2 className="size-4" />
                    Xem bản tạm
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={loading || repairing}
                    onClick={handleDiscardRepairDraft}
                  >
                    Huỷ bản tạm
                  </Button>
                </>
              ) : (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={loading || repairing || !previewAutoRepair}
                  onClick={() => { setRepairError(null); setRepairWarnOpen(true); }}
                >
                  <Wand2 className="size-4" />
                  Sửa tự động
                </Button>
              )}
            </span>
          </Notice>
        )}

        {repairCommittedNote && (
          <Notice tone="emerald">
            <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span>{repairCommittedNote}</span>
              <Button variant="ghost" size="sm" onClick={() => setRepairCommittedNote(null)}>Đóng</Button>
            </span>
          </Notice>
        )}

        {assignmentReport && (
          <Notice tone={assignmentReport.unresolved.length ? "amber" : "slate"}>
            <div className="space-y-2">
              <strong>Đã phân công {assignmentReport.assignedCount}/{assignmentReport.total} lớp{assignmentReport.mode === "test" ? " (kiểm thử)" : ""}.</strong>
              <div className="max-h-40 overflow-y-auto text-sm">
                {assignmentReport.assignments.map((a) => <div key={a.sectionId}>{a.classCode || a.courseName} → {a.teacherName} · {a.tier === 0 ? "Đã duyệt" : a.tier === 1 ? "Cùng học phần" : "Cùng CTĐT (kiểm thử)"}{a.fixed ? " · giữ giờ cố định" : a.scheduled ? " · đã xếp giờ" : " · chờ xếp giờ"}{a.needsExpertiseReview && " · cần duyệt chuyên môn"}{a.programSourceRow && ` · CTĐT từ dòng ${a.programSourceRow}`}</div>)}
                {assignmentReport.unresolved.map((a) => <div key={a.sectionId}>{a.classCode || a.courseName} · {a.diagnostic ? <WaitingReason item={a} /> : a.reason === "NO_ELIGIBLE_TEACHER" ? "Chưa có ứng viên" : a.reason === "HOC_CHUNG" ? "Lớp học chung" : "Chưa tìm được giảng viên rảnh phù hợp"}</div>)}
              </div>
              <Button variant="ghost" size="sm" onClick={() => setAssignmentReport(null)}>Đóng kết quả</Button>
            </div>
          </Notice>
        )}

        {timeScheduleReport && (
          <Notice tone={timeScheduleReport.summary?.waiting || timeScheduleReport.unresolved?.length ? "amber" : "emerald"}>
            <div className="space-y-2">
              <ScheduleSummary summary={timeScheduleReport.summary} quality={timeScheduleReport.quality} />
              <strong>
                Đã tự động xếp giờ {timeScheduleReport.scheduledCount}/{timeScheduleReport.total} lớp
                {timeScheduleReport.mode === "test" ? " (kiểm thử)" : ""}.
              </strong>
              <div className="max-h-40 overflow-y-auto text-sm">
                {(timeScheduleReport.scheduled || []).map((item) => (
                  <div key={item.sectionId}>
                    {item.classCode || item.courseName} → {item.timeLabel}
                  </div>
                ))}
                {timeScheduleReport.rearrangedCount > 0 && (
                  <div className="pt-1 font-medium">
                    {timeScheduleReport.additionalCount
                      ? `Đã đổi giờ ${timeScheduleReport.rearrangedCount} lớp Excel theo đề xuất đã duyệt`
                      : `Đã tự động xoay lại ${timeScheduleReport.rearrangedCount} lớp tự xếp khác:`}
                  </div>
                )}
                {(timeScheduleReport.rearranged || []).map((item) => (
                  <div key={`rot-${item.sectionId}`}>
                    {item.classCode || item.courseName}: {item.oldTimeLabel} → {item.timeLabel}
                  </div>
                ))}
                {(timeScheduleReport.unresolved || []).map((item) => (
                  <div key={item.sectionId}>
                    {item.classCode || item.courseName} · <WaitingReason item={item} />
                  </div>
                ))}
              </div>
              <Button variant="ghost" size="sm" onClick={() => setTimeScheduleReport(null)}>Đóng kết quả</Button>
            </div>
          </Notice>
        )}

        <SectionTable
          rows={shown}
          canEdit={canEdit}
          loading={loading}
          tenLop={tenLop}
          onOpenSection={openSection}
          onOpenCourse={openCourse}
          onOpenTeacher={openTeacher}
          onChot={setChotSection}
          onBoChot={handleBoChot}
          onBoHocChung={doBoHocChung}
        />

        {visible.length > shown.length && (
          <div className="flex shrink-0 justify-center border-t p-3">
            <Button variant="outline" size="sm" onClick={() => setLimit((l) => l + PAGE_STEP)}>
              Hiện thêm {Math.min(PAGE_STEP, visible.length - shown.length)} lớp (còn{" "}
              {visible.length - shown.length})
            </Button>
          </div>
        )}
      </div>

      {drawer?.type === "section" && (
        <SectionEditDrawer
          data={data}
          section={selectedSection}
          focusIssues={drawerIssues}
          onReturnToSchedule={drawerFromSchedule ? onReturnToSchedule : null}
          onClose={() => { setTeacherPopupId(null); setDrawerIssues([]); setDrawerFromSchedule(false); setDrawer(null); }}
          onDuplicated={(newId) => { setDrawerIssues([]); setDrawerFromSchedule(false); setDrawer({ type: "section", id: newId }); }}
          // Bam "Giờ dạy" canh mot giang vien trong lop -> mo popup cua
          // chinh nguoi do (co muc khai gio co the day) tren popup Sua lop.
          onOpenTeacher={setTeacherPopupId}
          onAutoScheduleResult={setTimeScheduleReport}
        />
      )}
      {(drawer?.type === "teacher" || (drawer?.type === "section" && teacherPopupId != null)) && (
        <TeacherEditDrawer
          data={data}
          teacher={selectedTeacher}
          onClose={() => { setTeacherPopupId(null); if (drawer?.type === "teacher") setDrawer(null); }}
        />
      )}
      {drawer?.type === "course" && (
        <CourseEditDrawer
          course={selectedCourse}
          classes={classes}
          onClose={() => setDrawer(null)}
        />
      )}

      <ImportExcelDialog open={importOpen} onOpenChange={setImportOpen} />
      <Dialog open={repairWarnOpen} onOpenChange={(open) => !repairing && setRepairWarnOpen(open)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Cảnh báo trước khi sửa tự động</DialogTitle>
            <DialogDescription>
              Hệ thống sẽ KHÔNG ghi thẳng vào database mà chỉ dựng một bản tạm để bạn kiểm tra và xác nhận.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 text-sm">
            <div className="rounded-md border p-3 space-y-1">
              <div className="font-medium">Sẽ bỏ qua / giữ nguyên:</div>
              <ul className="list-disc pl-5 text-muted-foreground space-y-0.5">
                <li>Lớp người dùng đã chốt lịch tay</li>
                <li>Lớp đã ghim tay trên lưới</li>
                <li>Lớp có giờ nhập thủ công</li>
                <li>Lớp do đơn vị khác điều phối (đang bỏ qua)</li>
              </ul>
            </div>
            <div className="rounded-md border border-amber-500/40 bg-amber-500/10 p-3 space-y-1">
              <div className="font-medium">Có thể bị đổi giờ / ghi đè trong bản tạm:</div>
              <ul className="list-disc pl-5 text-muted-foreground space-y-0.5">
                <li>Lớp có giờ chốt từ file Excel (<code>chot.tuFile</code>)</li>
                <li>Lớp do hệ thống tự xếp giờ trước đó</li>
                <li>Các lớp đang chờ xếp có đủ điều kiện giờ rảnh</li>
              </ul>
            </div>
            <div className="space-y-2 rounded-md border p-3">
              <div className="font-medium text-xs">Tùy chọn luồng tự động (chỉ áp dụng trên bản tạm):</div>
              <label className="flex items-start gap-2 text-xs text-muted-foreground cursor-pointer">
                <input
                  type="checkbox"
                  className="mt-0.5"
                  checked={repairAssignMissing}
                  disabled={repairing}
                  onChange={(e) => setRepairAssignMissing(e.target.checked)}
                />
                <span>Tự động phân công giảng viên cho lớp còn trống trước khi xoay giờ.</span>
              </label>
              <label className="flex items-start gap-2 text-xs text-muted-foreground cursor-pointer">
                <input
                  type="checkbox"
                  className="mt-0.5"
                  checked={repairFallbackGuest}
                  disabled={repairing}
                  onChange={(e) => setRepairFallbackGuest(e.target.checked)}
                />
                <span>Fallback sang giảng viên thỉnh giảng cho các lớp cơ hữu còn kẹt xung đột.</span>
              </label>
              <label className="flex items-start gap-2 text-xs text-muted-foreground cursor-pointer">
                <input
                  type="checkbox"
                  className="mt-0.5"
                  checked={repairTestMode}
                  disabled={repairing}
                  onChange={(e) => setRepairTestMode(e.target.checked)}
                />
                <span>Dùng cả giờ rảnh sinh tự động và ứng viên cùng học phần / CTĐT (kiểm thử).</span>
              </label>
            </div>
            {repairError && <Notice tone="red">{repairError}</Notice>}
          </div>
          <DialogFooter>
            <Button variant="outline" type="button" disabled={repairing} onClick={() => setRepairWarnOpen(false)}>
              Hủy
            </Button>
            <Button type="button" disabled={repairing} onClick={handleBuildRepairDraft}>
              {repairing ? "Đang dựng bản tạm…" : "Dựng bản tạm"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={repairDraftOpen && Boolean(repairDraft)} onOpenChange={(open) => !repairing && setRepairDraftOpen(open)}>
        <DialogContent className="max-h-[88vh] sm:max-w-3xl gap-0 overflow-hidden p-0">
          <DialogHeader className="border-b px-6 py-4">
            <DialogTitle>Bản tạm sửa tự động (chưa ghi vào database)</DialogTitle>
            <DialogDescription>
              Trạng thái bộ giải: {repairDraft?.status}
              {repairDraft?.attempts != null ? ` · ${repairDraft.attempts} lượt/${repairDraft.elapsedSeconds ?? 0}s (giới hạn ${repairDraft.timeLimitSeconds ?? 30}s)` : ""}
              {" · "}Chế độ: {repairDraft?.mode === "test" ? "Kiểm thử" : "Chính thức"}.{" "}
              {repairDraft?.canConfirm
                ? "Hãy đối chiếu trước khi xác nhận ghi."
                : "Không có thay đổi mới nào để áp dụng — bạn có thể đóng hoặc huỷ bản tạm."}
            </DialogDescription>
          </DialogHeader>
          <div className="max-h-[64vh] space-y-4 overflow-y-auto px-6 py-4 text-sm">
            {repairDraft && (
              <>
                {repairDraft.timeoutMessage && (
                  <Notice tone="amber" icon={TriangleAlert}>
                    {repairDraft.timeoutMessage}
                  </Notice>
                )}

                <div className="overflow-x-auto rounded-md border bg-background">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-muted/60">
                      <tr>
                        <th className="px-3 py-2 font-medium">Chỉ số</th>
                        <th className="px-3 py-2 font-medium">Trước</th>
                        <th className="px-3 py-2 font-medium">Sau (bản tạm)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {[
                        ["Trùng giảng viên", repairDraft.beforeConflicts?.teachers, draftAfterConflicts?.teachers],
                        ["Trùng nhóm sinh viên", repairDraft.beforeConflicts?.students, draftAfterConflicts?.students],
                        ["Lệch cơ sở trong ngày", repairDraft.beforeConflicts?.campuses, draftAfterConflicts?.campuses],
                        ["Trùng phòng", repairDraft.beforeConflicts?.rooms, draftAfterConflicts?.rooms],
                        ["Lệch khối ca / ngày", repairDraft.beforeConflicts?.blockIssues, draftAfterConflicts?.blockIssues],
                        ["Tổng cảnh báo", repairDraft.beforeConflicts?.total, draftAfterConflicts?.total],
                      ].map(([label, before, after]) => (
                        <tr key={label}>
                          <td className="px-3 py-1.5">{label}</td>
                          <td className="px-3 py-1.5 tabular-nums">{before ?? 0}</td>
                          <td className="px-3 py-1.5 font-medium tabular-nums">{after ?? 0}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {draftWasPlacedWaiting.length > 0 && (
                  <label className="flex items-start gap-2 rounded-md border border-amber-500/40 bg-amber-500/10 p-3 text-xs cursor-pointer">
                    <input
                      type="checkbox"
                      className="mt-0.5"
                      checked={clearWaiting}
                      disabled={repairing}
                      onChange={(e) => setClearWaiting(e.target.checked)}
                    />
                    <span>
                      Cho phép tạm đưa <strong>{draftWasPlacedWaiting.length} lớp chưa gỡ được</strong> về trạng thái chờ xếp
                      (nếu không bật, các lớp này giữ nguyên giờ cũ và vẫn có thể còn xung đột như bảng trên).
                    </span>
                  </label>
                )}

                {repairDraft.teacherChangeCount > 0 && (
                  <div className="space-y-1">
                    <div className="font-medium">Đổi / phân công giảng viên ({repairDraft.teacherChangeCount} lớp):</div>
                    <div className="rounded-md border bg-background p-2.5 text-xs space-y-1">
                      {repairDraft.teacherChanges.map((item) => (
                        <div key={`tc-${item.sectionId}-${item.reason}`} className="truncate" title={`${item.classCode || ""} ${item.courseName || ""}`}>
                          <span className="text-muted-foreground tabular-nums">#{item.sectionId}</span>{" "}
                          <strong>{item.classCode || item.courseName}</strong>
                          {item.reason === "fallback_guest" ? " [fallback TG]" : " [phân công GV]"}:{" "}
                          {item.oldTeacherName || "Chưa phân công"} → <strong>{item.newTeacherName}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {repairDraft.movedCount > 0 && (
                  <div className="space-y-1">
                    <div className="font-medium">Đổi giờ ({repairDraft.movedCount} lớp):</div>
                    <div className="rounded-md border bg-background p-2.5 text-xs space-y-1">
                      {repairDraft.moved.map((item) => (
                        <div key={`mv-${item.sectionId}`} className="truncate" title={`${item.classCode || ""} ${item.courseName || ""}`}>
                          <span className="text-muted-foreground tabular-nums">#{item.sectionId}</span>{" "}
                          <strong>{item.classCode || item.courseName}</strong>
                          {item.wasImportLock ? " [từ file]" : " [tự xếp]"}: {item.oldTimeLabel} → <strong>{item.timeLabel}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {repairDraft.scheduledCount > 0 && (
                  <div className="space-y-1">
                    <div className="font-medium">Xếp mới từ danh sách chờ ({repairDraft.scheduledCount} lớp):</div>
                    <div className="rounded-md border bg-background p-2.5 text-xs space-y-1">
                      {repairDraft.scheduled.map((item) => (
                        <div key={`sc-${item.sectionId}`} className="truncate" title={`${item.classCode || ""} ${item.courseName || ""}`}>
                          <span className="text-muted-foreground tabular-nums">#{item.sectionId}</span>{" "}
                          <strong>{item.classCode || item.courseName}</strong> → {item.timeLabel}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {repairDraft.waitingCount > 0 && (
                  <div className="space-y-1">
                    <div className="font-medium">
                      Chưa xếp được ({repairDraft.waitingCount} lớp
                      {draftWasPlacedWaiting.length > 0 ? `, gồm ${draftWasPlacedWaiting.length} lớp đang có giờ cũ` : ""}):
                    </div>
                    <div className="rounded-md border bg-background p-2.5 text-xs space-y-1">
                      {repairDraft.waiting.map((item) => (
                        <div key={`wt-${item.sectionId}`} className="truncate" title={`${item.classCode || ""} ${item.courseName || ""}`}>
                          <span className="text-muted-foreground tabular-nums">#{item.sectionId}</span>{" "}
                          <strong>{item.classCode || item.courseName}</strong>
                          {item.wasPlaced ? ` [đang ở ${item.oldTimeLabel}]` : ""} · {TIME_SCHEDULE_REASONS[item.reason] || item.reason}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {repairDraft.skippedCount > 0 && (
                  <div className="space-y-1">
                    <div className="font-medium">Bỏ qua / giữ nguyên ({repairDraft.skippedCount} lớp):</div>
                    <div className="rounded-md border bg-background p-2.5 text-xs space-y-1">
                      {repairDraft.skipped.map((item) => (
                        <div key={`sk-${item.sectionId}`} className="truncate" title={`${item.classCode || ""} ${item.courseName || ""}`}>
                          <span className="text-muted-foreground tabular-nums">#{item.sectionId}</span>{" "}
                          <strong>{item.classCode || item.courseName}</strong> · {item.reason}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {repairError && <Notice tone="red">{repairError}</Notice>}
              </>
            )}
          </div>
          <DialogFooter className="border-t bg-background px-6 py-3">
            <Button variant="outline" type="button" disabled={repairing} onClick={handleDiscardRepairDraft}>
              Huỷ bản tạm
            </Button>
            <Button variant="ghost" type="button" disabled={repairing} onClick={() => setRepairDraftOpen(false)}>
              Đóng xem sau
            </Button>
            <Button type="button" disabled={repairing || !canApplyDraft} onClick={handleConfirmRepairDraft}>
              {repairing ? "Đang ghi…" : "Xác nhận ghi vào database"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={assignOpen} onOpenChange={(open) => !assigning && setAssignOpen(open)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Tự động phân công giảng viên?</DialogTitle>
            <DialogDescription>
              Hệ thống tìm giảng viên cho {unassignedCount} lớp còn trống trong toàn bộ dữ liệu, giữ giờ cố định và phân công sẵn người cho lớp sẽ xếp giờ sau. Chỉ sử dụng giảng viên đã được duyệt cho lớp và có giờ rảnh đã xác nhận.
            </DialogDescription>
          </DialogHeader>
          {assignError && <Notice tone="red">{assignError}</Notice>}
          <DialogFooter>
            <Button variant="outline" type="button" disabled={assigning} onClick={() => setAssignOpen(false)}>Hủy</Button>
            <Button type="button" disabled={assigning} onClick={handleAssignAll}>{assigning ? "Đang phân công…" : "Xác nhận"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={scheduleOpen} onOpenChange={(open) => { if (!open) closeSchedule(); }}>
        <DialogContent className="max-h-[90dvh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{testerMode || confirmedJoint ? "Tự động phân công & xếp giờ?" : "Tự động xếp giờ?"}</DialogTitle>
            <DialogDescription>
              {excelPreview
                ? "Chưa ghi dữ liệu. Lưu đề xuất sẽ áp dụng phân công, giờ mới và các thay đổi dưới đây."
                : previewMoves && testerMode
                ? "Tìm lịch cho toàn bộ dữ liệu kiểm thử. Có thể đề xuất đổi giờ nhập từ Excel, giữ nguyên chốt tay và giờ đã khai."
                : testerMode
                ? `Chế độ kiểm thử sẽ xử lý một lượt trên toàn bộ dữ liệu: tự động phân công giảng viên cho ${unassignedCount} lớp còn trống (ưu tiên cùng học phần rồi cùng CTĐT) và tự động xếp bù giờ cho các lớp chưa có giờ (hiện có ${allUnscheduledIds.length} lớp chờ xếp), giữ nguyên giờ đã cố định / đã chốt. Hệ thống tạo lại giờ kiểm thử theo lịch tìm được cho giảng viên liên quan và giữ nguyên giờ đã khai. Kết quả cần được rà soát chuyên môn trước khi sử dụng chính thức.`
                : confirmedJoint
                ? "Phân công và xếp giờ trên toàn bộ dữ liệu, kể cả lớp ngoài bộ lọc. Chỉ dùng giảng viên đã được duyệt cho lớp trống và giờ rảnh đã xác nhận. Giữ nguyên giờ đã chốt, không tạo giờ mô phỏng. Kết quả sẽ được lưu ngay."
                : `Hệ thống sẽ tìm khung giờ trống không xung đột và lưu thẳng vào bảng cho ${visibleUnscheduledIds.length} lớp chưa có giờ đang hiển thị, giữ nguyên toàn bộ giờ đã cố định / đã chốt và chỉ sử dụng giờ rảnh đã xác nhận của giảng viên.`}
            </DialogDescription>
          </DialogHeader>
          {testerMode && !excelPreview && (
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={previewMoves} disabled={scheduling}
                onChange={(event) => setPreviewMoves(event.target.checked)} />
              Xem trước đề xuất đổi giờ Excel nếu còn lớp chưa xếp được
            </label>
          )}
          {previewOptions?.alternative && (
            <fieldset className="space-y-2 text-sm">
              <legend className="font-medium">Chọn phương án đổi giờ Excel</legend>
              {[previewOptions, previewOptions.alternative].map((option, index) => {
                const impact = option.autoSchedule.impact;
                return <label key={option.id} className="flex items-start gap-2 rounded-md border p-2">
                  <input type="radio" name="repair" checked={preferCloser === Boolean(index)}
                    disabled={scheduling} onChange={() => setPreferCloser(Boolean(index))} />
                  <span>{index ? "Gần giờ Excel hơn" : "Ưu tiên chất lượng lịch"}
                    <span className="block text-xs">{option.autoSchedule.rearrangedCount} buổi đổi giờ · {impact.dayChanges} đổi ngày · {impact.late} tới tiết 10 trở đi · {impact.weekends} cuối tuần</span>
                    <span className="block text-xs">Tổng độ lệch trên lưới tuần · {impact.distance} ô tiết</span>
                  </span>
                </label>;
              })}
            </fieldset>
          )}
          {excelPreview && (
            <div className="max-h-64 space-y-2 overflow-auto text-sm">
              <ScheduleSummary summary={excelPreview.autoSchedule.summary} quality={excelPreview.autoSchedule.quality} preview />
              {[...new Map([...(excelPreview.autoSchedule.unresolved || []), ...(excelPreview.autoAssignment?.unresolved || [])].map(x => [x.sectionId, x])).values()].map(item => (
                <div key={item.sectionId}>{item.classCode || item.courseName} · <WaitingReason item={item} /></div>
              ))}
              <p>Xếp được {excelPreview.autoSchedule.scheduledCount}/{excelPreview.autoSchedule.total} lớp chờ.
                {" "}Đổi giờ Excel giúp xếp thêm {excelPreview.autoSchedule.additionalCount || 0} lớp.</p>
              {(excelPreview.autoSchedule.rearranged || []).map((item) => (
                <p key={item.sectionId}>{item.classCode || item.courseName} · {item.oldTimeLabel} → {item.timeLabel}</p>
              ))}
              {(excelPreview.autoAssignment?.assignments || []).map((item) => (
                <p key={item.sectionId}>{item.classCode || item.courseName} · {item.teacherName}{item.needsExpertiseReview && " · cần duyệt chuyên môn"}</p>
              ))}
              {(excelPreview.autoSchedule.scheduled || []).map((item) => (
                <p key={item.sectionId}>{item.classCode || item.courseName} · {item.timeLabel}</p>
              ))}
            </div>
          )}
          {scheduleError && <Notice tone="red">{scheduleError}</Notice>}
          <DialogFooter>
            <Button variant="outline" type="button" disabled={scheduling} onClick={closeSchedule}>Hủy</Button>
            <Button type="button" disabled={scheduling} onClick={handleAutoSchedule}>
              {scheduling ? "Đang xếp lịch…" : excelPreview ? "Lưu đề xuất" : previewMoves ? "Xem trước" : "Xác nhận"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {/* Xuat theo BO LOC dang dung: gui thang danh sach dang hien (`visible`,
          KHONG phai `shown` - `shown` con bi cat theo phan trang, xuat theo no
          la mat lop chi vi dang xem trang 1). */}
      <ExportExcelDialog
        open={exportOpen}
        onOpenChange={setExportOpen}
        sectionIdsDangHien={visible.map((c) => c.sectionId)}
        tongSoLop={classes.length}
      />
      {boChotSection && (
        <Dialog open onOpenChange={(open) => !open && !loading && setBoChotSection(null)}>
          <DialogContent className="manual-edit-glass">
            <DialogHeader>
              <DialogTitle>Bỏ chốt lớp {boChotSection.classCode || `#${boChotSection.sectionId}`}?</DialogTitle>
              <DialogDescription>
                Giờ của lớp đang bị khóa để giữ đúng lịch đã xác nhận. Bỏ chốt sẽ trả giờ về trạng thái
                trước khi chốt; các lớp khác không bị thay đổi.
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button type="button" variant="outline" disabled={loading} onClick={() => setBoChotSection(null)}>
                Hủy
              </Button>
              <Button type="button" disabled={loading} onClick={confirmBoChot}>
                {loading ? "Đang bỏ chốt…" : "Xác nhận bỏ chốt"}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
      {chotSection && (
        <ChotSectionDialog
          open
          section={chotSection}
          onOpenChange={(o) => !o && setChotSection(null)}
        />
      )}
    </div>
  );
}
