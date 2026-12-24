import { useState } from "react";
import { moTa } from "@/adapters/phamVi";
import { slotRangeLabel } from "@/adapters/crossConflictAnalysis";

const labels = {
  lost: "Mất giờ", added: "Xếp mới", moved: "Đổi giờ", replaced: "Đổi giảng viên",
  waiting: "Chờ xếp", missingTeachers: "Thiếu giảng viên",
};
const phases = { automatic: "Xếp tự động", guest: "Xếp thỉnh giảng", resident: "Ghép cơ hữu" };
const reasons = {
  MISSING_TEACHER: "Chưa phân công giảng viên", NO_CONFIRMED_WINDOW: "Thiếu giờ đã xác nhận",
  NO_VALID_WINDOW: "Thiếu khung giờ phù hợp", SHARED_SESSION: "Giờ học chung chưa phù hợp",
  INVALID_MANUAL_TIME: "Giờ chốt tay không hợp lệ", NEXT_PHASE: "Chờ bước ghép cơ hữu",
  STUDENT_CONFLICT: "Trùng giờ sinh viên", CONSTRAINTS: "Vướng ràng buộc xếp lịch",
};

function conflictLine(before, after) {
  return [["teachers", "GV"], ["students", "sinh viên"], ["rooms", "tiết vượt số phòng"],
    ["campuses", "ngày dạy khác cơ sở"]].map(([key, title]) =>
    `${title} ${before[key]} → ${after[key]}`).join(" · ");
}

function saveMessage(report, canManageData) {
  if (report.testerMode) return "Chế độ kiểm thử · Kết quả chỉ để xem.";
  if (!report.canSave) return "Chưa thể lưu. Hủy đề xuất để sửa dữ liệu rồi xếp lại.";
  if (!canManageData) return "Trợ lý khoa có quyền ghi lịch chính thức.";
  if (report.phase === "guest") return "Hãy ghép cơ hữu trước khi lưu toàn bộ lịch.";
  if (report.waiting.length || report.missingTeachers.length || Object.values(report.conflicts).some(Boolean)) {
    return "Có thể lưu theo quy trình từng bước. Cần rà soát các buổi còn vướng trước khi ghi.";
  }
  return "Có thể lưu thời khóa biểu.";
}

export default function ScheduleComparison({ report, canManageData, data }) {
  const [selected, setSelected] = useState(null);
  if (!report) return null;
  const difference = report.beforePlaced - report.placed;
  const ids = new Set(report[selected] ?? []);
  const teachers = new Map((data?.teachers ?? []).map((t) => [t.id, t.name]));
  const names = (list) => list.map((id) => teachers.get(id) ?? `#${id}`).join(", ");
  const time = (slot, duration) => slot == null ? "Chưa có giờ"
    : slotRangeLabel(slot, duration ?? 1, data?.slotsPerDay ?? 13);
  return (
    <section aria-label="So sánh kết quả" className="space-y-2 rounded-xl border bg-background/70 p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <strong>{phases[report.phase]} · {moTa(report.scope)} · {report.solverStatus}</strong>
        <span>{report.beforePlaced} → <strong>{report.placed}/{report.total}</strong> buổi có giờ</span>
      </div>
      {difference > 0 && <p role="alert" className="rounded-lg bg-red-500/10 p-2 font-semibold text-red-700 dark:text-red-300">
        Giảm {difference} buổi có giờ so với trước khi chạy. Có {report.lost.length} buổi mất giờ trong phương án này.
      </p>}
      <p>{saveMessage(report, canManageData)}</p>
      <div className="flex flex-wrap gap-1.5">
        {Object.entries(labels).map(([key, label]) => (
          <button key={key} type="button" aria-pressed={selected === key} disabled={!report[key].length}
            className="rounded-md border px-2 py-1 text-xs enabled:hover:bg-muted disabled:opacity-60 aria-pressed:bg-primary aria-pressed:text-primary-foreground"
            onClick={() => setSelected(selected === key ? null : key)}>
            {label} ({report[key].length})
          </button>
        ))}
      </div>
      {ids.size > 0 && <ul className="max-h-52 divide-y overflow-auto" aria-label={labels[selected]}>
        {report.changes.filter((row) => ids.has(row.sectionId)).map((row) => (
          <li className="py-2 text-xs" key={row.sectionId}>
            <strong>{row.classCode} #{row.sectionId} · {row.courseName}</strong>
            <div>{time(row.fromSlot, row.duration)} → {time(row.toSlot, row.duration)}</div>
            {selected === "replaced" && <div>{names(row.fromTeacherIds)} → {names(row.toTeacherIds)}</div>}
            {row.reason && <div>{reasons[row.reason] ?? "Xem chi tiết trong hộp thư vấn đề."}</div>}
          </li>
        ))}
      </ul>}
      <p className="text-muted-foreground text-xs">Xung đột liên quan đến phạm vi xếp · {conflictLine(report.beforeConflicts, report.conflicts)}</p>
      {[report.beforeOutsideConflicts, report.outsideConflicts].some((counts) => Object.values(counts).some(Boolean)) &&
        <p className="text-xs">Riêng ngoài phạm vi · {conflictLine(report.beforeOutsideConflicts, report.outsideConflicts)}</p>}
    </section>
  );
}
