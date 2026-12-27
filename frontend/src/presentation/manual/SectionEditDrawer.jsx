import { useEffect, useMemo, useState } from "react";
import { ChevronDown, CopyPlus, Plus, TriangleAlert, Trash2, X } from "lucide-react";
import { useAppData } from "../../context/AppDataContext";
import { taoCungBuoi } from "../../adapters/hocChung";
import { DAY_LABELS } from "../../adapters/dayPeriod";
import ClassTimeSlotPicker from "./ClassTimeSlotPicker";
import { FilterSelect } from "@/components/shared/filter-select";
import { FormRow } from "@/components/shared/form-row";
import { Notice } from "@/components/shared/notice";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuCheckboxItem, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DrawerBody, DrawerSection } from "@/components/ui/drawer";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import { useTesterMode } from "@/lib/tester-mode";

const LOCATION_OPTIONS = ["Hòa Lạc", "Mỹ Đình", "Khác"];
const TEACHING_MODE_OPTIONS = ["Trực tiếp", "Trực tuyến", "LMS"];
const PROGRAM_OPTIONS = ["BCSE", "BICA", "BJS", "Chung", "ECE", "ESAS", "ESCT", "FTH", "MJM"];
const DURATION_OPTIONS = [1, 2, 3, 4];
const MAX_STUDENTS = 200;
const MAX_TEACHING_HOURS = 50;

const joinPair = (parts) => parts.filter(Boolean).join("+");
const splitCohorts = (value) => [...new Set((value || "").split(/[+,;/]/).map((part) => part.trim()).filter(Boolean))];
const splitPrograms = (value) => {
  const raw = value || "";
  const parts = [];
  let start = 0;
  let depth = 0;
  for (let i = 0; i < raw.length; i++) {
    if (raw[i] === "(") depth++;
    else if (raw[i] === ")") depth = Math.max(0, depth - 1);
    else if (depth === 0 && (raw[i] === "+" || raw[i] === ".")) {
      parts.push(raw.slice(start, i).trim());
      start = i + 1;
    }
  }
  parts.push(raw.slice(start).trim());
  return [...new Set(parts.filter(Boolean))];
};
const programForSave = (value) => joinPair(splitPrograms(value));

