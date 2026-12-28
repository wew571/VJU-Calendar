import { useEffect, useMemo, useRef, useState } from "react";
import { CalendarClock, LayoutGrid, Map as MapIcon, Sheet, TriangleAlert, X } from "lucide-react";
import { useAppData } from "../../context/AppDataContext";
import { buildProblemInbox, filterProblemInbox, suggestManualSlots } from "../../adapters/problemInbox";
import { buildScheduleView, scopeLabel, DEFAULT_FILTER } from "../../adapters/scheduleView";
import { moTa as describeScope } from "../../adapters/phamVi";
import { buildSteps } from "../../adapters/buocGiai";
import { STATUS_COLORS, buildLegend } from "../../adapters/colorGrouping";
import LessonGridBoard from "../timetable/LessonGridBoard";
import ProgramSheetBoard from "../timetable/ProgramSheetBoard";
import LessonTable from "../timetable/LessonTable";
import ProblemInbox from "../schedule/ProblemInbox";
import DensityNavigator from "../schedule/DensityNavigator";
import ScheduleComparison from "../schedule/ScheduleComparison";
import SchedulingWorkflowDialog from "../schedule/SchedulingWorkflowDialog";
import ScheduleToolbar, { ScheduleActions } from "../schedule/ScheduleToolbar";
import MoveReasonDialog from "../schedule/MoveReasonDialog";
import RelockMoveDialog from "../schedule/RelockMoveDialog";
import SaveMoveDialog from "../schedule/SaveMoveDialog";
import PendingMoveBanner from "../schedule/PendingMoveBanner";
import { slotRangeLabel } from "../../adapters/crossConflictAnalysis";
import { dungDuLieuXuatLuoi, moTaBoLocDangDung, nhanHocKy } from "../../adapters/xuatLuoi";
import * as scheduler from "../../services/schedulerService";
import SolverProgress from "../SolverProgress";
import { Notice } from "@/components/shared/notice";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { getRoleDefinition } from "../../constants/roles";
import { useTesterMode } from "@/lib/tester-mode";

// MAN TRUNG TAM sau refactor - gop Giai doan 1, Giai doan 2, Tra cuu theo giang
// vien va Check trung lien chuong trinh.
//
// Ca bon von la CUNG MOT luoi tuan voi bo loc khac nhau; cai khac nhau that su
// chi la pham vi du lieu va nut bam. Nay dung la nhu vay: mot luoi, mot thanh
// loc, mot hop thu van de, mot thanh tien trinh giu lai rang buoc GD2-sau-GD1.
//
// File nay giu TRANG THAI va lap ghep; hai manh tach ra rieng vi tu chung duoc:
//   adapters/buocGiai.js       luat 3 buoc cua thanh tien trinh
//   schedule/ScheduleToolbar   thanh loc + cac nut hanh dong
export function boLocTheoPhamVi(phamVi) {
  return {
    programs: [],
    khoas: [],
    teacherId: "",
    onlyTeacherClash: false,
    guest: true,
    resident: true,
    search: "",
    onlyProblems: false,
    chiXemPhamVi: Boolean(phamVi),
  };
}

export function boLocXemDeKhoiPhuc(filter) {
  return { ...DEFAULT_FILTER, ...(filter ?? {}), chiXemPhamVi: false };
}

export function openLessonInManual({ role, lesson, pendingMove, onOpen, issues = null }) {
  if (!getRoleDefinition(role).canManageData) {
    window.alert("Chỉ vai trò Trợ lý khoa mới có quyền mở Dữ liệu học phần.");
    return false;
  }
  if (pendingMove && !window.confirm("Thao tác kéo-thả chưa được lưu và sẽ mất nếu rời lịch. Tiếp tục?")) {
    return false;
  }
  const targets = lesson.hocChung?.members ?? [{ id: lesson.id, classCode: lesson.classCode }];
  const derivedIssues = issues ?? (lesson.problems ?? []).map((p) => ({
    type: p.type,
    label: p.title || p.type,
    detail: p.detail || p.brief || "",
    focusFields:
      p.type === "CLASH" ? ["teacher", "time"]
      : p.type === "SINH_VIEN" ? ["time", "cohort", "program"]
      : p.type === "KHAC_CO_SO" ? ["location", "time"]
      : p.type === "SATURDAY_CONSENT" ? ["time", "notes"]
      : p.type === "MISSING_HOURS" ? ["time", "teacher"]
      : p.type === "UNPLACED" ? ["time", "teacher"]
      : ["time"],
  }));
  onOpen?.(targets.map(({ id, classCode }) => ({
    id,
    classCode,
    action: "section",
    ...(derivedIssues.length ? { issues: derivedIssues } : {}),
  })));
  return true;
}

// GDCT (TC-S2-BS-11): mac dinh khoa vao CTDT duoc phan cong va duoc xep/sua;
// bat "Xem toan truong" thi bo khoa CTDT de XEM moi lop nhung CHI DOC (khong
// keo-tha, khong xep) - sua van chi trong CTDT minh (backend cung chan).
export function phamViGdct({ role, assignedProgram, programExists, xemToanTruong }) {
  const programCuaGdct = role === "gdct" && programExists ? assignedProgram : null;
  const fixedProgram = xemToanTruong ? null : programCuaGdct;
  const canEdit = getRoleDefinition(role).canSchedule &&
    (role !== "gdct" || Boolean(fixedProgram));
  return { programCuaGdct, fixedProgram, canEdit };
}

