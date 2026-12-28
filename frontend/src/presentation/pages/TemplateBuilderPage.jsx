import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRightCircle,
  Download,
  FileSpreadsheet,
  FolderOpen,
  Plus,
  RotateCcw,
  Sparkles,
  TriangleAlert,
  Upload,
} from "lucide-react";
import { useAppData } from "../../context/AppDataContext";
import { getRoleDefinition } from "../../constants/roles";
import * as scheduler from "../../services/schedulerService";
import TemplateSpreadsheet from "../template/TemplateSpreadsheet";
import {
  DEFAULT_SEMESTER_LABEL,
  TEMPLATE_COLUMNS,
  createBlankRows,
  createEmptyRow,
  hydrateRows,
  nextClassCode,
  rowHasContent,
  stripRowMeta,
} from "../template/templateColumns";
import { FilterSelect } from "@/components/shared/filter-select";
import { ListSearch } from "@/components/shared/list-search";
import { Notice } from "@/components/shared/notice";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

function draftStorageKey(userId) {
  return `vju_template_builder_draft_v1_${userId ?? "anon"}`;
}

function loadDraft(userId) {
  try {
    const raw = window.localStorage.getItem(draftStorageKey(userId));
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || !Array.isArray(parsed.rows)) return null;
    return {
      semesterLabel: parsed.semesterLabel || DEFAULT_SEMESTER_LABEL,
      rows: hydrateRows(parsed.rows),
    };
  } catch {
    return null;
  }
}