function MultiValueSelect({ id, label, parts, options, onToggle }) {
  const display = joinPair(parts);
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger
        id={id}
        aria-label={label}
        className="glass-control border-input hover:bg-accent focus-visible:ring-ring/50 flex h-9 w-full min-w-0 items-center justify-between gap-2 rounded-md border px-3 text-sm focus-visible:ring-[3px] focus-visible:outline-none"
      >
        <span className="truncate" title={display || undefined}>{display || "— Không —"}</span>
        <ChevronDown className="text-muted-foreground size-3.5 shrink-0" />
      </DropdownMenuTrigger>
      <DropdownMenuContent
        align="start"
        className="grid max-h-[min(16rem,calc(100dvh-2rem))] w-[min(20rem,calc(100vw-2rem))] grid-cols-3 gap-1 overflow-y-auto"
        onWheel={(event) => { event.currentTarget.scrollTop += event.deltaY; }}
      >
        {options.length === 0 && <span className="text-muted-foreground col-span-3 px-2 py-1.5 text-sm">Chưa có lựa chọn</span>}
        {options.map((option) => (
          <DropdownMenuCheckboxItem
            key={option}
            checked={parts.includes(option)}
            className={option.length > 8 ? "col-span-3" : ""}
            onCheckedChange={(checked) => onToggle(option, checked)}
            onSelect={(event) => event.preventDefault()}
          >
            {option}
          </DropdownMenuCheckboxItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

const isBlank = (v) => v === "" || v == null;
const validInt = (v, max) => /^\d+$/.test(String(v).trim()) && Number(v) <= max;
const validNumber = (v, max) => /^\d+(\.\d+)?$/.test(String(v).trim()) && Number(v) <= max;

// Gioi han CHI ap cho thao tac luu tay (khop webapp/domain/sections.py:
// kiem_tra_gioi_han_nhap_tay) - du lieu cu tu Excel vuot gioi han van duoc XEM,
// nhung bam Luu / "Them buoi khac" thi phai sua lai.
function validateLimits(form, section) {
  const errors = {};
  if (!DURATION_OPTIONS.includes(Number(form.duration))) {
    errors.duration = section?.sectionChot
      ? "Số tiết cũ vượt giới hạn 1–4 và lớp đang chốt: cần bỏ chốt lớp trước khi sửa và lưu."
      : "Số tiết / buổi phải là 1, 2, 3 hoặc 4 — hãy chọn lại.";
  }
  if (!isBlank(form.expectedStudents) && !validInt(form.expectedStudents, MAX_STUDENTS)) {
    errors.expectedStudents = `Số SV dự kiến phải là số nguyên từ 0 đến ${MAX_STUDENTS} hoặc để trống.`;
  }
  if ((!isBlank(form.teachingHoursLt) && !validNumber(form.teachingHoursLt, MAX_TEACHING_HOURS))
    || (!isBlank(form.teachingHoursTh) && !validNumber(form.teachingHoursTh, MAX_TEACHING_HOURS))) {
    errors.teachingHours = `Mỗi ô Số giờ dạy (LT / TH) phải từ 0 đến ${MAX_TEACHING_HOURS} hoặc để trống.`;
  }
  return errors;
}

function suggestTeacherType(org) {
  const t = (org || "").toLowerCase();
  return t.includes("việt nhật") || t.includes("viet nhat") ? "RESIDENT" : "GUEST";
}

function emptyForm() {
  return {
    teacherIds: [""], replacementTeacherIds: [], courseId: "", classCode: "", program: "",
    ltCredits: "", thCredits: "", cohort: "", expectedStudents: "",
    duration: "2", autoSchedule: true, timeSource: "auto", day: null, periodStart: null, periodEnd: null,
    weekPattern: "all", location: "", teachingMode: "", language: "", otherRequirements: "", notes: "",
    coordinatorOverride: "", prevTeacherName: "", prevTeacherOrg: "",
    teachingHoursLt: "", teachingHoursTh: "",
  };
}

function formFromClass(c) {
  return {
    // MOI giang vien cua lop, vai tro ngang nhau (khong co "GV chinh").
    teacherIds: (c.teacherIds?.length ? c.teacherIds : [c.teacherId]).map(String),
    replacementTeacherIds: (c.replacementTeacherIds ?? []).map(String),
    courseId: c.courseId != null ? String(c.courseId) : "",
    classCode: c.classCode || "", program: c.programName || "",
    ltCredits: c.ltCredits ?? "", thCredits: c.thCredits ?? "",
    cohort: c.cohort || "", expectedStudents: c.expectedStudents ?? "",
    duration: String(c.duration ?? "2"),
    autoSchedule: c.timeSource === "auto" || c.timeAssumed,
    timeSource: c.timeSource || (c.timeAssumed ? "auto" : "fixed"),
    day: c.day, periodStart: c.periodStart, periodEnd: c.periodEnd,
    location: c.location || "", teachingMode: c.teachingMode || "",
    weekPattern: c.weekPattern || "all", language: c.language || "", otherRequirements: c.otherRequirements || "", notes: c.notes || "",
    coordinatorOverride: c.coordinatorOverride || "",
    prevTeacherName: c.prevTeacherName || "", prevTeacherOrg: c.prevTeacherOrg || "",
    teachingHoursLt: c.teachingHoursLt ?? "", teachingHoursTh: c.teachingHoursTh ?? "",
  };
}

function schedulingFieldsChanged(section, form) {
  if (!section) return false;
  const prevTeachers = (section.teacherIds?.length ? section.teacherIds : [section.teacherId])
    .filter((id) => id != null && id !== "").map(Number).join(",");
  const nextTeachers = form.teacherIds.filter(Boolean).map(Number).join(",");
  if (prevTeachers !== nextTeachers) return true;
  if ((section.location || "") !== (form.location || "")) return true;
  if ((Number(section.thCredits || 0) > 0) !== (Number(form.thCredits || 0) > 0)) return true;
  if (programForSave(section.programName || "") !== programForSave(form.program)) return true;
  if (joinPair(splitCohorts(section.cohort || "")) !== joinPair(splitCohorts(form.cohort))) return true;
  if ((section.teachingMode || "") !== (form.teachingMode || "")) return true;
  return false;
}

const SAT_OK_RE = /đồng\s*ý|dong\s*y|xác\s*nhận\s*(?:t7|thứ\s*7)|xac\s*nhan\s*(?:t7|thu\s*7)/i;
const normCampus = (s) => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase().trim();
const isOnlineOnlyForm = (form) => {
  const mode = normCampus(form.teachingMode);
  if (!mode || mode.includes("lms") || (!mode.includes("online") && !mode.includes("truc tuyen"))) return false;
  const all = `${mode} ${normCampus(form.location)} ${normCampus(form.notes)}`;
  return !/truc tiep|\boff\b|offline|hybrid|blended|ket hop|\bxen\b|phong|lab|hoa lac|my dinh|\bqg-|\bmd[- ]?\d/.test(all);
};

function diagnoseSection({ data, section, form, focusIssues = [] }) {
  const classes = data?.classes || [];
  const teachers = data?.teachers || [];
  const slotsPerDay = data?.slotsPerDay ?? 12;
  const numDays = data?.numDays ?? 7;
  const myId = section?.sectionId ?? -1;
  const cungBuoi = taoCungBuoi(data);
  const myTids = form.teacherIds.filter(Boolean).map(Number);
  const myTeachers = myTids.map((id) => teachers.find((t) => t.id === id)).filter(Boolean);
  const isPlaceholder = myTeachers.some((t) => t.isPlaceholder);
  const isCoordUnit = myTeachers.some((t) => t.isPlaceholder && /điều phối/i.test(t.name || ""));
  const myPrograms = splitPrograms(form.program);
  const myCohorts = splitCohorts(form.cohort);
  const myCampus = normCampus(form.location) === "online" ? "" : normCampus(form.location);
  const myDur = Number(form.duration) || 2;
  const myHasTime = !form.autoSchedule && form.day != null && form.periodStart != null && form.periodEnd != null;
  const myStart = myHasTime ? form.day * slotsPerDay + (form.periodStart - 1) : null;
  const myEnd = myHasTime ? myStart + myDur : null;
  const pureOnline = isOnlineOnlyForm(form);
  const issues = [];
  const conflictMap = {};

  const addConflict = (day, period, kind, reason) => {
    const key = `${day}-${period}`;
    if (!conflictMap[key] || (conflictMap[key].kind !== "teacher" && kind === "teacher")) {
      conflictMap[key] = { kind, reason };
    }
  };

  const teacherClashes = [];
  const studentClashes = [];
  const campusClashes = [];

  for (const c of classes) {
    if (c.sectionId === myId || cungBuoi(myId, c.sectionId)) continue;
    if (c.day == null || c.periodStart == null || c.periodEnd == null || c.timeAssumed) continue;
    const cTids = c.teacherIds?.length ? c.teacherIds : [c.teacherId];
    const sameTeacher = !isPlaceholder && cTids.some((tid) => myTids.includes(Number(tid)));
    const sameCourse = form.courseId && String(c.courseId) === String(form.courseId);
    const sameGroup = !section?.boQua && !pureOnline && myPrograms.length > 0 && myCohorts.length > 0
      && (c.programParts ?? []).some((p) => myPrograms.includes(p))
      && (c.cohortParts ?? []).some((k) => myCohorts.includes(k))
      && !sameCourse;
    const cLabel = c.classCode || c.courseName || `#${c.sectionId}`;
    const cTime = `${DAY_LABELS[c.day] || `T${c.day + 2}`}, tiết ${c.periodStart}–${c.periodEnd}`;
    if (sameTeacher || sameGroup) {
      for (let p = c.periodStart; p <= c.periodEnd; p++) {
        addConflict(
          c.day, p,
          sameTeacher ? "teacher" : "student",
          sameTeacher ? `Trùng GV với ${cLabel} (${cTime})` : `Trùng SV với ${cLabel} (${cTime})`,
        );
      }
    }
    if (myHasTime) {
      const cStart = c.day * slotsPerDay + (c.periodStart - 1);
      const cEnd = cStart + (c.duration || (c.periodEnd - c.periodStart + 1));
      const ov = !(myEnd <= cStart || cEnd <= myStart);
      if (sameTeacher && ov) teacherClashes.push(`${cLabel} (${cTime})`);
      if (sameGroup && ov) studentClashes.push(`${cLabel} (${cTime})`);
      const cCampus = normCampus(c.location) === "online" ? "" : normCampus(c.location);
      if (sameTeacher && myCampus && cCampus && myCampus !== cCampus && c.day === form.day) {
        campusClashes.push(`${cLabel} ở ${c.location}`);
      }
    }
  }

  if (teacherClashes.length > 0) {
    issues.push({
      severity: "error",
      label: "Trùng giảng viên",
      detail: `Đang trùng giờ với: ${teacherClashes.slice(0, 2).join(", ")}${teacherClashes.length > 2 ? ` (+${teacherClashes.length - 2})` : ""}.`,
      fix: "Chọn 1 ô trống màu trắng bên bảng Thời gian (hoặc bấm ô gợi ý nhanh bên dưới), hoặc đổi giảng viên.",
      focusFields: ["teacher", "time"],
    });
  }
  if (studentClashes.length > 0) {
    issues.push({
      severity: "error",
      label: "Trùng lịch sinh viên",
      detail: `Nhóm SV cùng học bị trùng với: ${studentClashes.slice(0, 2).join(", ")}${studentClashes.length > 2 ? ` (+${studentClashes.length - 2})` : ""}.`,
      fix: "Chọn 1 ô không bị đánh dấu vàng/đỏ trong bảng Thời gian, hoặc kiểm tra lại Khóa / CTĐT.",
      focusFields: ["time", "cohort", "program"],
    });
  }
  if (campusClashes.length > 0) {
    issues.push({
      severity: "warn",
      label: "Hai cơ sở trong 1 ngày",
      detail: `Cùng ngày giảng viên còn dạy ${campusClashes.slice(0, 2).join(", ")}.`,
      fix: "Chuyển sang ngày khác hoặc sửa Địa điểm giảng dạy về cùng 1 cơ sở.",
      focusFields: ["location", "time"],
    });
  }
  if (myHasTime && form.day === 5 && !section?.boQua && !SAT_OK_RE.test(form.notes || "")) {
    issues.push({
      severity: "warn",
      label: "Thứ 7 — cần xác nhận GV",
      detail: "Lớp đang xếp Thứ 7 nhưng chưa có ghi chú GV đồng ý.",
      fix: "Bấm nút Ghi “GV đồng ý T7” bên dưới sau khi liên hệ, hoặc đổi sang ô Thứ 2–6.",
      focusFields: ["time", "notes"],
      canConfirmSaturday: true,
    });
  }
  if (isPlaceholder) {
    issues.push({
      severity: "warn",
      label: isCoordUnit ? "Đơn vị khác điều phối" : "Chưa phân công GV",
      detail: `Đang gắn chỗ trống “${myTeachers[0]?.name || "Chưa phân công"}”.`,
      fix: isCoordUnit
        ? "Tích “Bỏ qua lớp này — khoa không xếp” hoặc chọn giảng viên thật nếu khoa tự xếp."
        : "Chọn giảng viên thực tế ở mục Giảng viên kỳ này.",
      focusFields: isCoordUnit ? ["teacher", "boQua"] : ["teacher"],
      canSkipUnit: isCoordUnit && Boolean(section) && !section.boQua,
    });
  }
  if (!section?.boQua && !pureOnline && !form.location) {
    issues.push({
      severity: "warn",
      label: "Thiếu địa điểm",
      detail: "Chưa ghi cơ sở (Hòa Lạc / Mỹ Đình) nên chưa kiểm tra được dạy 2 cơ sở trong ngày.",
      fix: "Chọn Địa điểm giảng dạy phù hợp.",
      focusFields: ["location"],
    });
  }
  if (!section?.boQua && myCohorts.length === 0) {
    issues.push({
      severity: "warn",
      label: "Thiếu khóa học",
      detail: "Chưa có Khóa nên chưa kiểm tra được trùng lịch sinh viên.",
      fix: "Chọn ít nhất 1 Khóa (vd VJU2026).",
      focusFields: ["cohort"],
    });
  }
  for (const fi of focusIssues || []) {
    if (!fi?.detail && !fi?.label) continue;
    const dup = issues.some((x) => x.label === fi.label && x.detail === fi.detail);
    if (!dup) {
      const rawFix = (fi.fix || "Xem các ô được đánh dấu màu bên dưới để chỉnh lại.")
        .replace(/Bấm “Sửa lớp”\s*(?:→|để)\s*/gi, "");
      const cleanFix = rawFix ? rawFix[0].toUpperCase() + rawFix.slice(1) : rawFix;
      issues.push({
        severity: ["CLASH", "SINH_VIEN", "CONSTRAINTS", "INVALID_MANUAL_TIME"].includes(fi.type) ? "error" : "warn",
        label: fi.label || "Cần kiểm tra",
        detail: fi.detail || "",
        fix: cleanFix,
        focusFields: fi.focusFields || [],
      });
    }
  }

  // Up to 3 clean quick-fix slots (prefer Mon–Fri, zero teacher & student conflict)
  const quickSlots = [];
  if (issues.some((x) => x.focusFields?.includes("time"))) {
    const maxQuickDay = Math.min(numDays - 1, myTeachers.some((t) => t.type === "RESIDENT") || myHasTime && form.day === 5 ? 4 : 5);
    for (let d = 0; d <= maxQuickDay && quickSlots.length < 3; d++) {
      for (let p = 1; p + myDur - 1 <= slotsPerDay && quickSlots.length < 3; p++) {
        if (myHasTime && d === form.day && p === form.periodStart) continue;
        // Skip lunch split (5 -> 6)
        if (p <= 5 && p + myDur - 1 >= 6) continue;
        let busy = false;
        for (let k = p; k < p + myDur; k++) {
          if (conflictMap[`${d}-${k}`]) { busy = true; break; }
        }
        if (!busy) {
          quickSlots.push({
            day: d, periodStart: p, periodEnd: p + myDur - 1,
            label: `${DAY_LABELS[d] || `T${d + 2}`}, tiết ${p}–${p + myDur - 1}`,
          });
        }
      }
    }
  }

  const fieldLevel = {};
  for (const it of issues) {
    for (const f of it.focusFields || []) {
      if (!fieldLevel[f] || it.severity === "error") fieldLevel[f] = it.severity;
    }
  }
  return { issues, conflictMap, quickSlots, fieldLevel };
}

function fieldRing(level) {
  if (level === "error") return "rounded-xl border border-red-500/35 bg-red-500/[0.03] p-2.5";
  if (level === "warn") return "rounded-xl border border-amber-500/35 bg-amber-500/[0.03] p-2.5";
  return "";
}

function FieldTag({ level }) {
  if (!level) return null;
  return (
    <span className={level === "error"
      ? "ml-1.5 inline-flex shrink-0 items-center whitespace-nowrap rounded-md bg-red-500/15 px-1.5 py-0.5 text-[10px] font-medium text-red-700 dark:text-red-300"
      : "ml-1.5 inline-flex shrink-0 items-center whitespace-nowrap rounded-md bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-medium text-amber-700 dark:text-amber-300"}
    >
      {level === "error" ? "Cần sửa" : "Nên xem"}
    </span>
  );
}

// Side-panel: tao lop moi (section=null) hoac sua lop da co (section=1 dong tu
// data.classes). Tu goi useAppData() truc tiep (khong qua props tu trang cha) vi
// day la 1 "man con" kha doc lap voi nhieu hanh dong rieng (them GV nhanh,
// luu, xoa) - giam prop-drilling qua ManualEntryPage.
// onOpenTeacher: mo ngan cua MOT giang vien trong lop (de sua thong tin/khai gio
// co the day) - trang cha giu state ngan nao dang mo nen phai di qua props.
export default function SectionEditDrawer({ data, section, focusIssues = [], onClose, onDuplicated, onOpenTeacher, onAutoScheduleResult, onReturnToSchedule }) {
  const { loading, addManualTeacher, addManualSection, updateManualSection, deleteManualSection, doBoQua, doBoChotSection } = useAppData();
  const testerMode = useTesterMode();
  const [form, setForm] = useState(section ? formFromClass(section) : emptyForm());
  const [error, setError] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [showAddTeacher, setShowAddTeacher] = useState(false);
  const [newTeacher, setNewTeacher] = useState({ name: "", org: "", teacherType: "GUEST" });

  // Khoa theo sectionId (so nguyen on dinh), KHONG khoa theo object 'section':
  // moi lan them nhanh GV (+ Giang vien moi) lam setData()
  // thay THE CA data -> selectedSection ben ManualEntryPage la object MOI du cung
  // sectionId, neu dependency la object se reset mat sach cac o khac dang go nua
  // chung. Chi reset khi THUC SU chuyen sang sua 1 lop khac (hoac dong/mo lai).
  const sectionKey = section?.sectionId ?? "new";
  useEffect(() => {
    setForm(section ? formFromClass(section) : emptyForm());
    setError(null);
    setFieldErrors({});
    setShowAddTeacher(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sectionKey]);

  const teachers = data?.teachers || [];
  const programParts = splitPrograms(form.program);
  const cohortParts = splitCohorts(form.cohort);
  const programOptions = [...new Set([...PROGRAM_OPTIONS, ...programParts.filter(Boolean)])];
  const cohortOptions = [...new Set((data?.classes || [])
    .flatMap((c) => c.cohortParts?.length ? c.cohortParts : (c.cohort || "").split(/[+,;/]/))
    .map((part) => part.trim()).filter(Boolean))]
    .sort().reverse();
  for (const part of cohortParts) if (part && !cohortOptions.includes(part)) cohortOptions.push(part);
  const togglePart = (key, split) => (part, checked) => setForm((current) => {
    const parts = split(current[key]);
    return { ...current, [key]: joinPair(checked ? [...parts, part] : parts.filter((p) => p !== part)) };
  });
  const courses = data?.courses || [];
  const numDays = data?.numDays ?? 7;
  const slotsPerDay = data?.slotsPerDay ?? 12;
  const teacherTypeFor = (ids) => ids.some((id) => teachers.find((t) => String(t.id) === String(id))?.type === "GUEST")
    ? "GUEST"
    : "RESIDENT";
  const isPlaceholderTeacher = (ids) => ids.length === 1 && teachers.find((t) => String(t.id) === String(ids[0]))?.isPlaceholder;
  const emptyTeacher = isPlaceholderTeacher(form.teacherIds.filter(Boolean));
  const eligibleTeacherOptions = teachers.filter((t) => !t.isPlaceholder
    && (emptyTeacher || t.type === teacherTypeFor(form.teacherIds.filter(Boolean)))
    && !form.teacherIds.includes(String(t.id)));
  const historicalTeacherIds = new Set((data?.classes ?? [])
    .filter((c) => String(c.courseId) === String(form.courseId))
    .flatMap((c) => c.teacherIds ?? [c.teacherId]).map(String));
  const suggestedTeachers = eligibleTeacherOptions.filter((t) => historicalTeacherIds.has(String(t.id))
    && !form.replacementTeacherIds.includes(String(t.id)));
  const maxDayFor = (ids) => Math.min(numDays - 1, teacherTypeFor(ids) === "GUEST" ? 5 : 4);
  const maxDayIndex = maxDayFor(form.teacherIds.filter(Boolean));
  const timeLocked = Boolean(section?.sectionChot || section?.hocChungLockedBy);
  const hasDisplayedTime = form.day != null && form.periodStart != null && form.periodEnd != null;
  const diag = useMemo(
    () => (section ? diagnoseSection({ data, section, form, focusIssues }) : { issues: [], conflictMap: {}, quickSlots: [], fieldLevel: {} }),
    [data, section, form, focusIssues],
  );
  const fl = diag.fieldLevel;

  const clearFieldError = (key) => setFieldErrors((errs) => {
    if (!errs[key]) return errs;
    const { [key]: _removed, ...rest } = errs;
    return rest;
  });
  const set = (key) => (e) => {
    clearFieldError(key === "teachingHoursLt" || key === "teachingHoursTh" ? "teachingHours" : key);
    setForm((f) => ({ ...f, [key]: e.target.value }));
  };
  const setDuration = (e) => {
    const duration = e.target.value;
    clearFieldError("duration");
    setForm((f) => {
      if (section?.sectionChot || f.day == null) return { ...f, duration };
      const selectedLength = f.periodEnd - f.periodStart + 1;
      return selectedLength === Number(duration)
        ? { ...f, duration }
        : { ...f, duration, day: null, periodStart: null, periodEnd: null };
    });
  };
  const setTeacherAt = (index, teacherId) => setForm((f) => {
    const teacherIds = f.teacherIds.map((id, i) => (i === index ? teacherId : id));
    const invalidDay = !section?.sectionChot && f.day != null && f.day > maxDayFor(teacherIds.filter(Boolean));
    return {
      ...f,
      teacherIds,
      replacementTeacherIds: f.replacementTeacherIds.filter((id) => !teacherIds.includes(id) && (isPlaceholderTeacher(teacherIds.filter(Boolean)) || teachers.find((t) => String(t.id) === id)?.type === teacherTypeFor(teacherIds.filter(Boolean)))),
      ...(invalidDay ? { day: null, periodStart: null, periodEnd: null } : {}),
    };
  });
  const removeTeacherAt = (index) => setForm((f) => {
    const teacherIds = f.teacherIds.filter((_, i) => i !== index);
    const invalidDay = !section?.sectionChot && f.day != null && f.day > maxDayFor(teacherIds.filter(Boolean));
    return {
      ...f,
      teacherIds,
      replacementTeacherIds: f.replacementTeacherIds.filter((id) => !teacherIds.includes(id) && (isPlaceholderTeacher(teacherIds.filter(Boolean)) || teachers.find((t) => String(t.id) === id)?.type === teacherTypeFor(teacherIds.filter(Boolean)))),
      ...(invalidDay ? { day: null, periodStart: null, periodEnd: null } : {}),
    };
  });

  const submitNewTeacher = async (e) => {
    e.preventDefault();
    if (!newTeacher.name.trim()) return;
    const res = await addManualTeacher({
      name: newTeacher.name.trim(), org: newTeacher.org.trim(), teacherType: newTeacher.teacherType,
    });
    const created = res.teachers[res.teachers.length - 1];
    // GV vua tao vao dong dang trong dau tien, khong thi them dong moi.
    setForm((f) => {
      const i = f.teacherIds.findIndex((x) => !x);
      const ids = [...f.teacherIds];
      if (i >= 0) ids[i] = String(created.id);
      else ids.push(String(created.id));
      return { ...f, teacherIds: ids };
    });
    setNewTeacher({ name: "", org: "", teacherType: "GUEST" });
    setShowAddTeacher(false);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setError(null);
    if (!form.teacherIds.filter(Boolean).length) return setError("Chưa chọn giảng viên.");
    if (!form.courseId) return setError("Chưa chọn học phần.");
    const limitErrors = validateLimits(form, section);
    setFieldErrors(limitErrors);
    if (Object.keys(limitErrors).length) return setError("Có ô nhập chưa hợp lệ — xem thông báo đỏ dưới từng ô.");
    const duration = Number(form.duration);
    if (duration > slotsPerDay) {
      return setError(`Số tiết mỗi buổi dạy phải là số nguyên từ 1 đến ${slotsPerDay}.`);
    }
    if (!form.autoSchedule && (form.day == null || form.periodStart == null || form.periodEnd == null)) {
      return setError("Chưa chọn giờ — bấm một ô trong bảng tuần, hoặc chọn \"Để hệ thống tự xếp giờ\".");
    }
    const originalTimeUnchanged = section
      && form.day === section.day
      && form.periodStart === section.periodStart
      && form.periodEnd === section.periodEnd;
    if (section?.sectionChot && !form.autoSchedule) {
      const teacherIdsUnchanged = form.teacherIds.filter(Boolean).map(Number).join(",")
        === (section.teacherIds?.length ? section.teacherIds : [section.teacherId]).map(Number).join(",");
      if (!teacherIdsUnchanged && form.day > maxDayIndex) {
        return setError("Nhóm giảng viên mới không được chọn ngày đang khóa. Hãy bỏ chốt lớp trước khi đổi giảng viên.");
      }
      if (duration !== Number(section.duration)
        && form.periodEnd - form.periodStart + 1 !== duration) {
        return setError("Không thể đổi Số tiết / buổi làm lệch giờ đang khóa. Hãy bỏ chốt lớp trước.");
      }
    }
    if (!form.autoSchedule && !section?.sectionChot && !originalTimeUnchanged) {
      if (form.day < 0 || form.day >= numDays || form.day > maxDayIndex
        || form.periodStart < 1 || form.periodEnd > slotsPerDay
        || form.periodEnd - form.periodStart + 1 !== duration) {
        return setError("Giờ đã chọn không còn hợp lệ với số tiết hoặc nhóm giảng viên. Vui lòng chọn lại.");
      }
    }

    const payload = {
      teacherIds: form.teacherIds.filter(Boolean).map(Number),
      replacementTeacherIds: form.teacherIds.filter(Boolean).length === 1 ? form.replacementTeacherIds.filter((id) => !form.teacherIds.includes(id)).map(Number) : [],
      courseId: Number(form.courseId),
      classCode: form.classCode.trim(), program: programForSave(form.program),
      ltCredits: form.ltCredits === "" ? 0 : Number(form.ltCredits),
      thCredits: form.thCredits === "" ? 0 : Number(form.thCredits),
      cohort: joinPair(splitCohorts(form.cohort)),
      expectedStudents: form.expectedStudents === "" ? null : Number(form.expectedStudents),
      duration: Number(form.duration),
      location: form.location, teachingMode: form.teachingMode,
      language: form.language.trim(), otherRequirements: form.otherRequirements.trim(),
      weekPattern: form.weekPattern, notes: form.notes.trim(), coordinatorOverride: form.coordinatorOverride.trim(),
      prevTeacherName: form.prevTeacherName.trim(), prevTeacherOrg: form.prevTeacherOrg.trim(),
      teachingHoursLt: form.teachingHoursLt === "" ? null : Number(form.teachingHoursLt),
      teachingHoursTh: form.teachingHoursTh === "" ? null : Number(form.teachingHoursTh),
    };
    const scheduleMode = testerMode ? "test" : "confirmed";
    if (form.autoSchedule && (!hasDisplayedTime || section?.timeAssumed || section?.timePreview)) {
      payload.autoSchedule = true;
      payload.timeSource = "auto";
      payload.scheduleNow = true;
      payload.scheduleMode = scheduleMode;
    } else {
      payload.day = form.day;
      payload.periodStart = form.periodStart;
      payload.periodEnd = form.periodEnd;
      payload.timeSource = form.autoSchedule ? "auto" : "manual";
      if (
        section
        && form.autoSchedule
        && !timeLocked
        && !section.timeAssumed
        && !section.timePreview
        && !section.timeFromOverride
        && schedulingFieldsChanged(section, form)
      ) {
        payload.revalidateAutoSchedule = true;
        payload.scheduleMode = scheduleMode;
      }
    }

    try {
      const res = section
        ? await updateManualSection(section.sectionId, payload)
        : await addManualSection(payload);
      if (res?.autoSchedule) onAutoScheduleResult?.(res.autoSchedule);
      onClose();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDelete = async () => {
    if (!section) return;
    if (!window.confirm(`Xóa lớp "${section.classCode || section.courseName}" (#${section.sectionId})? Không thể hoàn tác.`)) return;
    await deleteManualSection(section.sectionId);
    onClose();
  };

  // "1 lop hoc N buoi/tuan khac ngay" = N dong cung Ma lop, khac Thoi gian (xem
  // giai thich voi giao vu) - nut nay sao chep MOI THONG TIN DANG CO trong form
  // (hoc phan/GV/TC/dia diem...) sang 1 dong MOI, CHI xoa rieng gio (bat auto)
  // de khoi phai go lai tu dau, rieng gio thi bat buoc chon lai cho buoi khac.
  const handleDuplicate = async () => {
    setError(null);
    if (!form.teacherIds.filter(Boolean).length || !form.courseId) {
      return setError("Cần chọn học phần và giảng viên trước khi nhân bản.");
    }
    const limitErrors = validateLimits(form, section);
    setFieldErrors(limitErrors);
    if (Object.keys(limitErrors).length) return setError("Có ô nhập chưa hợp lệ — xem thông báo đỏ dưới từng ô.");
    const payload = {
      teacherIds: form.teacherIds.filter(Boolean).map(Number),
      replacementTeacherIds: form.teacherIds.filter(Boolean).length === 1 ? form.replacementTeacherIds.filter((id) => !form.teacherIds.includes(id)).map(Number) : [],
      courseId: Number(form.courseId),
      classCode: form.classCode.trim(), program: programForSave(form.program),
      ltCredits: form.ltCredits === "" ? 0 : Number(form.ltCredits),
      thCredits: form.thCredits === "" ? 0 : Number(form.thCredits),
      cohort: joinPair(splitCohorts(form.cohort)),
      expectedStudents: form.expectedStudents === "" ? null : Number(form.expectedStudents),
      duration: Number(form.duration),
      location: form.location, teachingMode: form.teachingMode,
      language: form.language.trim(), otherRequirements: form.otherRequirements.trim(),
      weekPattern: form.weekPattern, notes: form.notes.trim(), coordinatorOverride: form.coordinatorOverride.trim(),
      prevTeacherName: form.prevTeacherName.trim(), prevTeacherOrg: form.prevTeacherOrg.trim(),
      teachingHoursLt: form.teachingHoursLt === "" ? null : Number(form.teachingHoursLt),
      teachingHoursTh: form.teachingHoursTh === "" ? null : Number(form.teachingHoursTh),
      autoSchedule: true, // buoi moi CHUA co gio - bat GV chon rieng cho buoi nay
    };
    try {
      const res = await addManualSection(payload);
      const created = res.classes[res.classes.length - 1];
      onDuplicated?.(created.sectionId);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent
        showCloseButton={false}
        className="teacher-edit-dialog manual-edit-glass flex h-[min(750px,calc(100dvh-2rem))] w-[min(1500px,calc(100vw-2rem))] max-w-none flex-col gap-0 overflow-hidden p-0"
      >
        <DialogHeader className="flex shrink-0 flex-row items-center justify-between gap-3 border-b px-5 py-3">
          <DialogTitle className="text-xl tracking-tight">
            {section ? `Sửa lớp ${section.classCode || `#${section.sectionId}`}` : "Thêm lớp mới"}
          </DialogTitle>
          <DialogDescription className="sr-only">Chỉnh sửa thông tin lớp học phần.</DialogDescription>
          <DialogClose className="text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:ring-ring/50 inline-flex size-8 shrink-0 items-center justify-center rounded-md transition-colors focus-visible:ring-[3px] focus-visible:outline-none">
            <X className="size-4" />
            <span className="sr-only">Đóng</span>
          </DialogClose>
        </DialogHeader>
        <form id="section-form" onSubmit={handleSave} className="flex min-h-0 flex-1 flex-col">
          {diag.issues.length > 0 && (
            <div className="shrink-0 border-b px-5 py-2.5">
              <Notice
                tone={diag.issues.some((i) => i.severity === "error") ? "red" : "amber"}
                icon={TriangleAlert}
                className="items-start rounded-xl px-3.5 py-2.5 text-xs"
              >
                <div className="space-y-1.5">
                  <div className="font-semibold">
                    {diag.issues.length} điểm cần chú ý — các ô liên quan đã được khoanh màu bên dưới
                  </div>
                  <ul className="max-h-24 space-y-1 overflow-y-auto pr-1">
                    {diag.issues.map((it, idx) => (
                      <li key={idx}>
                        <strong>{it.label}:</strong> {it.detail}
                        {it.fix && <span className="text-muted-foreground"> {it.detail?.endsWith(".") ? "" : "— "}{it.fix}</span>}
                      </li>
                    ))}
                  </ul>
                  <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                    {!timeLocked && diag.quickSlots.map((qs) => (
                      <Button
                        key={`${qs.day}-${qs.periodStart}`}
                        type="button"
                        variant="outline"
                        size="sm"
                        className="border-emerald-500/35 bg-background/80 text-emerald-700 hover:bg-emerald-500/10"
                        onClick={() => setForm((f) => ({
                          ...f, autoSchedule: false, timeSource: "manual",
                          day: qs.day, periodStart: qs.periodStart, periodEnd: qs.periodEnd,
                        }))}
                      >
                        Đổi sang {qs.label}
                      </Button>
                    ))}
                    {diag.issues.some((i) => i.canConfirmSaturday) && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        className="border-amber-500/35 bg-background/80 text-amber-700 hover:bg-amber-500/10"
                        onClick={() => setForm((f) => ({
                          ...f, notes: f.notes ? `${f.notes}; GV đồng ý T7` : "GV đồng ý T7",
                        }))}
                      >
                        Ghi “GV đồng ý T7”
                      </Button>
                    )}
                    {diag.issues.some((i) => i.canSkipUnit) && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={loading}
                        className="bg-background/80"
                        title="Thao tác này lưu ngay lập tức, không cần bấm Lưu"
                        onClick={() => doBoQua([section.sectionId], true)}
                      >
                        Bỏ qua ngay (đơn vị khác xếp)
                      </Button>
                    )}
                    {timeLocked && section?.sectionChot && !section?.hocChungLockedBy && doBoChotSection && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={loading}
                        className="border-red-500/35 bg-background/80 text-red-700 hover:bg-red-500/10"
                        onClick={() => doBoChotSection(section.sectionId)}
                      >
                        Bỏ chốt để đổi giờ
                      </Button>
                    )}
                    {timeLocked && diag.quickSlots.length > 0 && (
                      <span className="text-muted-foreground text-[11px]">
                        Giờ đang khóa — bấm “Bỏ chốt để đổi giờ” để mở bảng chọn giờ & gợi ý nhanh.
                      </span>
                    )}
                  </div>
                </div>
              </Notice>
            </div>
          )}
          <DrawerBody className="grid grid-cols-1 !space-y-0 !overflow-y-auto !p-0 min-[1100px]:grid-cols-3 min-[1100px]:!overflow-hidden">
            <div className="min-h-0 min-w-0 space-y-5 px-5 py-4 min-[1100px]:overflow-y-auto">
              {error && (
                <Notice tone="red" icon={TriangleAlert}>
                  {error}
                </Notice>
              )}

          <DrawerSection title="Học phần">
            <FormRow label="Học phần" required>
              {(id) => (
                <FilterSelect
                  id={id}
                  label="— Chọn học phần —"
                  emptyLabel="— Chọn học phần —"
                  searchPlaceholder="Tìm mã hoặc tên học phần…"
                  searchable
                  full
                  modal={false}
                  value={form.courseId || null}
                  options={courses.map((c) => ({
                    value: String(c.id),
                    label: c.code ? `${c.code} — ${c.name}` : c.name,
                  }))}
                  onChange={(courseId) => setForm((f) => ({ ...f, courseId: courseId ?? "", replacementTeacherIds: [] }))}
                />
              )}
            </FormRow>
          </DrawerSection>

          <DrawerSection title="Lớp học phần">
            <FormRow label="Mã lớp">
              {(id) => <Input id={id} value={form.classCode} onChange={set("classCode")} placeholder="IT101.1" readOnly={Boolean(section)} />}
            </FormRow>
            <div className={fieldRing(fl.program)}>
            <FormRow label={<>Chương trình (CTĐT)<FieldTag level={fl.program} /></>}>
              {(id) => (
                <MultiValueSelect
                  id={id} label="Chương trình (CTĐT)"
                  parts={programParts} options={programOptions}
                  onToggle={togglePart("program", splitPrograms)}
                />
              )}
            </FormRow>
            </div>
            <FormRow label="Phân bổ TC (LT / TH)">
              <div className="flex gap-2">
                <Input type="number" min={0} step="0.5" value={form.ltCredits} onChange={set("ltCredits")} placeholder="LT" title="Số tín chỉ lý thuyết" />
                <Input type="number" min={0} step="0.5" value={form.thCredits} onChange={set("thCredits")} placeholder="TH" title="Số tín chỉ thực hành" />
              </div>
            </FormRow>
            <div className={fieldRing(fl.cohort)}>
            <FormRow label={<>Khóa<FieldTag level={fl.cohort} /></>}>
              {(id) => (
                <MultiValueSelect
                  id={id} label="Khóa"
                  parts={cohortParts} options={cohortOptions}
                  onToggle={togglePart("cohort", splitCohorts)}
                />
              )}
            </FormRow>
            </div>
            <FormRow label="Số SV dự kiến" error={fieldErrors.expectedStudents}>
              {(id) => (
                <Input
                  id={id}
                  type="number"
                  value={form.expectedStudents}
                  onChange={set("expectedStudents")}
                  aria-invalid={Boolean(fieldErrors.expectedStudents)}
                />
              )}
            </FormRow>
            <FormRow label="Số tiết / buổi" required error={fieldErrors.duration}>
              {(id) => (
                <NativeSelect
                  id={id}
                  containerClassName="w-full"
                  value={form.duration}
                  onChange={setDuration}
                  aria-invalid={Boolean(fieldErrors.duration)}
                >
                  {!DURATION_OPTIONS.includes(Number(form.duration)) && (
                    <option value={form.duration}>{form.duration} — vượt giới hạn, hãy chọn lại</option>
                  )}
                  {DURATION_OPTIONS.map((d) => <option key={d} value={d}>{d}</option>)}
                </NativeSelect>
              )}
            </FormRow>
          </DrawerSection>

          <DrawerSection title="Giờ dạy & hình thức">
            <FormRow label="Số giờ dạy (LT / TH)" error={fieldErrors.teachingHours}>
              <div className="flex gap-2">
                <Input type="number" step="any" value={form.teachingHoursLt} onChange={set("teachingHoursLt")} placeholder="LT" title="Số giờ dạy lý thuyết" aria-label="Số giờ dạy lý thuyết" />
                <Input type="number" step="any" value={form.teachingHoursTh} onChange={set("teachingHoursTh")} placeholder="TH" title="Số giờ dạy thực hành" aria-label="Số giờ dạy thực hành" />
              </div>
            </FormRow>
            <div className={fieldRing(fl.location)}>
            <FormRow label={<>Địa điểm giảng dạy<FieldTag level={fl.location} /></>}>
              {(id) => (
                <NativeSelect id={id} className="w-full" value={form.location} onChange={set("location")}>
                  <option value="">— Không rõ —</option>
                  {LOCATION_OPTIONS.map((l) => <option key={l} value={l}>{l}</option>)}
                </NativeSelect>
              )}
            </FormRow>
            </div>
            <FormRow label="Hình thức giảng dạy">
              {(id) => (
                <NativeSelect id={id} className="w-full" value={form.teachingMode} onChange={set("teachingMode")}>
                  <option value="">— Không rõ —</option>
                  {TEACHING_MODE_OPTIONS.map((m) => <option key={m} value={m}>{m}</option>)}
                </NativeSelect>
              )}
            </FormRow>
          </DrawerSection>
            </div>

            <div className="min-h-0 min-w-0 space-y-5 border-white/70 px-5 py-4 min-[1100px]:overflow-y-auto min-[1100px]:border-l">
          <DrawerSection title={<>Giảng viên kỳ này<FieldTag level={fl.teacher} /></>} className={fieldRing(fl.teacher)}>
            {/* DANH SACH ngang hang, khong phai "1 GV chinh + tick dong giang".
                Ban tick cu khong theo doi duoc: nguoi thu 2 tro di nam trong mot
                hop tick dai, khong thay email/SDT/don vi cua ho, va nhin khong ra
                lop dang co bao nhieu nguoi. Nay moi nguoi mot dong, doi/xoa tai
                cho, kem nut mo ngan cua chinh nguoi do de khai gio co the day. */}
            {form.teacherIds.map((tid, i) => {
              const gv = teachers.find((t) => String(t.id) === String(tid));
              return (
                <div key={`${tid}-${i}`} className="flex items-start gap-2">
                  <FilterSelect
                    label="— Chọn giảng viên —"
                    emptyLabel="— Chọn giảng viên —"
                    searchPlaceholder="Tìm tên giảng viên…"
                    searchable
                    full
                    modal={false}
                    value={tid || null}
                    options={teachers.map((t) => ({
                      value: String(t.id),
                      label: `${t.name} · ${t.type === "GUEST" ? "Thỉnh giảng" : "Cơ hữu"}`,
                    }))}
                    onChange={(teacherId) => setTeacherAt(i, teacherId ?? "")}
                  />
                  {gv && onOpenTeacher && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      title="Mở giảng viên này để sửa thông tin / khai giờ có thể dạy"
                      onClick={() => onOpenTeacher(gv.id)}
                    >
                      Giờ dạy
                    </Button>
                  )}
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={form.teacherIds.length <= 1}
                    title={form.teacherIds.length <= 1 ? "Lớp phải có ít nhất một giảng viên" : "Bỏ người này khỏi lớp"}
                    onClick={() => removeTeacherAt(i)}
                  >
                    <X className="size-4" />
                  </Button>
                </div>
              );
            })}
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setForm((f) => ({ ...f, teacherIds: [...f.teacherIds, ""] }))}
            >
              <Plus className="size-4" />
              Thêm giảng viên cùng dạy
            </Button>
            {!showAddTeacher ? (
              <Button type="button" variant="ghost" size="sm" onClick={() => setShowAddTeacher(true)}>
                <Plus className="size-4" />
                Giảng viên mới
              </Button>
            ) : (
              <div className="bg-muted/40 flex flex-wrap items-center gap-2 rounded-lg border p-2.5">
                <Input
                  className="min-w-36 flex-1"
                  placeholder="Họ tên"
                  value={newTeacher.name}
                  onChange={(e) => setNewTeacher((f) => ({ ...f, name: e.target.value }))}
                />
                <Input
                  className="min-w-36 flex-1"
                  placeholder="Đơn vị công tác"
                  value={newTeacher.org}
                  onChange={(e) =>
                    setNewTeacher((f) => ({ ...f, org: e.target.value, teacherType: suggestTeacherType(e.target.value) }))
                  }
                />
                <NativeSelect
                  value={newTeacher.teacherType}
                  onChange={(e) => setNewTeacher((f) => ({ ...f, teacherType: e.target.value }))}
                >
                  <option value="GUEST">Thỉnh giảng</option>
                  <option value="RESIDENT">Cơ hữu</option>
                </NativeSelect>
                <Button type="button" size="sm" onClick={submitNewTeacher}>Thêm</Button>
                <Button type="button" variant="outline" size="sm" onClick={() => setShowAddTeacher(false)}>
                  Hủy
                </Button>
              </div>
            )}
          </DrawerSection>

          <DrawerSection title={emptyTeacher ? "Giảng viên được phép phân công" : "Giảng viên được phép thay thế"}>
            <p className="text-muted-foreground text-xs">Chọn người đã được xác nhận đủ chuyên môn dạy học phần này. Hệ thống chỉ tự thay khi có giờ rảnh đã khai và lớp chưa chốt.</p>
            {form.teacherIds.filter(Boolean).length === 1 && form.courseId ? (
              <>
                <FilterSelect label="Chọn giảng viên thay thế" emptyLabel="Chọn giảng viên thay thế" value={null} searchable full modal={false}
                  options={eligibleTeacherOptions.filter((t) => !form.replacementTeacherIds.includes(String(t.id)))
                    .map((t) => ({ value: String(t.id), label: `${t.name} · ${historicalTeacherIds.has(String(t.id)) ? "Cùng học phần · " : ""}${t.availabilitySource === "declared" && t.availabilitySlots?.length ? "Đã khai giờ" : "Chưa xác nhận giờ"}` }))}
                  onChange={(id) => id && setForm((f) => ({ ...f, replacementTeacherIds: [...f.replacementTeacherIds, String(id)] }))} />
                {suggestedTeachers.length > 0 && <Button type="button" variant="outline" size="sm"
                  onClick={() => setForm((f) => ({ ...f, replacementTeacherIds: [...f.replacementTeacherIds, ...suggestedTeachers.map((t) => String(t.id))] }))}>
                  Duyệt {suggestedTeachers.length} GV từng được phân công cùng học phần
                </Button>}
                {form.replacementTeacherIds.map((id) => (
                  <div key={id} className="flex items-center justify-between gap-2 text-sm">
                    <span>{teachers.find((t) => String(t.id) === id)?.name ?? `GV #${id}`}</span>
                    <Button type="button" variant="ghost" size="sm" onClick={() => setForm((f) => ({ ...f, replacementTeacherIds: f.replacementTeacherIds.filter((t) => t !== id) }))}>Bỏ</Button>
                  </div>
                ))}
              </>
            ) : <p className="text-xs">Chỉ hỗ trợ lớp có một giảng viên và đã chọn học phần.</p>}
          </DrawerSection>

          <DrawerSection title="Giảng viên kỳ trước">
            <FormRow label="Họ tên">
              {(id) => <Input id={id} value={form.prevTeacherName} onChange={set("prevTeacherName")} placeholder="Không bắt buộc" />}
            </FormRow>
            <FormRow label="Đơn vị công tác">
              {(id) => <Input id={id} value={form.prevTeacherOrg} onChange={set("prevTeacherOrg")} placeholder="Không bắt buộc" />}
            </FormRow>
          </DrawerSection>

          {/* BỎ QUA MỘT LỚP — trước đây chỉ bỏ qua được cả cụm "lớp do đơn vị
              khác điều phối" ở đầu màn (một nút, một danh sách hệ thống tự đề
              xuất). Nhưng lý do bỏ qua không chỉ có một: môn linh động chỉ ghi
              vào cho có trong danh sách đăng ký cũng là lớp khoa không xếp, và
              nó không nằm trong danh sách đề xuất nào cả.

              Đặt ngay dưới "Hình thức" vì đó là chỗ người dùng vừa trả lời "lớp
              này học kiểu gì" — câu tiếp theo tự nhiên là "vậy có xếp nó không".

              Bấm là ĂN NGAY, không đợi "Lưu": đây là một hành động riêng chứ
              không phải một ô của biểu mẫu, y như "Xóa lớp"/"Thêm buổi khác". */}
          {section && (
            <DrawerSection title={<>Có xếp lớp này không?<FieldTag level={fl.boQua} /></>} className={fieldRing(fl.boQua)}>
              <Label htmlFor="sec-bo-qua" className="text-sm font-normal">
                <Checkbox
                  id="sec-bo-qua"
                  checked={!!section.boQua}
                  disabled={loading}
                  onCheckedChange={(v) => doBoQua([section.sectionId], v === true)}
                />
                Bỏ qua lớp này — khoa không xếp
              </Label>
              {/* Lớp học chung là MỘT buổi dạy, bỏ qua nửa nhóm là vô nghĩa nên
                  backend kéo cả nhóm đi theo (domain/bo_qua.py: _lan_hoc_chung).
                  Phải nói trước, không thì bấm một lớp mà mất ba. */}
              {section.hocChungWith?.length > 0 && (
                <p className="text-muted-foreground text-xs">
                  Lớp này học chung một buổi với {section.hocChungWith.length} lớp khác — cả nhóm
                  sẽ được bỏ qua cùng.
                </p>
              )}
            </DrawerSection>
          )}

          <details className={fl.notes ? "rounded-xl border border-amber-500/35 bg-amber-500/[0.03]" : "rounded-xl border"} open={Boolean(fl.notes)}>
            <summary className="hover:bg-muted/60 cursor-pointer rounded-lg px-3 py-2 text-sm font-medium">
              Khác (tuần học, ngôn ngữ, yêu cầu khác, ghi chú, điều phối viên)<FieldTag level={fl.notes} />
            </summary>
            <div className="space-y-3 border-t px-3 py-3">
              <FormRow label="Tuần học">
                {(id) => <select id={id} className="w-full rounded-md border p-2" value={form.weekPattern} onChange={set("weekPattern")}>
                  <option value="all">Hằng tuần</option>
                  <option value="odd">Tuần lẻ</option>
                  <option value="even">Tuần chẵn</option>
                  {section?.weekPattern === "review" && <option value="review">Cần rà soát · {section.weekText}</option>}
                </select>}
              </FormRow>
              <FormRow label="Ngôn ngữ giảng dạy">
                {(id) => <Input id={id} value={form.language} onChange={set("language")} placeholder="Không bắt buộc" />}
              </FormRow>
              <FormRow label="Yêu cầu khác">
                {(id) => <Input id={id} value={form.otherRequirements} onChange={set("otherRequirements")} placeholder="Không bắt buộc" />}
              </FormRow>
              <FormRow label="Ghi chú">
                {(id) => <Input id={id} value={form.notes} onChange={set("notes")} placeholder="Không bắt buộc" />}
              </FormRow>
              <FormRow label="Điều phối viên">
                {(id) => <Input id={id} value={form.coordinatorOverride} onChange={set("coordinatorOverride")} placeholder="Tùy chọn" title="Để trống nếu dùng điều phối viên mặc định" />}
              </FormRow>
            </div>
          </details>
            </div>

            <div className="min-h-0 min-w-0 space-y-5 border-white/70 px-5 py-4 min-[1100px]:overflow-y-auto min-[1100px]:border-l">
              <DrawerSection title={<>Thời gian<FieldTag level={fl.time} /></>} className={fieldRing(fl.time)}>
                <Label htmlFor="sed-auto" className="text-sm font-normal">
                  <Checkbox
                    id="sed-auto"
                    checked={form.autoSchedule}
                    disabled={timeLocked}
                    onCheckedChange={(v) =>
                      setForm((f) => ({
                        ...f,
                        autoSchedule: v === true,
                        timeSource: v === true ? "auto" : "manual",
                        day: null, periodStart: null, periodEnd: null,
                      }))
                    }
                  />
                  Để hệ thống tự xếp giờ
                </Label>
                {form.autoSchedule && !hasDisplayedTime && (
                  <Notice tone="slate">
                    {testerMode
                      ? "Đang chờ xếp. Khi bấm Lưu (chế độ kiểm thử), hệ thống sẽ tự tìm và lưu một khung giờ trống phù hợp (dùng cả giờ rảnh sinh tự động); nếu chưa xếp được, lớp vẫn lưu ở trạng thái chờ xếp."
                      : "Đang chờ xếp. Khi bấm Lưu, hệ thống sẽ tự tìm và lưu một khung giờ trống phù hợp theo giờ rảnh đã xác nhận; nếu chưa xếp được, lớp vẫn lưu ở trạng thái chờ xếp."}
                  </Notice>
                )}
                {form.autoSchedule && hasDisplayedTime && (
                  <Notice tone={section?.timePreview ? "amber" : "emerald"}>
                    {section?.timePreview
                      ? "Giờ dự kiến do hệ thống xếp — chưa lưu thời khoá biểu."
                      : "Giờ đã lưu, nguồn gốc: Để hệ thống tự xếp giờ."}
                  </Notice>
                )}
                {!form.autoSchedule && section?.timeSource === "auto" && !timeLocked && (
                  <Notice tone="amber">
                    Chọn một dải giờ bên dưới sẽ thay giờ do hệ thống xếp bằng giờ nhập tay.
                  </Notice>
                )}
                {hasDisplayedTime && (form.autoSchedule || timeLocked) && (
                  <ClassTimeSlotPicker
                    numDays={numDays}
                    slotsPerDay={slotsPerDay}
                    duration={form.duration}
                    maxDayIndex={maxDayIndex}
                    disabled
                    conflictMap={diag.conflictMap}
                    value={{ day: form.day, periodStart: form.periodStart, periodEnd: form.periodEnd }}
                    onChange={() => {}}
                  />
                )}
                {!form.autoSchedule && !timeLocked && (
                  <ClassTimeSlotPicker
                    numDays={numDays}
                    slotsPerDay={slotsPerDay}
                    duration={form.duration}
                    maxDayIndex={maxDayIndex}
                    disabled={false}
                    conflictMap={diag.conflictMap}
                    value={hasDisplayedTime ? { day: form.day, periodStart: form.periodStart, periodEnd: form.periodEnd } : null}
                    onChange={(v) => setForm((f) => ({ ...f, day: v?.day ?? null, periodStart: v?.periodStart ?? null, periodEnd: v?.periodEnd ?? null }))}
                  />
                )}
                {timeLocked && section?.sectionChot && !section?.hocChungLockedBy && doBoChotSection && (
                  <Button type="button" variant="outline" size="sm" disabled={loading} onClick={() => doBoChotSection(section.sectionId)}>
                    Bỏ chốt để mở chọn giờ
                  </Button>
                )}
                {timeLocked && section?.hocChungLockedBy && (
                  <Notice tone="slate">Giờ bị khóa vì lớp học chung đã chốt; bạn vẫn có thể sửa thông tin khác.</Notice>
                )}
              </DrawerSection>
            </div>
          </DrawerBody>
          <DialogFooter className="shrink-0 flex-row flex-wrap items-center border-t px-5 py-3">
            {section && (
              <Button
                type="button"
                variant="outline"
                className="text-destructive min-[640px]:mr-auto"
                disabled={loading}
                onClick={handleDelete}
              >
                <Trash2 className="size-4" />
                Xóa lớp
              </Button>
            )}
            {section && (
              <Button type="button" variant="outline" disabled={loading} onClick={handleDuplicate}>
                <CopyPlus className="size-4" />
                Thêm buổi khác
              </Button>
            )}
            {/* "Hủy" ro rang canh "Lưu" - dua vao dau X goc tren hoac Esc de
                thoat la bat nguoi dung phai DOAN rang bo di thi khong ghi gi. */}
            {onReturnToSchedule && (
              <Button type="button" variant="outline" disabled={loading} onClick={() => { onClose(); onReturnToSchedule(); }}>
                ← Về Thời khóa biểu
              </Button>
            )}
            <Button type="button" variant="outline" disabled={loading} onClick={onClose}>
              Hủy
            </Button>
            <Button type="submit" disabled={loading}>
              {loading ? "Đang lưu…" : "Lưu"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
