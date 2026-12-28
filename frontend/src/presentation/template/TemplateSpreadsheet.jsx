import { useRef } from "react";
import { Copy, Trash2, UserPlus } from "lucide-react";
import {
  DATALIST_OPTIONS,
  TEMPLATE_COLUMNS,
  isCoTeacherRow,
  parseClipboardTsv,
  shortSemesterLabel,
} from "./templateColumns";
import { cn } from "@/lib/utils";

const STICKY_ACTION_W = 84;
const STICKY_LEFT = [
  STICKY_ACTION_W,
  STICKY_ACTION_W + TEMPLATE_COLUMNS[0].width,
  STICKY_ACTION_W + TEMPLATE_COLUMNS[0].width + TEMPLATE_COLUMNS[1].width,
];

function stickyStyle(colIndex) {
  if (colIndex === 0) return { left: STICKY_LEFT[0], minWidth: TEMPLATE_COLUMNS[0].width, width: TEMPLATE_COLUMNS[0].width };
  if (colIndex === 1) return { left: STICKY_LEFT[1], minWidth: TEMPLATE_COLUMNS[1].width, width: TEMPLATE_COLUMNS[1].width };
  if (colIndex === 2) return { left: STICKY_LEFT[2], minWidth: TEMPLATE_COLUMNS[2].width, width: TEMPLATE_COLUMNS[2].width };
  return { minWidth: TEMPLATE_COLUMNS[colIndex].width, width: TEMPLATE_COLUMNS[colIndex].width };
}

/**
 * Bang soan thao truc tiep kieu Excel 27 cot (A..AA) cho trang "Mau thoi khoa bieu".
 * Ho tro go truc tiep tung o, phim Enter/Arrow chuyen hang, Ctrl+V dan vung tu Excel,
 * va 3 thao tac dong nhanh (nhan ban, them dong giang, xoa dong).
 */