export default function TemplateBuilderPage({ role, currentUser, onOpenManualAfterImport }) {
  const { data, doImportCommit } = useAppData();
  const canManageData = Boolean(getRoleDefinition(role).canManageData);
  const fileInputRef = useRef(null);

  const initialDraft = useMemo(() => loadDraft(currentUser?.id), [currentUser?.id]);
  const [semesterLabel, setSemesterLabel] = useState(
    initialDraft?.semesterLabel ?? DEFAULT_SEMESTER_LABEL,
  );
  const [rows, setRows] = useState(() => initialDraft?.rows ?? createBlankRows(8));
  const [search, setSearch] = useState("");
  const [cohortFilter, setCohortFilter] = useState("");
  const [programFilter, setProgramFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [statusNote, setStatusNote] = useState(null);
  const [error, setError] = useState(null);

  // Hop thoai xac nhan 2 buoc khi Tro ly khoa day thang bang mau vao Du lieu hoc phan
  const [importPreview, setImportPreview] = useState(null);
  const [committing, setCommitting] = useState(false);

  // Tu dong luu nhap vao localStorage theo tai khoan de F5 khong mat du lieu dang go
  useEffect(() => {
    try {
      window.localStorage.setItem(
        draftStorageKey(currentUser?.id),
        JSON.stringify({ semesterLabel, rows: stripRowMeta(rows) }),
      );
    } catch {
      // Bo qua neu quota trinh duyet bi han che
    }
  }, [semesterLabel, rows, currentUser?.id]);

  const filledRows = useMemo(() => rows.filter(rowHasContent), [rows]);
  const totalCredits = useMemo(() => {
    let sum = 0;
    for (const r of filledRows) {
      const n = Number(String(r.credits || "").replace(",", "."));
      if (Number.isFinite(n) && n > 0) sum += n;
    }
    return sum;
  }, [filledRows]);

  const cohorts = useMemo(
    () => [...new Set(rows.map((r) => String(r.cohort || "").trim()).filter(Boolean))].sort().reverse(),
    [rows],
  );
  const programs = useMemo(
    () => [...new Set(rows.map((r) => String(r.program || "").trim()).filter(Boolean))].sort(),
    [rows],
  );

  const visibleIndices = useMemo(() => {
    const q = search.trim().toLowerCase();
    const out = [];
    rows.forEach((r, idx) => {
      if (cohortFilter && String(r.cohort || "").trim() !== cohortFilter) return;
      if (programFilter && String(r.program || "").trim() !== programFilter) return;
      if (q) {
        const hay = [r.courseCode, r.courseName, r.classCode, r.teacherName, r.program, r.cohort]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return;
      }
      out.push(idx);
    });
    return out;
  }, [rows, search, cohortFilter, programFilter]);

  const handleChangeCell = (rowIdx, key, value) => {
    setRows((prev) => prev.map((r, i) => (i === rowIdx ? { ...r, [key]: value } : r)));
  };

  const handlePasteMatrix = (startRowIdx, startColIdx, matrix) => {
    setRows((prev) => {
      const next = [...prev];
      const needed = startRowIdx + matrix.length;
      while (next.length < needed) {
        next.push(createEmptyRow());
      }
      matrix.forEach((line, rOff) => {
        const targetIdx = startRowIdx + rOff;
        const updated = { ...next[targetIdx] };
        line.forEach((val, cOff) => {
          const col = TEMPLATE_COLUMNS[startColIdx + cOff];
          if (col) updated[col.key] = val;
        });
        next[targetIdx] = updated;
      });
      return next;
    });
    setStatusNote(`Đã dán ${matrix.length} dòng từ clipboard vào bảng mẫu.`);
  };

  const handleAppendRow = () => {
    setRows((prev) => [...prev, createEmptyRow()]);
  };

  const handleDuplicateRow = (idx) => {
    setRows((prev) => {
      const src = prev[idx];
      if (!src) return prev;
      const copy = createEmptyRow({
        ...src,
        tt: "",
        classCode: nextClassCode(src.classCode),
      });
      return [...prev.slice(0, idx + 1), copy, ...prev.slice(idx + 1)];
    });
  };

  const handleAddCoTeacherRow = (idx) => {
    setRows((prev) => {
      const src = prev[idx] || {};
      const co = createEmptyRow({
        thu: src.thu || "",
        tietDau: src.tietDau || "",
        tietCuoi: src.tietCuoi || "",
        teacherOrg: src.teacherOrg || "Trường Đại học Việt Nhật",
        location: src.location || "",
        teachingMode: src.teachingMode || "",
        language: src.language || "",
      });
      return [...prev.slice(0, idx + 1), co, ...prev.slice(idx + 1)];
    });
  };

  const handleDeleteRow = (idx) => {
    setRows((prev) => {
      const next = prev.filter((_, i) => i !== idx);
      return next.length > 0 ? next : createBlankRows(5);
    });
  };

  const handleResetBlank = () => {
    if (filledRows.length > 0 && !window.confirm(`Xóa ${filledRows.length} dòng đang soạn để làm lại bảng trống?`)) {
      return;
    }
    setRows(createBlankRows(8));
    setSearch("");
    setCohortFilter("");
    setProgramFilter("");
    setError(null);
    setStatusNote("Đã đặt lại bảng mẫu trống.");
  };

  const handleLoadSamples = async () => {
    if (filledRows.length > 0 && !window.confirm("Thay bảng đang soạn bằng 6 dòng mẫu tham khảo chuẩn FATE?")) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const meta = await scheduler.getTemplateMeta();
      setRows(hydrateRows(meta.sampleRows));
      if (meta.defaultSemester) setSemesterLabel(meta.defaultSemester);
      setStatusNote("Đã nạp 6 dòng mẫu tham khảo (đủ trường hợp: PĐT điều phối, đồng giảng, tự xếp, ghép CTĐT). Bạn có thể sửa trực tiếp hoặc xuất .xlsx.");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleLoadFromCurrent = async (clearTimes) => {
    if (
      filledRows.length > 0 &&
      !window.confirm("Thay bảng đang soạn bằng dữ liệu học phần hiện tại của hệ thống?")
    ) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await scheduler.getTemplateFromCurrent(clearTimes);
      setRows(hydrateRows(res.rows));
      setStatusNote(
        clearTimes
          ? `Đã kéo ${res.count} dòng từ dữ liệu hiện tại và xóa trắng cột Thời gian để làm mẫu kỳ mới.`
          : `Đã kéo ${res.count} dòng từ dữ liệu hiện tại vào bảng mẫu.`,
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handlePickExistingFile = async (e) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    setBusy(true);
    setError(null);
    try {
      const res = await scheduler.parseTemplateFile(f);
      setRows(hydrateRows(res.rows));
      setStatusNote(
        `Đã mở ${res.rows.length} dòng từ “${res.fileName}” (sheet “${res.sheet}”) để bạn sửa trực tiếp trên bảng mẫu.`,
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleExportXlsx = async () => {
    setBusy(true);
    setError(null);
    try {
      const filename = await scheduler.exportTemplateXlsx(
        semesterLabel.trim() || DEFAULT_SEMESTER_LABEL,
        stripRowMeta(filledRows),
        false,
      );
      setStatusNote(
        filledRows.length > 0
          ? `Đã xuất file “${filename}” gồm ${filledRows.length} dòng theo đúng khuôn chuẩn 27 cột.`
          : `Bảng đang trống — đã xuất khuôn mẫu trắng “${filename}” để bạn tự điền trên Excel.`,
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleOpenImportPreview = async () => {
    if (filledRows.length === 0) {
      setError("Bảng mẫu đang trống — hãy nhập ít nhất 1 môn học trước khi đưa vào Dữ liệu học phần.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const preview = await scheduler.previewTemplateImport(
        semesterLabel.trim() || DEFAULT_SEMESTER_LABEL,
        stripRowMeta(filledRows),
      );
      setImportPreview(preview);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleCommitToSystem = async (mode) => {
    if (!importPreview?.importId) return;
    setCommitting(true);
    setError(null);
    try {
      await doImportCommit(mode, importPreview.importId);
      setImportPreview(null);
      setStatusNote(
        mode === "merge"
          ? "Đã gộp dữ liệu từ Mẫu thời khóa biểu vào Dữ liệu học phần."
          : "Đã nạp dữ liệu từ Mẫu thời khóa biểu vào Dữ liệu học phần.",
      );
      onOpenManualAfterImport?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setCommitting(false);
    }
  };

  const blankDownloadHref = `/api/manual/template/blank.xlsx?semester=${encodeURIComponent(
    semesterLabel.trim() || DEFAULT_SEMESTER_LABEL,
  )}`;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="glass-toolbar shrink-0 border-b">
        {/* Hang 1: Tieu de hoc ky + cac nut hanh dong xuat / tai khuon / nap he thong */}
        <div className="flex flex-wrap items-center gap-2 px-4 py-3 md:px-6">
          <div className="flex min-w-60 items-center gap-2">
            <FileSpreadsheet className="text-primary size-4 shrink-0" aria-hidden="true" />
            <Input
              aria-label="Tên học kỳ trên mẫu thời khóa biểu"
              value={semesterLabel}
              onChange={(e) => setSemesterLabel(e.target.value)}
              placeholder={DEFAULT_SEMESTER_LABEL}
              className="h-8 w-64 text-xs font-semibold"
            />
          </div>

          <span className="text-muted-foreground text-xs tabular-nums">
            <strong className="text-foreground">{filledRows.length}</strong> dòng có dữ liệu
            {totalCredits > 0 && (
              <>
                {" · "}
                <strong className="text-foreground">{totalCredits}</strong> tín chỉ
              </>
            )}
          </span>

          <div className="ml-auto flex flex-wrap items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept=".xlsx"
              className="sr-only"
              onChange={handlePickExistingFile}
            />
            <Button
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => fileInputRef.current?.click()}
              title="Mở một file .xlsx có sẵn từ máy (kể cả file .luoi.xlsx) vào bảng mẫu để sửa tiếp"
            >
              <FolderOpen className="size-4" />
              Mở file .xlsx
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={handleLoadSamples}
              title="Nạp 6 dòng mẫu tham khảo chuẩn khuôn Giảng dạy cho FATE & BJS"
            >
              <Sparkles className="size-4" />
              Nạp mẫu ví dụ
            </Button>
            {data?.classes?.length > 0 && (
              <Button
                variant="outline"
                size="sm"
                disabled={busy}
                onClick={() => handleLoadFromCurrent(true)}
                title="Kéo danh sách môn hiện có sang bảng mẫu và xóa trắng cột Thứ/Tiết để lập kỳ mới"
              >
                <Upload className="size-4" />
                Lấy khung từ lịch hiện tại
              </Button>
            )}
            <Button variant="outline" size="sm" asChild>
              <a href={blankDownloadHref} download="Mau-TKB-Trong.xlsx">
                <Download className="size-4" />
                Tải khuôn trống (.xlsx)
              </a>
            </Button>
            <Button size="sm" disabled={busy} onClick={handleExportXlsx}>
              <Download className="size-4" />
              {busy ? "Đang xử lý…" : filledRows.length > 0 ? `Xuất file .xlsx (${filledRows.length} dòng)` : "Xuất file .xlsx"}
            </Button>
            {canManageData && (
              <Button
                variant="secondary"
                size="sm"
                disabled={busy || filledRows.length === 0}
                onClick={handleOpenImportPreview}
                title="Đẩy thẳng bảng đang soạn vào bước Xem trước của Dữ liệu học phần"
              >
                <ArrowRightCircle className="size-4" />
                Đưa vào Dữ liệu học phần
              </Button>
            )}
          </div>
        </div>

        {/* Hang 2: Tim kiem, loc nhanh, them dong & ghi chu huong dan */}
        <div className="flex flex-wrap items-center gap-2 border-t px-4 py-2 md:px-6">
          <ListSearch
            value={search}
            onChange={setSearch}
            placeholder="Tìm mã HP, tên môn, mã lớp, GV..."
            className="w-full sm:w-60"
          />
          <FilterSelect
            label="Mọi khóa"
            searchable
            value={cohortFilter || null}
            options={cohorts}
            onChange={(v) => setCohortFilter(v ?? "")}
          />
          <FilterSelect
            label="Mọi CTĐT"
            searchable
            value={programFilter || null}
            options={programs}
            onChange={(v) => setProgramFilter(v ?? "")}
          />
          <Button variant="outline" size="sm" onClick={handleAppendRow}>
            <Plus className="size-4" />
            Thêm dòng
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="text-muted-foreground hover:text-destructive"
            onClick={handleResetBlank}
          >
            <RotateCcw className="size-3.5" />
            Đặt lại bảng trống
          </Button>
          <span className="text-muted-foreground ml-auto hidden text-[11px] xl:inline">
            Gõ trực tiếp hoặc dán nhiều dòng từ Excel (Ctrl+V) · Nháp tự lưu trên trình duyệt · Không sửa gì cứ bấm “Tải khuôn trống (.xlsx)”.
          </span>
        </div>
      </div>

      {(error || statusNote) && (
        <div className="shrink-0 space-y-2 px-4 pt-2.5 md:px-6">
          {error && (
            <Notice tone="red" icon={TriangleAlert}>
              {error}
            </Notice>
          )}
          {statusNote && !error && (
            <Notice tone="blue">{statusNote}</Notice>
          )}
        </div>
      )}

      <TemplateSpreadsheet
        rows={rows}
        visibleIndices={visibleIndices}
        semesterLabel={semesterLabel}
        onChangeCell={handleChangeCell}
        onPasteMatrix={handlePasteMatrix}
        onDuplicateRow={handleDuplicateRow}
        onAddCoTeacherRow={handleAddCoTeacherRow}
        onDeleteRow={handleDeleteRow}
        onAppendRow={handleAppendRow}
      />

      {/* Dialog xem truoc 2 buoc khi Tro ly khoa dua thang bang mau vao he thong */}
      <Dialog open={Boolean(importPreview)} onOpenChange={(o) => !o && setImportPreview(null)}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Đưa bảng mẫu vào Dữ liệu học phần</DialogTitle>
            <DialogDescription>
              Kiểm tra số liệu trước khi ghi vào dữ liệu đang xếp của hệ thống.
            </DialogDescription>
          </DialogHeader>

          {importPreview?.summary && (
            <div className="space-y-3 text-sm">
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {[
                  { label: "Lớp", val: importPreview.summary.soLopDungDuoc },
                  { label: "Học phần", val: importPreview.summary.soHocPhan },
                  { label: "Giảng viên", val: importPreview.summary.soGiangVien },
                  { label: "CTĐT", val: importPreview.summary.soChuongTrinh },
                ].map((item) => (
                  <div key={item.label} className="bg-muted/40 rounded-lg border p-2.5">
                    <p className="text-muted-foreground text-xs">{item.label}</p>
                    <p className="text-lg font-semibold tabular-nums">{item.val}</p>
                  </div>
                ))}
              </div>
              <p className="text-muted-foreground text-xs">
                {importPreview.summary.soLopDaCoGio} lớp đã có giờ cụ thể ·{" "}
                {importPreview.summary.soLopChuaCoGio} lớp chưa có giờ (để hệ thống tự xếp).
              </p>
              {importPreview.mergePreview && (
                <Notice tone="blue">
                  <strong>Gộp thêm</strong> giữ dữ liệu hiện có, thêm{" "}
                  {importPreview.mergePreview.soLopThem} buổi và bỏ qua{" "}
                  {importPreview.mergePreview.soLopTrung} buổi trùng.
                </Notice>
              )}
              <Notice tone="red" icon={TriangleAlert}>
                <strong>Thay thế</strong> sẽ xóa toàn bộ {importPreview.existingCount} buổi hiện có và nạp{" "}
                {importPreview.summary.soLopDungDuoc} buổi từ bảng mẫu.
              </Notice>
            </div>
          )}

          <DialogFooter className="flex-wrap gap-2">
            <Button variant="outline" disabled={committing} onClick={() => setImportPreview(null)}>
              Hủy
            </Button>
            <Button
              variant="outline"
              disabled={committing}
              onClick={() => handleCommitToSystem("merge")}
            >
              {committing ? "Đang nạp…" : "Gộp thêm"}
            </Button>
            <Button
              variant="destructive"
              disabled={committing}
              onClick={() => handleCommitToSystem("replace")}
            >
              {committing ? "Đang nạp…" : "Thay thế & nạp mới"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
