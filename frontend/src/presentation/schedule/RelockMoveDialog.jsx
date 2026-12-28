import { ArrowRight, Lock } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

// Hop thoai xac nhan 1 buoc ngay tai cho cho man Thoi khoa bieu khi nguoi dung
// bam o goi y cua lop DA CHOT TAY: tu bo chot -> doi sang gio moi -> chot lai.
export default function RelockMoveDialog({ pending, loading = false, onConfirm, onCancel }) {
  const lockedList = pending?.lockedSections ?? [];
  return (
    <Dialog
      open={Boolean(pending)}
      onOpenChange={(open) => {
        if (!open && !loading) onCancel();
      }}
    >
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Lock className="size-4 text-amber-600 dark:text-amber-400" />
            Xác nhận bỏ chốt, dời giờ &amp; chốt lại
          </DialogTitle>
          <DialogDescription>
            Lớp này đã được chốt lịch tay trước đó. Xác nhận để hệ thống tự bỏ chốt, dời sang khung giờ gợi ý rồi khóa chốt lại ngay (không cần chuyển sang Dữ liệu học phần).
          </DialogDescription>
        </DialogHeader>

        {pending && (
          <div className="bg-muted/40 space-y-2.5 rounded-lg border p-3 text-sm">
            <p className="font-medium">
              {pending.classCode} {pending.courseName}
            </p>
            <p className="text-muted-foreground flex flex-wrap items-center gap-2">
              <span className="text-foreground rounded-md border bg-background px-2 py-0.5 text-xs font-medium">
                {pending.fromLabel}
              </span>
              <ArrowRight className="size-4 shrink-0" />
              <span className="text-foreground rounded-md border bg-background px-2 py-0.5 text-xs font-medium">
                {pending.toLabel}
              </span>
            </p>
            {lockedList.length > 0 && (
              <div className="border-t pt-2 text-xs text-muted-foreground space-y-1">
                <p className="font-medium text-foreground">
                  {lockedList.length > 1
                    ? `Các lớp đang chốt sẽ được đồng bộ (${lockedList.length} lớp học chung):`
                    : "Thông tin chốt hiện tại:"}
                </p>
                {lockedList.map((item) => (
                  <p key={item.sectionId}>
                    • <strong>{item.classCode}</strong> — chốt bởi {item.by}
                    {item.at ? ` (${item.at.slice(0, 16).replace("T", " ")})` : ""}
                    {item.note ? ` · “${item.note}”` : ""}
                  </p>
                ))}
              </div>
            )}
          </div>
        )}

        <DialogFooter>
          <Button type="button" variant="outline" disabled={loading} onClick={onCancel}>
            Hủy
          </Button>
          <Button type="button" disabled={loading} onClick={onConfirm}>
            {loading ? "Đang dời & chốt lại…" : "Bỏ chốt, dời giờ & chốt lại"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