export default function TemplateSpreadsheet({
  rows,
  visibleIndices,
  semesterLabel,
  onChangeCell,
  onPasteMatrix,
  onDuplicateRow,
  onAddCoTeacherRow,
  onDeleteRow,
  onAppendRow,
}) {
  const tableRef = useRef(null);
  const semShort = shortSemesterLabel(semesterLabel);

  const focusCell = (visPos, colIdx) => {
    const el = tableRef.current?.querySelector(
      `[data-tpl-row="${visPos}"][data-tpl-col="${colIdx}"]`,
    );
    if (el) {
      el.focus();
      if (typeof el.select === "function") el.select();
    }
  };

  const handleKeyDown = (e, visPos, colIdx) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (visPos + 1 < visibleIndices.length) {
        focusCell(visPos + 1, colIdx);
      } else {
        onAppendRow?.();
        setTimeout(() => focusCell(visPos + 1, colIdx), 20);
      }
    } else if (e.key === "ArrowDown" && !e.altKey) {
      if (visPos + 1 < visibleIndices.length) {
        e.preventDefault();
        focusCell(visPos + 1, colIdx);
      }
    } else if (e.key === "ArrowUp" && !e.altKey) {
      if (visPos > 0) {
        e.preventDefault();
        focusCell(visPos - 1, colIdx);
      }
    }
  };

  const handlePaste = (e, actualRowIdx, colIdx) => {
    const text = e.clipboardData?.getData("text/plain") ?? "";
    if (!text.includes("\t") && !text.includes("\n")) return;
    const matrix = parseClipboardTsv(text);
    if (matrix.length === 1 && matrix[0].length === 1) return;
    e.preventDefault();
    onPasteMatrix?.(actualRowIdx, colIdx, matrix);
  };

  const headCellClass =
    "border border-border/80 bg-muted/95 px-1.5 py-1 text-center text-[11px] font-semibold text-foreground align-middle";

  return (
    <div className="relative min-h-0 flex-1 overflow-auto bg-background">
      {/* Datalist dung chung cho cac cot goi y chuan */}
      {Object.entries(DATALIST_OPTIONS).map(([id, items]) => (
        <datalist key={id} id={id}>
          {items.map((opt) => (
            <option key={opt} value={opt} />
          ))}
        </datalist>
      ))}

      <table
        ref={tableRef}
        className="w-max border-collapse text-xs"
        aria-label="Bảng soạn thảo mẫu thời khóa biểu 27 cột"
      >
        <thead className="sticky top-0 z-20 shadow-xs">
          {/* Hang chu cai cot Excel (A..AA) */}
          <tr>
            <th
              rowSpan={3}
              style={{ left: 0, minWidth: STICKY_ACTION_W, width: STICKY_ACTION_W }}
              className={cn(headCellClass, "sticky z-30 bg-muted")}
            >
              Thao tác
            </th>
            {TEMPLATE_COLUMNS.map((col, idx) => (
              <th
                key={`let-${col.key}`}
                style={stickyStyle(idx)}
                className={cn(
                  "border border-border/70 bg-muted/80 px-1 py-0.5 text-center font-mono text-[10px] font-medium text-muted-foreground",
                  idx < 3 && "sticky z-30 bg-muted",
                )}
              >
                {col.col}
              </th>
            ))}
          </tr>

          {/* Tang tieu de nhom (tuong ung dong 5-6 Excel) */}
          <tr>
            <th rowSpan={2} style={stickyStyle(0)} className={cn(headCellClass, "sticky z-30 bg-muted")}>TT</th>
            <th rowSpan={2} style={stickyStyle(1)} className={cn(headCellClass, "sticky z-30 bg-muted")}>Mã học phần</th>
            <th rowSpan={2} style={stickyStyle(2)} className={cn(headCellClass, "sticky z-30 bg-muted shadow-[2px_0_4px_-2px_rgba(0,0,0,0.12)]")}>Tên học phần</th>
            <th rowSpan={2} style={stickyStyle(3)} className={headCellClass}>Số tín chỉ</th>
            <th rowSpan={2} style={stickyStyle(4)} className={headCellClass}>Mã lớp học phần</th>
            <th rowSpan={2} style={stickyStyle(5)} className={cn(headCellClass, "text-red-700 dark:text-red-400")}>Số tiết</th>
            <th colSpan={2} className={headCellClass}>Phân bổ TC</th>
            <th rowSpan={2} style={stickyStyle(8)} className={headCellClass}>Khóa</th>
            <th rowSpan={2} style={stickyStyle(9)} className={headCellClass}>CTĐT</th>
            <th rowSpan={2} style={stickyStyle(10)} className={headCellClass}>Số SV dự kiến</th>
            <th colSpan={3} className={cn(headCellClass, "bg-emerald-500/15")}>Thời gian</th>
            <th colSpan={5} className={cn(headCellClass, "bg-blue-500/15")}>{semShort}</th>
            <th colSpan={2} className={headCellClass}>Số giờ dạy</th>
            <th rowSpan={2} style={stickyStyle(21)} className={headCellClass}>Địa điểm</th>
            <th rowSpan={2} style={stickyStyle(22)} className={headCellClass}>Hình thức</th>
            <th rowSpan={2} style={stickyStyle(23)} className={headCellClass}>Ngôn ngữ</th>
            <th rowSpan={2} style={stickyStyle(24)} className={headCellClass}>Yêu cầu khác</th>
            <th rowSpan={2} style={stickyStyle(25)} className={headCellClass}>Ghi chú</th>
            <th rowSpan={2} style={stickyStyle(26)} className={headCellClass}>GV điều phối HP</th>
          </tr>

          {/* Tang tieu de cot la (tuong ung dong 7 Excel) */}
          <tr>
            <th style={stickyStyle(6)} className={headCellClass}>Lý thuyết</th>
            <th style={stickyStyle(7)} className={headCellClass}>Thực hành</th>
            <th style={stickyStyle(11)} className={cn(headCellClass, "bg-emerald-500/10")}>Thứ</th>
            <th style={stickyStyle(12)} className={cn(headCellClass, "bg-emerald-500/10")}>Tiết đầu</th>
            <th style={stickyStyle(13)} className={cn(headCellClass, "bg-emerald-500/10")}>Tiết cuối</th>
            <th style={stickyStyle(14)} className={cn(headCellClass, "bg-blue-500/10")}>Học hàm, HV</th>
            <th style={stickyStyle(15)} className={cn(headCellClass, "bg-blue-500/10")}>Họ và tên</th>
            <th style={stickyStyle(16)} className={cn(headCellClass, "bg-blue-500/10")}>Cơ quan công tác</th>
            <th style={stickyStyle(17)} className={cn(headCellClass, "bg-blue-500/10")}>Email</th>
            <th style={stickyStyle(18)} className={cn(headCellClass, "bg-blue-500/10")}>Số điện thoại</th>
            <th style={stickyStyle(19)} className={headCellClass}>Lý thuyết</th>
            <th style={stickyStyle(20)} className={headCellClass}>Thực hành</th>
          </tr>
        </thead>

        <tbody>
          {visibleIndices.length === 0 ? (
            <tr>
              <td colSpan={TEMPLATE_COLUMNS.length + 1} className="text-muted-foreground p-6 text-center text-sm">
                Không có dòng nào khớp bộ lọc hiện tại.
              </td>
            </tr>
          ) : (
            visibleIndices.map((actualIdx, visPos) => {
              const row = rows[actualIdx];
              const coTeacher = isCoTeacherRow(row);
              return (
                <tr
                  key={row._uid}
                  className={cn(
                    "group hover:bg-muted/35",
                    coTeacher && "bg-blue-500/5",
                  )}
                >
                  <td
                    style={{ left: 0, minWidth: STICKY_ACTION_W, width: STICKY_ACTION_W }}
                    className="sticky z-10 border border-border/60 bg-background px-1 py-0.5 text-center group-hover:bg-muted/50"
                  >
                    <div className="flex items-center justify-center gap-0.5">
                      <span className="text-muted-foreground mr-0.5 w-5 text-[10px] tabular-nums">
                        {actualIdx + 1}
                      </span>
                      <button
                        type="button"
                        onClick={() => onDuplicateRow?.(actualIdx)}
                        title="Nhân bản lớp (tự tăng mã lớp)"
                        aria-label={`Nhân bản dòng ${actualIdx + 1}`}
                        className="text-muted-foreground hover:bg-muted hover:text-foreground rounded p-1"
                      >
                        <Copy className="size-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => onAddCoTeacherRow?.(actualIdx)}
                        title="Thêm dòng GV đồng giảng ngay dưới"
                        aria-label={`Thêm đồng giảng dưới dòng ${actualIdx + 1}`}
                        className="text-muted-foreground hover:bg-muted hover:text-foreground rounded p-1"
                      >
                        <UserPlus className="size-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => onDeleteRow?.(actualIdx)}
                        title="Xóa dòng này"
                        aria-label={`Xóa dòng ${actualIdx + 1}`}
                        className="text-muted-foreground hover:bg-destructive/15 hover:text-destructive rounded p-1"
                      >
                        <Trash2 className="size-3" />
                      </button>
                    </div>
                  </td>

                  {TEMPLATE_COLUMNS.map((col, colIdx) => {
                    const val = row[col.key] ?? "";
                    const isSticky = colIdx < 3;
                    const showCoBadge = coTeacher && col.key === "courseName";
                    return (
                      <td
                        key={col.key}
                        style={stickyStyle(colIdx)}
                        className={cn(
                          "border border-border/60 p-0 align-middle",
                          isSticky && "sticky z-10 bg-background group-hover:bg-muted/50",
                          colIdx === 2 && "shadow-[2px_0_4px_-2px_rgba(0,0,0,0.12)]",
                          col.group === "time" && "bg-emerald-500/[0.03]",
                          col.group === "teacher" && "bg-blue-500/[0.03]",
                        )}
                      >
                        <input
                          type="text"
                          value={val}
                          list={col.list}
                          data-tpl-row={visPos}
                          data-tpl-col={colIdx}
                          aria-label={`${col.label} dòng ${actualIdx + 1}`}
                          placeholder={showCoBadge ? "↳ đồng giảng lớp trên" : (actualIdx === 0 ? col.placeholder : "")}
                          onChange={(e) => onChangeCell?.(actualIdx, col.key, e.target.value)}
                          onKeyDown={(e) => handleKeyDown(e, visPos, colIdx)}
                          onPaste={(e) => handlePaste(e, actualIdx, colIdx)}
                          className={cn(
                            "h-8 w-full bg-transparent px-1.5 text-xs outline-none focus:bg-primary/5 focus:ring-1 focus:ring-inset focus:ring-primary/60",
                            col.align === "center" && "text-center",
                            col.key === "soTiet" && val && "font-semibold text-red-700 dark:text-red-400",
                            showCoBadge && "italic placeholder:text-blue-600/70",
                          )}
                        />
                      </td>
                    );
                  })}
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}