export default function SchedulePage({ role, assignedProgram, filter, onFilterChange, onPendingMoveChange,
  onOpenManualSections, resumeCheck, onCheckResumed }) {
  const {
    data, guestResult, residentResult, loading, error, solveGuest, solveResident, solveAutomatic,
    phamVi, setPhamVi, plan, showOfficial,
    doMoveLesson, doRelockMoveSection, doClearOverride, doSaveSchedule, doHocChung, doBoHocChung, doHoanTac,
    gd2HetHieuLuc, discardTeacherReplacement,
  } = useAppData();
  const [activeProblem, setActiveProblem] = useState(null);
  // Buoi can cuon toi tren luoi - { id, seq }; xem pickProblem.
  const [scrollTarget, setScrollTarget] = useState(null);
  const [activeCell, setActiveCell] = useState(null);
  const [mode, setMode] = useState("grid");
  // Keo-tha xong CHUA goi API ngay - chi TAM GIU vao pendingMove (thi giac: the
  // hien o vi tri moi qua displayLessons ben duoi), cho toi khi bam "Luu" tren
  // banner roi xac nhan trong SaveMoveDialog thi moi thuc su goi doMoveLesson().
  // { sectionId, lesson, fromSlot, toSlot }
  const [pendingMove, setPendingMove] = useState(null);
  const [appliedMove, setAppliedMove] = useState(false);
  useEffect(() => {
    onPendingMoveChange?.(Boolean(pendingMove));
    if (!pendingMove) return;
    const warn = (event) => {
      event.preventDefault();
      event.returnValue = true;
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
      onPendingMoveChange?.(false);
    };
  }, [pendingMove, onPendingMoveChange]);

  const [saveConfirmOpen, setSaveConfirmOpen] = useState(false);
  // Khi tha vao o dang trung GV/het phong, backend tra 409 kem chi tiet xung
  // dot - luu lai de mo hop thoai xin ly do (xem handleConfirmSave/handleConfirmReason).
  const [moveDialog, setMoveDialog] = useState(null);
  const [relockDialog, setRelockDialog] = useState(null);
  const [relockNotice, setRelockNotice] = useState(null);
  // Toan man hinh = che do "du chu": the co dinh 180px, luoi duoc phep rong hon
  // man hinh va cuon ca 2 chieu. Chi tiet ca hoc CHI hien o day - o che do thuong
  // the van la thanh mau, de cung mot man khong cho ra ngay nay co chu ngay kia
  // khong (be rong cot phu thuoc so lop chong gio cua tung ngay).
  const [fullscreen, setFullscreen] = useState(false);
  // Trong toan man hinh: "sheet" = bang chuong trinh kieu sheet giay (hang
  // ngay/tiet/gio, cot chuong trinh theo khoa - de doc nhu TKB phat hanh);
  // "grid" = luoi the chi tiet nhu truoc (nhin tong quan tuan, keo-tha nhanh).
  // Mac dinh mo vao la sheet - dung cho canh "so lich voi ban giay".
  const [fsView, setFsView] = useState("sheet");
  const [inboxOpen, setInboxOpen] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const [setupOpen, setSetupOpen] = useState(Boolean(resumeCheck));
  const [readinessMode, setReadinessMode] = useState(resumeCheck || "steps");
  useEffect(() => {
    if (resumeCheck) onCheckResumed?.();
  }, [resumeCheck, onCheckResumed]);
  const [autoReplaceTeachers, setAutoReplaceTeachers] = useState(false);
  const [autoRepairImportedConflicts, setAutoRepairImportedConflicts] = useState(false);
  const [strictResidentMerge, setStrictResidentMerge] = useState(false);
  const importedRepairTestMode = useTesterMode();
  const teacherRepair = residentResult?.teacherRepair;
  const automatic = residentResult?.automaticSchedule;
  const previewPending = Boolean(teacherRepair?.pending || automatic?.pending);
  const safeMerge = residentResult?.strictResidentMerge;
  const boLocXemTruocKhiXep = useRef(resumeCheck ? filter : null);
  const programExists = (data?.classes ?? []).some((section) =>
    (section.programParts ?? []).includes(assignedProgram),
  );
  const [xemToanTruong, setXemToanTruong] = useState(false);
  const canManageData = Boolean(getRoleDefinition(role).canManageData);
  const { programCuaGdct, fixedProgram, canEdit } = phamViGdct({
    role, assignedProgram, programExists, xemToanTruong,
  });
  const canAdjust = canEdit && !previewPending && !loading;
  const scheduleScope = fixedProgram
    ? { programs: [fixedProgram], cohorts: [] }
    : phamVi;

  useEffect(() => {
    if (!fullscreen) return;
    // Esc dong lop dang mo tren cung truoc, het lop moi thoat toan man hinh.
    const onKey = (e) => {
      if (e.key !== "Escape") return;
      // Dialog dang mo dong truoc (khong huy pendingMove - banner van con de
      // bam Luu lai), roi moi den cac lop ngan keo, cuoi cung la thoat toan man hinh.
      // Hai dialog gio la Radix Dialog nen chung TU xu ly Esc; nhanh o day chi
      // con de "nuot" phim, khong cho Esc rot xuong lam thoat toan man hinh oan.
      if (moveDialog) setMoveDialog(null);
      else if (relockDialog) setRelockDialog(null);
      else if (saveConfirmOpen) setSaveConfirmOpen(false);
      else if (inboxOpen) setInboxOpen(false);
      else if (navOpen) setNavOpen(false);
      else setFullscreen(false);
    };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [fullscreen, inboxOpen, navOpen, moveDialog, relockDialog, saveConfirmOpen]);

  const f = {
    ...DEFAULT_FILTER,
    ...(filter ?? {}),
    ...(fixedProgram ? { programs: [fixedProgram] } : {}),
  };
  const set = (patch) => onFilterChange({
    ...f,
    ...patch,
    ...(fixedProgram ? { programs: [fixedProgram] } : {}),
  });
  const handlePhamViChange = async (next) => {
    if (programCuaGdct || pendingMove) return;
    if (plan && !(await showOfficial())) return;
    setPhamVi(next);
    set(boLocTheoPhamVi(next));
  };
  const openSetup = (mode) => {
    setReadinessMode(mode);
    boLocXemTruocKhiXep.current = f;
    set(boLocTheoPhamVi(scheduleScope));
    setSetupOpen(true);
  };
  const handleSetupOpenChange = (open) => {
    setSetupOpen(open);
    if (open || !boLocXemTruocKhiXep.current) return;
    onFilterChange(boLocXemTruocKhiXep.current);
    boLocXemTruocKhiXep.current = null;
  };

  // pendingMove nam trong deps: vua tha xong la hop thu + mau tren luoi phai
  // tinh lai NGAY theo vi tri moi, khong doi bam Luu moi biet co dam vao ai khong.
  const inbox = useMemo(
    () => buildProblemInbox(data, guestResult, residentResult, pendingMove),
    [data, guestResult, residentResult, pendingMove],
  );
  const view = useMemo(
    () => buildScheduleView({ data, guestResult, residentResult, inbox, filter: f, phamVi: scheduleScope }),
    [data, guestResult, residentResult, inbox, filter, scheduleScope],
  );
  // Hop thu hien tren man: DA LOC theo dung pham vi dang chon o luoi. `inbox`
  // day du van duoc buildScheduleView dung (to mau buoi co van de) - loc ban do
  // se lam buoi ngoai pham vi mat danh dau khi doi bo loc.
  const inboxHien = useMemo(
    () => filterProblemInbox(inbox, data, f, scheduleScope),
    [inbox, data, f.programs, f.khoas, f.teacherId, f.onlyTeacherClash, f.chiXemPhamVi, scheduleScope],
  );

  const legendLessons = mode === "grid" ? view.gridLessons : view.lessons;
  const legend = useMemo(() => buildLegend(legendLessons, f.colorBy), [legendLessons, f.colorBy]);

  // XUAT LUOI ra Excel. Gui thang cai `view` dang render (da loc, da chia cot,
  // da to mau) nen file ra khop DUNG man hinh - xem adapters/xuatLuoi.js.
  //
  // Ten hoc ky boc tu chinh file da nap - khong bat giao vu go lai mot thu he
  // thong da biet (xem nhanHocKy: importedFrom con kem ca ten sheet, dung thang
  // se ra mot ten file dai vo nghia).
  const handleXuatLuoi = async () => {
    try {
      const exportView = mode === "grid"
        ? { ...view, lessons: view.gridLessons, filter: { ...view.filter, search: "" } }
        : view;
      await scheduler.exportLuoi(dungDuLieuXuatLuoi({
        view: exportView,
        label: nhanHocKy(data),
        moTaBoLoc: moTaBoLocDangDung(exportView, data, scheduleScope),
      }));
    } catch (e) {
      window.alert(`Xuất lưới thất bại: ${e.message}`);
    }
  };

  // Phu 1 lop hien thi len tren view.lessons: buoi dang pendingMove (chua luu)
  // hien o VI TRI MOI ngay lap tuc, du chua goi API - nguoi dung phai thay ro
  // "keo xong se ra sao" truoc khi bam Luu, khong the chi bam nut ma khong thay
  // gi doi tren luoi.
  const displayLessons = useMemo(() => {
    const source = mode === "grid" ? view.gridLessons : view.lessons;
    if (!pendingMove) return source;
    return source.map((l) =>
      l.id === pendingMove.sectionId
        ? { ...l, day: pendingMove.toDay, period: pendingMove.toPeriod, slot: pendingMove.toSlot, pendingSave: true }
        : l,
    );
  }, [mode, view.gridLessons, view.lessons, pendingMove]);

  // LUOI DAY: mot ngay chong tu ~12 buoi tro len thi thanh mau mong duoi 10px,
  // khong con cho cho chu - chi con xem "hinh dang tuan". Hien mot dong goi y
  // cach thu hep (bo loc "Xem", re chuot/Tab de doc tung thanh, che do "Bang")
  // thay vi de nguoi dung tu phat hien bo loc sau bao lan cuon.
  const luoiDay = useMemo(() => {
    const byDay = new Map();
    for (const l of view.gridLessons) {
      if (l.day == null) continue;
      byDay.set(l.day, (byDay.get(l.day) ?? 0) + 1);
    }
    return Math.max(0, ...byDay.values()) >= 12;
  }, [view.gridLessons]);

  const fromLabel = pendingMove
    ? (pendingMove.fromSlot == null
      ? "Chưa xếp giờ"
      : slotRangeLabel(pendingMove.fromSlot, pendingMove.lesson.duration || 1, view.slotsPerDay))
    : "";
  const toLabel = pendingMove
    ? slotRangeLabel(pendingMove.toSlot, pendingMove.lesson.duration || 1, view.slotsPerDay)
    : "";

  // Phai o TREN nhanh thoat "chua co du lieu" ben duoi - hook chay co dieu kien
  // la vi pham rules of hooks.
  // Ca hai nut deu bam kem PHAM VI dang chon - lan bam nay chi duoc dong toi lop
  // cua chuong trinh do (xem adapters/phamVi.js va webapp/domain/pham_vi.py).
  const steps = useMemo(
    () => buildSteps({
      data, guestResult, residentResult, gd2HetHieuLuc, phamVi: scheduleScope,
      // Bo nuoc keo-tha DANG CHO LUU truoc khi giai: banner con lai se moi giao
      // vu "Luu" mot nuoc di tinh tren vi tri CU, trong khi luoi da la ket qua
      // moi - bam Luu la ghi de len ket qua vua xep.
      solveGuest: () => { setPendingMove(null); return solveGuest(scheduleScope); },
      solveResident: () => {
        setPendingMove(null);
        if (strictResidentMerge) return solveResident(scheduleScope, autoReplaceTeachers, autoRepairImportedConflicts, importedRepairTestMode, true);
        if (autoRepairImportedConflicts) return solveResident(scheduleScope, autoReplaceTeachers, true, importedRepairTestMode);
        return autoReplaceTeachers ? solveResident(scheduleScope, true) : solveResident(scheduleScope);
      },
    }),
    [data, guestResult, residentResult, gd2HetHieuLuc, scheduleScope, solveGuest, solveResident, autoReplaceTeachers, autoRepairImportedConflicts, importedRepairTestMode, strictResidentMerge],
  );
  const completedSteps = steps.filter((step) => step.state === "done").length;
  const setupWarning = steps.some((step) => step.hint || ["blocked", "partial", "error"].includes(step.state));

  if (!data) {
    if (role === "viewer") return <Notice tone="slate">Chưa có lịch được công bố.</Notice>;
    return (
      <Notice tone="slate">
        {canManageData
          ? 'Chưa có dữ liệu — sang "Dữ liệu học phần" để nhập từ Excel hoặc thêm lớp trước.'
          : 'Chưa có dữ liệu — liên hệ Trợ lý khoa nhập dữ liệu học phần trước.'}
      </Notice>
    );
  }
  if (role === "gdct" && !programCuaGdct) {
    return (
      <Notice tone="amber">
        CTĐT đã chọn không có trong dữ liệu hiện tại. Hãy đổi hồ sơ GĐCT và chọn CTĐT đang có dữ liệu.
      </Notice>
    );
  }

  // Buoi duoc lam noi: uu tien vu dang chon trong hop thu, sau do la o gio dang
  // chon tren bang mat do.
  const highlighted = new Set(
    activeProblem
      ? activeProblem.sectionIds
      : activeCell
      ? view.idsAt[activeCell.day]?.[activeCell.period] ?? []
      : mode === "grid" && f.search.trim() && view.searchMatchIds.size > 0
      ? view.searchMatchIds
      : [],
  );

  const pickProblem = (item) => {
    setActiveProblem(item);
    setActiveCell(null);
    if (!item) return;
    // Vu dan duong cho khung nhin: mo rong pham vi de chac chan thay duoc buoi
    // lien quan, thay vi de nguoi dung tu doi bo loc. Phai go CA scope va hai o
    // tich loai GV - chi go onlyProblems/search nhu truoc thi buoi nam ngoai
    // chuong trinh dang loc van bi an, va cuon toi mot the khong ton tai.
    set({
      onlyProblems: false,
      onlyTeacherClash: false,
      teacherId: "",
      search: "",
      programs: [],
      khoas: [],
      guest: true,
      resident: true,
    });

    // ...roi CUON THANG toi buoi do. To sang thoi la chua du: luoi rong hon man
    // hinh ca hai chieu (15 chuong trinh x 7 ngay x 12 tiet), the duoc to sang
    // hoan toan co the dang nam ngoai khung nhin va nguoi dung van phai tu tim.
    //
    // Chon buoi DAU TIEN cua vu ma thuc su co mat tren luoi: vu "trung giang
    // vien" co 2 buoi (mot bi bo lai, mot da xep) va buoi bi bo lai khong co o
    // nao de cuon toi.
    const tren = new Set(view.gridLessons.map((l) => l.id));
    const dich = (item.sectionIds || []).find((id) => tren.has(id));
    if (dich != null) setScrollTarget((truoc) => ({ id: dich, seq: (truoc?.seq ?? 0) + 1 }));
  };

  // ===== Luong keo-tha 3 buoc: tha (tam giu) -> bam Luu -> xac nhan -> goi API =====

  const handleOpenManual = (lesson) =>
    openLessonInManual({ role, lesson, pendingMove, onOpen: onOpenManualSections });

  const handleEditSectionById = (sectionId, classCode) =>
    handleOpenManual({ id: sectionId, classCode });

  // 1. Tha 1 buoi vao 1 o - CHUA goi API, chi tam giu de banner + hien vi tri moi
  // ngay tren luoi (qua displayLessons). "Luu" o day CHi luu ban ghi TAM, khong
  // phai luu vao backend.
  const handleDropLesson = (sectionId, toSlot) => {
    const lesson = (view.allPlacedLessons ?? view.gridLessons).find((l) => l.id === sectionId)
      ?? (inbox?.unplacedReport?.items ?? []).find((u) => u.id === sectionId);
    if (!lesson || lesson.slot === toSlot) return; // tha lai dung cho cu - bo qua
    setPendingMove({
      sectionId,
      lesson: { ...lesson, duration: lesson.duration || 2 },
      fromSlot: lesson.slot ?? null,
      toSlot, toDay: Math.floor(toSlot / view.slotsPerDay), toPeriod: toSlot % view.slotsPerDay,
    });
  };

  // 2. Bam "Luu" tren banner -> mo hop thoai xac nhan (chua goi API).
  const openSaveConfirm = () => setSaveConfirmOpen(true);

  // 3. Xac nhan trong hop thoai -> THUC SU goi API lan dau, KHONG kem ly do.
  // Sach (khong xung dot) thi xong luon; 409 thi chuyen sang hop thoai xin ly do
  // (buoc 4), pendingMove van giu nguyen de con "Luu" lai duoc.
  const handleConfirmSave = async () => {
    setSaveConfirmOpen(false);
    try {
      await doMoveLesson(pendingMove.sectionId, pendingMove.toSlot);
      setPendingMove(null);
      setAppliedMove(true);
    } catch (err) {
      if (err.status === 409 && err.body?.conflict && !err.body.locked) {
        setMoveDialog({ sectionId: pendingMove.sectionId, slot: pendingMove.toSlot, conflict: err.body?.conflict });
      }
    }
  };

  // 4. Xac nhan trong hop thoai xin ly do (chi toi khi co xung dot) -> goi API
  // lan 2 kem ly do.
  const handleConfirmReason = async (reason) => {
    try {
      await doMoveLesson(moveDialog.sectionId, moveDialog.slot, reason);
      setMoveDialog(null);
      setPendingMove(null);
      setAppliedMove(true);
    } catch {
      // doMoveLesson da tu ghi Nhat ky + error state - dong hop thoai, banner
      // pendingMove giu nguyen de nguoi dung bam Luu thu lai.
      setMoveDialog(null);
    }
  };

  const cancelPendingMove = () => {
    setPendingMove(null);
    setSaveConfirmOpen(false);
    setMoveDialog(null);
  };

  const findGroupLocks = (sectionId) => {
    const classes = data?.classes ?? [];
    const byId = new Map(classes.map((c) => [c.sectionId, c]));
    const sec = byId.get(sectionId);
    if (!sec) return { locked: [], manualLocked: [] };
    const peerIds = [sectionId, ...(sec.hocChungWith ?? [])];
    const locked = [];
    for (const sid of peerIds) {
      const c = byId.get(sid);
      if (c?.sectionChot) {
        locked.push({
          sectionId: sid,
          classCode: c.classCode || `#${sid}`,
          courseName: c.courseName || "",
          by: c.sectionChot.by || "Giáo vụ",
          at: c.sectionChot.at || "",
          note: c.sectionChot.note || "",
          tuFile: Boolean(c.sectionChot.tuFile),
        });
      }
    }
    return {
      locked,
      manualLocked: locked.filter((item) => !item.tuFile),
    };
  };

  const buildRelockDialogPayload = (sectionId, slot, lockedSections) => {
    const lesson = (view.allPlacedLessons ?? view.gridLessons).find((l) => l.id === sectionId);
    const sec = (data?.classes ?? []).find((c) => c.sectionId === sectionId);
    const duration = lesson?.duration || sec?.duration || 2;
    const fromSlot = lesson?.slot ?? sec?.originalSlot ?? null;
    return {
      sectionId,
      slot,
      classCode: lesson?.classCode || sec?.classCode || `#${sectionId}`,
      courseName: lesson?.courseName || sec?.courseName || "",
      fromLabel: fromSlot != null ? slotRangeLabel(fromSlot, duration, view.slotsPerDay) : "Chưa xếp",
      toLabel: slotRangeLabel(slot, duration, view.slotsPerDay),
      lockedSections,
    };
  };

  const handleQuickPlace = async (sectionId, slot) => {
    setRelockNotice(null);
    const { locked, manualLocked } = findGroupLocks(sectionId);
    if (!canManageData || locked.length === 0 || !doRelockMoveSection) {
      return doMoveLesson(sectionId, slot);
    }
    if (manualLocked.length > 0) {
      setRelockDialog(buildRelockDialogPayload(sectionId, slot, manualLocked));
      return;
    }
    try {
      const res = await doRelockMoveSection(sectionId, slot);
      const info = buildRelockDialogPayload(sectionId, slot, locked);
      setRelockNotice(`Đã tự bỏ chốt, dời ${res?.classCode || info.classCode} sang ${info.toLabel} và khóa chốt lại.`);
    } catch (err) {
      if (err.status === 409 && err.body?.needsManualLockConfirm) {
        setRelockDialog(buildRelockDialogPayload(sectionId, slot, err.body.lockedSections ?? locked));
        return;
      }
      throw err;
    }
  };

  const handleConfirmRelockMove = async () => {
    if (!relockDialog) return;
    const target = relockDialog;
    setRelockDialog(null);
    try {
      const res = await doRelockMoveSection(target.sectionId, target.slot, { confirmManualLock: true });
      setRelockNotice(`Đã bỏ chốt, dời ${res?.classCode || target.classCode} sang ${target.toLabel} và khóa chốt lại.`);
    } catch {
      // doRelockMoveSection da ghi thong bao loi & Nhat ky.
    }
  };
  const densityBlock = (
    <>
      <DensityNavigator
        view={view}
        activeCell={activeCell}
        onPickCell={(cell) => {
          setActiveCell(cell);
          setActiveProblem(null);
        }}
      />
    </>
  );

  const inboxBlock = (
    <ProblemInbox
      inbox={inboxHien}
      comparison={view.comparison}
      activeId={activeProblem?.id ?? null}
      onPick={pickProblem}
      onClear={() => setActiveProblem(null)}
      // Tab "Chua xep duoc": bam 1 khung gio con trong la GHIM luon buoi vao do -
      // dung lai chinh doMoveLesson() ma keo-tha tren luoi dang dung, khong viet
      // duong rieng. Khong kem reason: cac khung goi y da duoc loc chi con o
      // KHONG bi trung GV/het phong (xem unplacedAnalysis.js), nen thuong di
      // thang, 409 (hiem, vd 2 giao vu bam gan nhau) se hien qua thong bao loi
      // ngay trong tab.
      onPlace={canAdjust && !pendingMove ? handleQuickPlace : undefined}
      onEditSection={canManageData ? handleEditSectionById : undefined}
      suggestSlots={canAdjust ? (sid, opts) => suggestManualSlots(sid, data, view.allPlacedLessons ?? view.gridLessons, opts ?? { limit: 8 }) : undefined}
      // "Danh dau hoc chung": chi Tro ly khoa (manage_data) moi duoc tao/xoa
      // nhom hoc chung o backend - khong hien cho GDCT de tranh 403.
      onHocChung={canManageData && !previewPending && !pendingMove ? (sectionIds) => doHocChung(sectionIds) : undefined}
    />
  );

  return (
    <div
      className={cn(
        fullscreen
          // Nen phai DAC. Dung bg-muted/40 nhu nen canvas cua AppLayout thi lop
          // phu trong suot 40%, page header + bang canh bao ben duoi xuyen qua
          // va de chong len hang chu giai.
          ? "bg-background fixed inset-0 z-200 flex flex-col gap-2 overflow-hidden p-3"
          : "space-y-3",
        "schedule-workspace",
      )}
    >
      {plan && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border bg-muted px-3 py-2 text-sm">
          <strong>Bản nháp · {plan.name}</strong>
          <span>Nền {plan.baseRevision} · phiên bản {plan.version} · Đã lưu trong Bản đã lưu</span>
          <button type="button" className="ml-auto underline" disabled={loading || Boolean(pendingMove)}
            onClick={async () => { if (await showOfficial()) setAppliedMove(false); }}>
            Về lịch chính thức
          </button>
        </div>
      )}
      {/* Toan man hinh la ban lam viec: bo thanh tien trinh de nhuong cho luoi. */}
      <div className="flex min-w-0 flex-col gap-2.5 lg:flex-row lg:items-stretch">
        <div className="glass-panel flex min-w-0 flex-1 flex-col justify-center gap-2 rounded-xl border px-3.5 py-2.5">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="text-muted-foreground text-[11px] font-semibold tracking-wide uppercase">Đang xem</span>
            <strong className="text-foreground text-base">{scopeLabel(view, data)}</strong>
            <span className="text-muted-foreground text-sm tabular-nums">
              {displayLessons.length}/{view.totalLessons} buổi
              {view.waitingRows.length > 0 && ` · ${view.waitingRows.length} lớp chờ xếp`}
            </span>
            {canEdit && (
              <span className="text-muted-foreground text-xs">
                Xếp cho {describeScope(scheduleScope)} · {canManageData
                  ? automatic?.pending ? "Lưu trong phạm vi đã xếp" : "Lưu toàn bộ lịch đang xếp"
                  : "Trợ lý khoa lưu lịch chính thức"}
              </span>
            )}
            {/* Bam vao badge = bat/tat bo loc "Chi buoi co van de" - duong tat
                nhanh nhat tu "co 51 buoi can chu y" toi luoi chi con dung 51
                thanh do, thay vi phai mo "Bo loc them" de tim o tick. */}
            {view.problemCount > 0 && (
              <button
                type="button"
                onClick={() => set({ onlyProblems: !f.onlyProblems })}
                aria-pressed={f.onlyProblems}
                title={
                  f.onlyProblems
                    ? "Đang chỉ hiện các buổi có vấn đề — bấm để hiện lại toàn bộ"
                    : "Bấm để lọc lưới chỉ còn các buổi có vấn đề"
                }
                className={cn(
                  "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium transition-colors",
                  f.onlyProblems
                    ? "bg-red-500/25 text-red-700 ring-1 ring-red-500/60"
                    : "bg-red-500/10 text-red-700 hover:bg-red-500/20",
                )}
              >
                <TriangleAlert className="size-3.5" aria-hidden="true" />
                {view.problemCount} lớp có vấn đề
              </button>
            )}
            {/* Toan man hinh co HAI cach nhin: "Bang chuong trinh" (sheet giay,
                hang tiet x cot chuong trinh) va "Luoi buoi" (the 180px). */}
            {fullscreen && mode === "grid" && (
              <div className="glass-segmented ml-auto inline-flex h-8 items-center rounded-lg border p-0.75">
                {[
                  { key: "sheet", label: "Bảng chương trình", icon: Sheet },
                  { key: "grid", label: "Lưới buổi", icon: LayoutGrid },
                ].map((m) => (
                  <button
                    key={m.key}
                    type="button"
                    onClick={() => setFsView(m.key)}
                    aria-pressed={fsView === m.key}
                    className={cn(
                      "inline-flex h-full items-center gap-1.5 rounded-md px-2.5 text-xs font-medium transition-colors",
                      fsView === m.key
                        ? "glass-segmented-active text-foreground"
                        : "text-muted-foreground hover:text-foreground",
                    )}
                  >
                    <m.icon className="size-3.5" aria-hidden="true" />
                    {m.label}
                  </button>
                ))}
              </div>
            )}
          </div>
          {mode === "grid" && view.totalLessons > 0 && (f.colorBy === "status" ? (
            <div className="text-muted-foreground flex flex-wrap gap-x-3.5 gap-y-1 text-[11.5px]">
              {Object.entries(STATUS_COLORS).map(([k, c]) => (
                <span key={k} className="inline-flex items-center gap-1.5">
                  <span
                    className="size-2.5 rounded-sm"
                    style={{ background: c.border }}
                    aria-hidden="true"
                  />
                  {k}
                </span>
              ))}
            </div>
          ) : (
            // Ba lop mau con lai (Chuong trinh/Loai GV/Khoa) dung getColor()
            // hash theo ten nhom - khong co chu giai thi mau vo nghia. Cap 8
            // nhom, phan du gap vao "+n khac" (khong ve o).
            legend?.length > 0 && (
              <div className="text-muted-foreground flex flex-wrap gap-x-3.5 gap-y-1 text-[11.5px]">
                {legend.map((it) => (
                  <span key={it.key} className="inline-flex items-center gap-1.5">
                    {it.color && (
                      <span
                        className="size-2.5 rounded-sm"
                        style={{ background: it.color.border }}
                        aria-hidden="true"
                      />
                    )}
                    {it.key}
                  </span>
                ))}
              </div>
            )
          ))}
        </div>
        <ScheduleActions
          data={data}
          view={view}
          canEdit={canEdit}
          pendingMove={pendingMove}
          canSaveSchedule={canManageData}
          loading={loading}
          guestResult={guestResult}
          residentResult={residentResult}
          mode={mode}
          onModeChange={setMode}
          fullscreen={fullscreen}
          onFullscreenChange={setFullscreen}
          onSaveSchedule={() => doSaveSchedule().then(() => setAppliedMove(false)).catch(() => {})}
          onHoanTac={() => plan ? showOfficial() : doHoanTac().then(() => setAppliedMove(false)).catch(() => {})}
          onXuatLuoi={handleXuatLuoi}
          replacementPending={previewPending}
          saveBlocked={Boolean(plan?.stale || (automatic?.pending && !automatic.canSave))}
        />
      </div>

      {programCuaGdct && (
        <Notice tone="slate">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>
              {xemToanTruong ? (
                <>Đang xem <strong>toàn trường</strong> ở chế độ chỉ đọc. Chỉ sửa được lịch CTĐT <strong>{programCuaGdct}</strong>.</>
              ) : (
                <>Hồ sơ GĐCT chỉ xem và xếp CTĐT <strong>{programCuaGdct}</strong>. Các CTĐT khác không nằm trong phạm vi thao tác.</>
              )}
            </span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-pressed={xemToanTruong}
              onClick={() => {
                setPendingMove(null);
                const next = !xemToanTruong;
                setXemToanTruong(next);
                onFilterChange({
                  ...DEFAULT_FILTER,
                  ...(filter ?? {}),
                  programs: next ? [] : (programCuaGdct ? [programCuaGdct] : []),
                  khoas: [],
                  chiXemPhamVi: false,
                });
              }}
            >
              {xemToanTruong ? `Về CTĐT ${programCuaGdct}` : "Xem toàn trường (chỉ đọc)"}
            </Button>
          </div>
        </Notice>
      )}
      <ScheduleToolbar
        f={f}
        set={set}
        view={view}
        mode={mode}
        phamVi={scheduleScope}
        lockedProgram={fixedProgram}
      />

      {/* "Xep cho ai" doc TRUOC "bam gi" trong popup; bo loc tren toolbar chi
          quyet dinh lich dang xem, khong thay doi pham vi solver. */}
      {!fullscreen && canEdit && (
        <section className="flex flex-wrap items-start gap-2">
          <button
            type="button"
            disabled={loading || Boolean(pendingMove)}
            onClick={() => openSetup("automatic")}
            className={cn(
              "glass-panel flex min-w-0 flex-1 items-center gap-3 rounded-xl border border-red-500/60 bg-red-500/10 px-3.5 py-2.5 text-left transition-colors hover:bg-red-500/20 disabled:opacity-60",
            )}
          >
            <CalendarClock className="size-5 shrink-0 text-red-600 dark:text-red-400" aria-hidden="true" />
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold text-red-700 dark:text-red-300">Xếp lịch tự động</span>
              <span className="text-muted-foreground block text-xs">
                Xếp cả thỉnh giảng và cơ hữu · Ưu tiên giờ Excel
              </span>
            </span>
          </button>
          <Button type="button" variant="outline" aria-haspopup="dialog" onClick={() => openSetup("steps")} disabled={loading || Boolean(pendingMove) || Boolean(automatic?.pending)}
            title={`${completedSteps}/${steps.length} bước hoàn tất`}>
            {setupWarning && <TriangleAlert className="size-3.5 text-amber-700" aria-hidden="true" />}
            Xếp từng bước
          </Button>
        </section>
      )}

      <SchedulingWorkflowDialog
        readinessMode={readinessMode}
        previewPending={previewPending}
        onFix={canManageData && onOpenManualSections ? (issue) => {
          handleSetupOpenChange(false);
          onOpenManualSections([{ ...issue, id: issue.sectionId }], readinessMode);
        } : undefined}
        onRunAutomatic={() => solveAutomatic(scheduleScope, importedRepairTestMode)
          .then(() => handleSetupOpenChange(false)).catch(() => {})}
        open={setupOpen}
        onOpenChange={handleSetupOpenChange}
        data={data}
        phamVi={scheduleScope}
        onPhamViChange={handlePhamViChange}
        lockedProgram={fixedProgram}
        ketQuaPhamVi={residentResult?.phamVi ?? guestResult?.phamVi ?? null}
        steps={steps}
        canEdit={canEdit}
        loading={loading}
        error={error}
        problemInbox={inboxBlock}
        comparison={view.comparison}
        canManageData={canManageData}
        autoReplaceTeachers={autoReplaceTeachers}
        onAutoReplaceTeachersChange={setAutoReplaceTeachers}
        autoRepairImportedConflicts={autoRepairImportedConflicts}
        onAutoRepairImportedConflictsChange={setAutoRepairImportedConflicts}
        importedRepairTestMode={importedRepairTestMode}
        strictResidentMerge={strictResidentMerge}
        onStrictResidentMergeChange={setStrictResidentMerge}
      />

      {!fullscreen && !setupOpen && !pendingMove &&
        <ScheduleComparison report={view.comparison} data={data} canManageData={canManageData} />}
      {automatic && (
        <Notice tone={automatic.canSave ? "slate" : "amber"} className="items-start rounded-xl">
          <div className="w-full space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <strong className="text-sm">Giữ {automatic.excelKept}/{automatic.excelTotal} giờ Excel</strong>
              {automatic.keptExternalCount > 0 && (
                <span className="text-muted-foreground text-xs">
                  Giữ cố định {automatic.keptExternalCount} lớp đơn vị khác điều phối
                </span>
              )}
            </div>
            {!view.comparison && <div className="text-xs">Xung đột trước → sau: giảng viên {automatic.beforeConflicts.teachers} → {automatic.conflicts.teachers} · sinh viên {automatic.beforeConflicts.students} → {automatic.conflicts.students} · tiết vượt số phòng {automatic.beforeConflicts.rooms} → {automatic.conflicts.rooms} · giảng viên khác cơ sở trong ngày {automatic.beforeConflicts.campuses} → {automatic.conflicts.campuses}</div>}
            {!view.comparison && Object.values(automatic.outsideConflicts).some(Boolean) && (
              <div className="text-xs">Lịch ngoài phạm vi còn {automatic.outsideConflicts.students} cặp trùng sinh viên, {automatic.outsideConflicts.teachers} cặp trùng giảng viên, {automatic.outsideConflicts.rooms} tiết vượt số phòng và {automatic.outsideConflicts.campuses} ngày dạy khác cơ sở.</div>
            )}
            {(automatic.waiting.length > 0 || Object.values(automatic.conflicts ?? {}).some(Boolean)) && (
              <Button type="button" variant="outline" size="sm" onClick={() => {
                setMode("table");
                set({ onlyProblems: true, onlyTeacherClash: false, teacherId: "", search: "",
                  programs: [], khoas: [], guest: true, resident: true, chiXemPhamVi: false });
              }}>Xem bảng vấn đề</Button>
            )}
            {automatic.waiting.length > 0 && (
              <details open className="schedule-glass-inset overflow-hidden rounded-lg border border-border/70">
                <summary className="hover:bg-muted/40 cursor-pointer px-3 py-2 text-xs font-medium">
                  {automatic.waiting.length} lớp chờ xếp — nguyên nhân & cách sửa
                </summary>
                <ul className="max-h-56 divide-y divide-border/60 overflow-auto border-t border-border/60">
                  {automatic.waiting.map((item) => (
                    <li key={item.sectionId} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs">
                      <div className="min-w-0 flex-1 space-y-0.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <strong className="font-semibold">{item.classCode || item.courseName || `#${item.sectionId}`}</strong>
                          <span className="inline-flex items-center rounded-md bg-amber-500/15 px-1.5 py-0.5 text-[11px] font-medium text-amber-700 dark:text-amber-300">
                            {{
                              MISSING_TEACHER: "Chưa phân công GV",
                              NO_CONFIRMED_WINDOW: "Thiếu giờ rảnh đã khai",
                              NO_VALID_WINDOW: "Giờ rảnh không đủ",
                              SHARED_SESSION: "Lỗi nhóm học chung",
                              INVALID_MANUAL_TIME: "Giờ chốt tay sai",
                              CONSTRAINTS: "Bị cản bởi lịch khác",
                            }[item.reason]}
                          </span>
                        </div>
                        {item.detail && <div className="text-foreground/85">{item.detail}</div>}
                        {item.fix && <div className="text-muted-foreground">Cách sửa: {item.fix}</div>}
                      </div>
                      {canManageData && onOpenManualSections && (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => onOpenManualSections([{
                            id: item.sectionId,
                            classCode: item.classCode,
                            action: "section",
                            issues: [{
                              type: item.reason,
                              label: "Lớp chờ xếp",
                              detail: item.detail,
                              fix: item.fix,
                              focusFields: item.focusFields || ["time", "teacher"],
                            }],
                          }])}
                        >
                          Sửa lớp
                        </Button>
                      )}
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {automatic.unassigned.length > 0 && <div className="text-xs">{automatic.unassigned.length} lớp đã có giờ Excel nhưng chưa phân công giảng viên thực tế.</div>}
            {automatic.splitGroups.length > 0 && <div className="text-xs">{automatic.splitGroups.length} nhóm học chung có giờ đã chốt khác nhau.</div>}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5 text-xs">
              <span>
                {automatic.testerMode
                  ? (automatic.usedFallbackWindows
                    ? "Đang bật Chế độ kiểm thử (dùng khung giờ chuẩn T2–T6 cho GV chưa khai giờ rảnh) nên kết quả chỉ để xem."
                    : "Đang bật Chế độ kiểm thử (dùng giờ rảnh tự khai) nên kết quả chỉ để xem — tắt Chế độ kiểm thử nếu muốn lưu chính thức.")
                  : automatic.canSave ? (canManageData ? "Đã xếp đủ lớp trong phạm vi. Có thể lưu thời khóa biểu." : "Đã xếp đủ lớp. Liên hệ Trợ lý khoa để lưu lịch chính thức.")
                    : "Bản xem trước. Hủy đề xuất để bổ sung dữ liệu hoặc xử lý các lớp chờ xếp / giờ đang trùng."}
              </span>
              {canEdit && <Button type="button" variant="outline" size="sm" disabled={loading} onClick={() => discardTeacherReplacement().catch(() => {})}>Hủy đề xuất</Button>}
            </div>
          </div>
        </Notice>
      )}

      {safeMerge && <Notice tone={safeMerge.waitingCount ? "amber" : "slate"}>
        <strong>Ghép thêm {safeMerge.addedCount} lớp cơ hữu · Giữ {safeMerge.keptResidentCount} lớp có giờ · {safeMerge.waitingCount} lớp chờ xếp</strong>
      </Notice>}

      {teacherRepair && (
        <Notice tone={teacherRepair.pending ? "amber" : "slate"}>
          <div className="space-y-2">
            <strong>{teacherRepair.importedRepairEnabled ? "Tự động xử lý xung đột" : "Tự động thay giảng viên"}: {teacherRepair.beforePlaced} → {teacherRepair.afterPlaced} lớp có lịch</strong>
            <div>{teacherRepair.replacementCount} lớp đổi giảng viên · {teacherRepair.movedCount} lớp đổi giờ{teacherRepair.beforeTeacherConflicts != null && ` · ${teacherRepair.beforeTeacherConflicts} → ${teacherRepair.afterTeacherConflicts} xung đột giảng viên`}</div>
            {teacherRepair.importedRepairEnabled && <div>{teacherRepair.importedMovedCount ?? 0} lớp nhập từ Excel đổi giờ · {teacherRepair.importedResolvedConflicts ?? 0} xung đột lịch nhập được xử lý{teacherRepair.importedRepairTestMode ? " (kiểm thử)" : ""}</div>}
            {teacherRepair.pending ? (
              <>
                <div className="max-h-32 overflow-y-auto text-sm">
                  {teacherRepair.changes.map((item) => <div key={item.sectionId}>{item.courseName}: {item.fromTeacherName} → {item.toTeacherName} · {item.fromSlot == null ? "Chưa xếp → " : item.fromSlot !== item.toSlot ? `${slotRangeLabel(item.fromSlot, item.duration, view.slotsPerDay)} → ` : "Giữ giờ "}{slotRangeLabel(item.toSlot, item.duration, view.slotsPerDay)}{item.importedRepair ? " · sửa lịch nhập Excel" : item.restoredImported ? " · khôi phục giờ đã có" : ""}</div>)}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <span>{canManageData ? "Lưu thời khóa biểu để xác nhận thay đổi." : "Liên hệ Trợ lý khoa để lưu lịch chính thức."} Hủy đề xuất nếu muốn tiếp tục chỉnh sửa.</span>
                  {canEdit && <button type="button" disabled={loading} className="rounded border px-2 py-1" onClick={() => discardTeacherReplacement?.().catch(() => {})}>Hủy đề xuất</button>}
                </div>
              </>
            ) : <div>{teacherRepair.status === "NO_APPROVED_CANDIDATES" ? "Không có ứng viên đã duyệt và khai giờ rảnh phù hợp." : teacherRepair.status === "NO_REPAIR_NEEDED" ? "Không có lớp chưa chốt cần xử lý trong phạm vi này." : teacherRepair.status === "ERROR" ? "Lượt tối ưu thay thế gặp lỗi. Lịch cơ sở vẫn được giữ." : "Không tìm được phương án cải thiện; giữ lịch hiện tại."}</div>}
          </div>
        </Notice>
      )}

      {error && (
        <Notice tone="red" icon={TriangleAlert}>
          {error}
        </Notice>
      )}

      {relockNotice && (
        <Notice
          tone="emerald"
          action={
            <Button type="button" variant="ghost" size="sm" onClick={() => setRelockNotice(null)}>
              Đóng
            </Button>
          }
        >
          {relockNotice}
        </Notice>
      )}

      {appliedMove && !pendingMove && !previewPending && (
        <Notice tone="slate">
          Đã cập nhật bản nháp dùng chung. {canManageData
            ? "Bấm “Lưu thời khoá biểu” để ghi chính thức."
            : "Liên hệ Trợ lý khoa để lưu lịch chính thức."}
        </Notice>
      )}
      <PendingMoveBanner
        loading={loading}
        pending={pendingMove}
        fromLabel={fromLabel}
        toLabel={toLabel}
        onSave={openSaveConfirm}
        onCancel={cancelPendingMove}
      />

      {loading && <SolverProgress label="Đang giải" />}

      <div
        className={cn(
          "grid items-start gap-3",
          fullscreen ? "min-h-0 flex-1 grid-cols-1" : "grid-cols-1",
        )}
      >
        <div
          className={cn(
            "flex min-w-0 flex-col gap-2.5",
            fullscreen && "h-full min-h-0",
          )}
        >
          {view.totalLessons === 0 && !view.waitingRows.length ? (
            <Notice tone="slate">
              {canEdit
                ? <>Chưa có lịch nào — mở "Xếp lịch" và chạy bước 2.</>
                : "Chưa có lịch nào để xem."}
            </Notice>
          ) : mode === "grid" ? (
            <>
              {f.search.trim() && view.searchMatchIds.size === 0 && (
                <Notice tone="slate">Không có buổi nào khớp từ khóa; lưới được làm mờ để bạn tiếp tục đối chiếu.</Notice>
              )}
              {luoiDay && !fullscreen && (
                <p className="text-muted-foreground text-xs">
                  Lưới đang rất dày — lọc theo GV/CTĐT/Khoá ở thanh trên, rê chuột hoặc Tab tới từng thanh để xem chi tiết, hoặc chuyển sang "Bảng" để tra cứu nhanh.
                </p>
              )}
              {canAdjust && !fullscreen && (
                <p className="text-muted-foreground text-xs">
                  Mẹo: Kéo thả trực tiếp thẻ trên lưới (hoặc từ tab "Chưa xếp được" bên dưới) để xếp/đổi giờ · Bấm thẻ để xem chi tiết hoặc "Sửa thông tin lớp".
                </p>
              )}
              {fullscreen && fsView === "sheet" ? (
                <ProgramSheetBoard
                  lessons={displayLessons}
                  numDays={view.numDays}
                  slotsPerDay={view.slotsPerDay}
                  highlightedIds={highlighted}
                  colorBy={f.colorBy}
                  searchState={
                    activeProblem || activeCell || !f.search.trim()
                      ? null
                      : view.searchMatchIds.size > 0 ? "match" : "none"
                  }
                  onMoveLesson={canAdjust ? handleDropLesson : undefined}
                />
              ) : (
              <LessonGridBoard
                lessons={displayLessons}
                numDays={view.numDays}
                slotsPerDay={view.slotsPerDay}
                highlightedIds={highlighted}
                searchState={
                  activeProblem || activeCell || !f.search.trim()
                    ? null
                    : view.searchMatchIds.size > 0 ? "match" : "none"
                }
                colorBy={f.colorBy}
                onPickProblem={pickProblem}
                scrollTarget={scrollTarget}
                detailed={fullscreen}
                // BUG DA SUA: truoc day gate them "&& !pendingMove" o day -
                // nhung onMoveLesson=undefined lam dragEnabled (= detailed &&
                // !!onMoveLesson, xem LessonGridBoard) sup xuong false, KEO
                // THEO tat ca o body mat luon onDrop (ke ca o TRONG) va tat ca
                // the mat luon draggable - khong chi chan "keo tiep" nhu du
                // dinh, ma tat ca het toan bo he thong keo-tha ngay sau lan
                // dau. Keo tiep gio se THAY THE pendingMove cu (chua luu gi nen
                // khong mat du lieu) thay vi bi khoa.
                onMoveLesson={canAdjust ? handleDropLesson : undefined}
                onOpenManual={canManageData ? handleOpenManual : undefined}
                onClearOverride={canAdjust && !pendingMove ? doClearOverride : undefined}
                onTachHocChung={canManageData && !previewPending && !pendingMove ? doBoHocChung : undefined}
                onPlace={canAdjust && !pendingMove ? handleQuickPlace : undefined}
                suggestSlots={canAdjust ? (sid, opts) => suggestManualSlots(sid, data, view.allPlacedLessons ?? view.gridLessons, opts ?? { limit: 8 }) : undefined}
                onHocChung={canManageData && !previewPending && !pendingMove ? (sectionIds) => doHocChung(sectionIds) : undefined}
              />
              )}
            </>
          ) : (
            <LessonTable lessons={[...displayLessons, ...view.waitingRows]} onOpenManual={canManageData ? handleOpenManual : undefined} />
          )}

          {/* Che do thuong: ban do mat do va hop thu van de nam canh nhau.
              Toan man hinh: KHONG hien o day - chung an mat mot dai ngang lon
              ma nua phai bo trong, trong khi cho do phai danh cho luoi. Chuyen
              thanh nut o goc duoi, can moi mo. */}
          {!fullscreen && (
            <div
              className={cn(
                "grid items-start gap-2.5 *:min-w-0",
                view.totalLessons > 0 && "lg:grid-cols-2",
              )}
            >
              {view.totalLessons > 0 && <div className="space-y-2.5">{densityBlock}</div>}
              <div>{inboxBlock}</div>
            </div>
          )}
        </div>

        {/* Toan man hinh: hop thu thu ve mot nut co badge, bam moi bung ra dang
            ngan keo - luoi lay tron be ngang. */}
        {fullscreen ? (
          <>
            {/* Hai nut cung mot cum o goc phai duoi - luon hien, bam de bat/tat
                lop tuong ung. */}
            <div className="fixed right-4 bottom-4 z-210 flex items-center gap-2">
              <Button
                variant={navOpen ? "default" : "outline"}
                className="rounded-full shadow-lg"
                onClick={() => {
                  const next = !navOpen;
                  setNavOpen(next);
                  if (next) setInboxOpen(false);
                }}
                aria-pressed={navOpen}
              >
                <MapIcon className="size-4" />
                Bản đồ tuần
              </Button>
              {inbox.total > 0 && (
                <Button
                  variant="destructive"
                  className="rounded-full shadow-lg"
                  onClick={() => {
                    const next = !inboxOpen;
                    setInboxOpen(next);
                    if (next) setNavOpen(false);
                  }}
                  aria-pressed={inboxOpen}
                >
                  <TriangleAlert className="size-4" />
                  Vấn đề
                  <span className="rounded-full bg-white/25 px-2 tabular-nums">
                    {inbox.total}
                  </span>
                </Button>
              )}
            </div>

            {navOpen && (
              <div className="glass-popover fixed right-4 bottom-17 z-215 flex max-h-[74vh] max-w-[min(760px,94vw)] flex-col gap-2 overflow-auto rounded-xl border p-2.5">
                <DrawerClose onClick={() => setNavOpen(false)} />
                {densityBlock}
              </div>
            )}
            {inboxOpen && (
              <div className="glass-drawer fixed inset-y-0 right-0 z-220 flex w-90 max-w-[92vw] flex-col gap-2 overflow-hidden border-l p-2.5">
                <DrawerClose onClick={() => setInboxOpen(false)} />
                <div className="min-h-0 flex-1 overflow-auto">{inboxBlock}</div>
              </div>
            )}
          </>
        ) : null}
      </div>

      {/* pending chi truyen khi saveConfirmOpen=true - co pendingMove khong co
          nghia la hop thoai dang mo, chi la CO the doi da tam giu (banner). */}
      <SaveMoveDialog
        pending={saveConfirmOpen ? pendingMove : null}
        fromLabel={fromLabel}
        toLabel={toLabel}
        onCancel={() => setSaveConfirmOpen(false)}
        onConfirm={handleConfirmSave}
      />

      <MoveReasonDialog
        pending={moveDialog}
        onCancel={() => setMoveDialog(null)}
        onConfirm={handleConfirmReason}
      />

      <RelockMoveDialog
        pending={relockDialog}
        loading={loading}
        onCancel={() => setRelockDialog(null)}
        onConfirm={handleConfirmRelockMove}
      />
    </div>
  );
}

function DrawerClose({ onClick }) {
  return (
    <Button
      variant="ghost"
      size="sm"
      onClick={onClick}
      className="text-muted-foreground self-end"
    >
      <X className="size-4" />
      Đóng
    </Button>
  );
}
