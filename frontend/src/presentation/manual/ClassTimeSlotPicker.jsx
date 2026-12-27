import { DAY_LABELS } from "../../adapters/dayPeriod";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

// Picker gio CHOT cho 1 LOP - khac SubmissionWindowGrid (chon nhieu ngay/nhieu o
// roi rac cho "khung gio ranh cua GV"): o day 1 lop = DUNG 1 Thu + 1 khoang Tiet
// LIEN TUC, dai dung "So tiet / buoi". value: {day, periodStart, periodEnd} | null.
export default function ClassTimeSlotPicker({
  numDays,
  slotsPerDay,
  duration,
  maxDayIndex,
  value,
  onChange,
  disabled,
  conflictMap = null,
}) {
  const days = Array.from({ length: numDays }, (_, day) => ({
    day,
    label: DAY_LABELS[day] || `Ngày ${day + 1}`,
  }));
  const periods = Array.from({ length: slotsPerDay }, (_, i) => i + 1);
  const length = Number(duration);
  const validDuration = Number.isInteger(length) && length > 0 && length <= slotsPerDay;
  const lastAllowedDay = Math.min(numDays - 1, maxDayIndex ?? numDays - 1);
  const selectedLength = value == null ? 0 : value.periodEnd - value.periodStart + 1;
  const hasConflicts = Boolean(conflictMap && Object.keys(conflictMap).length > 0);
  const selectedOutsideRules = value != null && (
    value.day < 0
    || value.day >= numDays
    || value.day > lastAllowedDay
    || value.periodStart < 1
    || value.periodEnd > slotsPerDay
    || selectedLength !== length
  );

  const selectStart = (day, periodStart) => {
    if (disabled || !validDuration || day > lastAllowedDay || periodStart + length - 1 > slotsPerDay) return;
    onChange({ day, periodStart, periodEnd: periodStart + length - 1 });
  };

  const clear = () => onChange(null);

  return (
    <div className="bg-muted/30 space-y-2.5 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[10.5px]">
        <span className="text-muted-foreground inline-flex items-center gap-1 whitespace-nowrap">
          <span className="size-3 rounded-[3px] border border-slate-300 bg-white dark:border-slate-600 dark:bg-slate-900" aria-hidden="true" />
          Trống
        </span>
        <span className="text-muted-foreground inline-flex items-center gap-1 whitespace-nowrap">
          <span className="availability-glass-available size-3 rounded-[3px] border" aria-hidden="true" />
          Đã chọn
        </span>
        {hasConflicts && (
          <>
            <span className="text-muted-foreground inline-flex items-center gap-1 whitespace-nowrap">
              <span className="size-3 rounded-[3px] border border-red-500/35 bg-red-500/12" aria-hidden="true" />
              Trùng GV
            </span>
            <span className="text-muted-foreground inline-flex items-center gap-1 whitespace-nowrap">
              <span className="size-3 rounded-[3px] border border-amber-500/35 bg-amber-500/12" aria-hidden="true" />
              Trùng SV
            </span>
          </>
        )}
        <span className="text-muted-foreground inline-flex items-center gap-1 whitespace-nowrap">
          <span className="size-3 rounded-[3px] border border-slate-400/70 bg-slate-200/90" aria-hidden="true" />
          Khóa
        </span>
      </div>

      <div className="overflow-x-auto">
        <div
          className="availability-glass-grid liquid-data-grid grid overflow-hidden rounded-lg border"
          style={{ gridTemplateColumns: `2.9rem repeat(${numDays}, minmax(2rem, 1fr))` }}
        >
          <div className="availability-glass-header text-muted-foreground border-b px-1.5 py-1.5 text-[11px] font-semibold">
            Tiết
          </div>
          {days.map(({ day, label }) => (
            <div
              key={day}
              className={cn(
                "availability-glass-header text-muted-foreground border-b border-l px-0.5 py-1.5 text-center text-[11px] font-semibold",
                day > lastAllowedDay && "bg-slate-200/60 opacity-60",
              )}
              title={day > lastAllowedDay ? `${label} nằm ngoài giới hạn chọn tay của nhóm giảng viên` : label}
            >
              {label.replace("Thứ ", "T").replace("Chủ nhật", "CN")}
            </div>
          ))}

          {periods.map((period) => (
            <div key={period} className="contents">
              <div className="availability-glass-header text-muted-foreground border-b px-1.5 py-1 text-left text-[10.5px] tabular-nums">
                T{period}
              </div>
              {days.map(({ day, label }) => {
                const selected = value != null
                  && value.day === day
                  && period >= value.periodStart
                  && period <= value.periodEnd;
                const invalidStart = !validDuration
                  || day > lastAllowedDay
                  || period + length - 1 > slotsPerDay;
                const conflict = conflictMap?.[`${day}-${period}`] ?? null;
                const locked = disabled || invalidStart;
                const baseReason = !validDuration
                  ? "Số tiết / buổi không hợp lệ"
                  : day > lastAllowedDay
                    ? `${label} nằm ngoài giới hạn chọn tay của nhóm giảng viên`
                    : period + length - 1 > slotsPerDay
                      ? `Không đủ ${length} tiết liên tiếp trong ngày`
                      : disabled
                        ? "Giờ của lớp đã chốt, chỉ có thể xem"
                        : `Chọn ${label}, tiết ${period}–${period + length - 1}`;
                const reason = conflict ? `${baseReason} · ${conflict.reason}` : baseReason;
                return (
                  <button
                    key={day}
                    type="button"
                    disabled={locked}
                    aria-label={`${label} tiết ${period}: ${reason}`}
                    aria-pressed={selected}
                    title={reason}
                    onClick={() => selectStart(day, period)}
                    className={cn(
                      "availability-glass-cell flex h-7 items-center justify-center border-b border-l text-[10px] transition-colors",
                      selected && !conflict && "availability-glass-available font-semibold",
                      selected && conflict?.kind === "teacher" && "bg-red-500/20 font-semibold text-red-800 ring-1 ring-inset ring-red-500/45",
                      selected && conflict?.kind === "student" && "bg-amber-500/20 font-semibold text-amber-800 ring-1 ring-inset ring-amber-500/45",
                      !selected && conflict?.kind === "teacher" && "bg-red-500/10 text-red-600/80 ring-1 ring-inset ring-red-500/20",
                      !selected && conflict?.kind === "student" && "bg-amber-500/10 text-amber-700/80 ring-1 ring-inset ring-amber-500/20",
                      invalidStart && !selected && "cursor-not-allowed bg-slate-200/60 opacity-50",
                      !locked && !selected && !conflict && "hover:bg-emerald-50/70",
                      disabled && !selected && "cursor-default",
                    )}
                  >
                    {selected ? (conflict ? "!" : "•") : conflict ? "×" : ""}
                  </button>
                );
              })}
            </div>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className={cn("text-xs", selectedOutsideRules ? "text-amber-700" : "text-muted-foreground")}>
          {!validDuration
            ? "Nhập Số tiết / buổi hợp lệ trước khi chọn giờ."
            : value == null
              ? `Bấm một ô để chọn đủ ${length} tiết liên tiếp trong cùng ngày.`
              : value.day >= 0 && value.day < numDays
                ? `${selectedOutsideRules ? "Giờ gốc: " : "Đã chọn: "}${days[value.day].label}, tiết ${value.periodStart}–${value.periodEnd}${selectedOutsideRules ? " (ngoài quy tắc chọn tay hiện tại)" : ""}`
                : `Giờ gốc: ngày ${value.day + 1}, tiết ${value.periodStart}–${value.periodEnd} (ngoài khung lịch hiện tại)`}
        </span>
        {value && !disabled && (
          <Button type="button" variant="ghost" size="sm" onClick={clear}>
            Xóa giờ
          </Button>
        )}
      </div>
    </div>
  );
}
