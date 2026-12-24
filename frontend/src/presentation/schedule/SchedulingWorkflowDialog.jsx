import { TriangleAlert } from "lucide-react";
import PhamViXepPanel from "./PhamViXepPanel";
import ScheduleComparison from "./ScheduleComparison";
import ScheduleReadiness from "./ScheduleReadiness";
import WorkflowStrip from "./WorkflowStrip";
import { Notice } from "@/components/shared/notice";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export default function SchedulingWorkflowDialog({
  comparison, canManageData, readinessMode, onFix, onRunAutomatic, previewPending,
  open,
  onOpenChange,
  data,
  phamVi,
  onPhamViChange,
  ketQuaPhamVi,
  steps,
  canEdit,
  loading,
  error,
  problemInbox,
  lockedProgram,
  autoReplaceTeachers = false,
  onAutoReplaceTeachersChange,
  autoRepairImportedConflicts = false,
  onAutoRepairImportedConflictsChange,
  importedRepairTestMode = false,
  strictResidentMerge = false,
  onStrictResidentMergeChange,
}) {
  const automatic = readinessMode === "automatic";
  const workflow = (ready) => automatic ? null : (
    <WorkflowStrip steps={ready ? steps : steps.map((step) => ({ ...step, disabled: true }))} canEdit={canEdit} loading={loading} />
  );
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="schedule-workflow-glass top-[46%] flex h-[min(600px,calc(100dvh-2rem))] w-[min(1000px,calc(100vw-2rem))] max-w-none flex-col gap-0 overflow-hidden p-0">
        <DialogHeader className="shrink-0 border-b px-5 py-3 pr-12">
          <DialogTitle className="text-xl">{automatic ? "Kiểm tra trước khi xếp tự động" : "Quy trình xếp lịch"}</DialogTitle>
          <DialogDescription>
            Chọn phạm vi và kiểm tra dữ liệu. Mở cửa sổ này không tự chạy solver và không tự lưu lịch.
          </DialogDescription>
        </DialogHeader>
        <div className="grid min-h-0 flex-1 grid-cols-1 items-start gap-3 overflow-y-auto p-3 min-[720px]:grid-cols-[minmax(0,2.25fr)_minmax(230px,0.75fr)] min-[720px]:items-stretch">
          <div className="min-w-0 space-y-3">
            <PhamViXepPanel
              data={data}
              phamVi={phamVi}
              onChange={onPhamViChange}
              disabled={loading || !canEdit}
              ketQuaPhamVi={ketQuaPhamVi}
              lockedProgram={lockedProgram}
            />
            {!automatic && <ScheduleComparison report={comparison} data={data} canManageData={canManageData} />}
            {!automatic && <>
            <label className="flex items-start gap-2 rounded-lg border bg-muted/30 p-3 text-sm">
              <input type="checkbox" checked={autoReplaceTeachers} disabled={loading || !canEdit}
                onChange={(event) => onAutoReplaceTeachersChange?.(event.target.checked)} className="mt-1" />
              <span><strong>Tự động thay giảng viên khi trùng lịch</strong>
                <span className="mt-1 block text-xs text-muted-foreground">Sau khi ghép cơ hữu, ưu tiên giữ giờ. Nếu cần, xếp lại các lớp liên quan chưa chốt. Chỉ sử dụng giảng viên thay thế đã được duyệt và đã khai giờ rảnh.</span>
              </span>
            </label>
            <label className="flex items-start gap-2 rounded-lg border bg-muted/30 p-3 text-sm">
              <input type="checkbox" checked={autoRepairImportedConflicts} disabled={loading || !canEdit}
                onChange={(event) => onAutoRepairImportedConflictsChange?.(event.target.checked)} className="mt-1" />
              <span><strong>Tự động sửa xung đột lịch nhập từ Excel</strong>
                <span className="mt-1 block text-xs text-muted-foreground">Chỉ mở rộng giờ của các lớp bị trùng và được chốt tự động từ Excel. Ưu tiên giữ giảng viên, giữ lịch chốt thủ công. {importedRepairTestMode ? "Chế độ kiểm thử cho phép sử dụng giờ rảnh sinh tự động." : "Sử dụng giờ rảnh đã xác nhận."} Lưu thời khóa biểu để xác nhận kết quả.</span>
              </span>
            </label>
            <label className="flex items-start gap-2 rounded-lg border bg-muted/30 p-3 text-sm">
              <input type="checkbox" checked={strictResidentMerge} disabled={loading || !canEdit}
                onChange={(event) => onStrictResidentMergeChange?.(event.target.checked)} className="mt-1" />
              <span><strong>Chỉ ghép cơ hữu khi không phát sinh xung đột</strong>
                <span className="mt-1 block text-xs text-muted-foreground">Giữ lịch thỉnh giảng, các lịch đã cố định và những lớp cơ hữu đang xếp ổn. Lớp chưa có giờ phù hợp sẽ chờ xếp.</span>
              </span>
            </label>
            </>}
            {error && (
              <Notice tone="red" icon={TriangleAlert} className="font-bold text-black">
                {error}
              </Notice>
            )}
            {readinessMode && open && canEdit ? (
              <ScheduleReadiness mode={readinessMode} scope={phamVi} data={data} loading={loading}
                testerMode={importedRepairTestMode} onFix={onFix} onRun={onRunAutomatic}
                previewPending={previewPending}>{workflow}</ScheduleReadiness>
            ) : workflow(true)}
          </div>
          <div className="schedule-workflow-inbox min-w-0 self-stretch">
            {problemInbox}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
