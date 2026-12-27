import { useEffect, useState } from "react";
import { checkReadiness } from "@/services/schedulerService";
import { readinessRows } from "@/adapters/problemInbox";
import { moTa } from "@/adapters/phamVi";
import { Button } from "@/components/ui/button";

const guidance = {
  MISSING_TEACHER: "Chưa phân công giảng viên.",
  NO_CONFIRMED_WINDOW: "Cần khai giờ rảnh đã xác nhận.",
  NO_VALID_WINDOW: "Cần khung giờ chung đủ số tiết liên tiếp.",
  INVALID_MANUAL_TIME: "Kiểm tra lại giờ chốt tay.",
  SHARED_SESSION: "Kiểm tra giờ và cơ sở của nhóm học chung.",
};

export default function ScheduleReadiness({ mode, scope, testerMode = false, data,
  onFix, onRun, loading, children, previewPending }) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState(null);
  const key = JSON.stringify({ mode, phamVi: scope ?? null, testerMode });
  useEffect(() => {
    let active = true;
    checkReadiness(JSON.parse(key)).then(
      (report) => { if (active) setResult({ key, data, attempt, report }); },
      (error) => { if (active) setResult({ key, data, attempt, error: error.message }); },
    );
    return () => { active = false; };
  }, [key, attempt, data]);

  const current = result?.key === key && result.data === data && result.attempt === attempt ? result : null;
  const report = current?.report;
  const rows = readinessRows(report?.issues ?? []);
  return (
    <>
      <section className="space-y-2 rounded-xl border p-3 text-sm" aria-label="Kiểm tra đầu vào">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <strong>Đầu vào · {moTa(report?.scope ?? scope)}</strong>
          <Button size="sm" variant="outline" disabled={loading || !current}
            onClick={() => setAttempt((n) => n + 1)}>Kiểm tra lại</Button>
        </div>
        {!current && <p role="status">Đang kiểm tra dữ liệu…</p>}
        {current?.error && <p role="alert">{current.error}</p>}
        {report && !report.total && <p>Không có buổi cần xếp trong phạm vi này.</p>}
        {report?.total > 0 && <>
          <p role="status">{rows.length}/{report.total} buổi cần kiểm tra · Chưa đánh giá xung đột khi xếp.</p>
          {!report.canRun && <p className="font-medium">Có {rows.filter((row) => row.issues.some((i) => i.severity === "blocking")).length} buổi chặn bước thỉnh giảng.</p>}
          {previewPending && <p>Hủy hoặc lưu đề xuất hiện tại trước khi chỉnh dữ liệu.</p>}
          {rows.length > 0 && <>
            {!onFix && !previewPending && <p>Liên hệ Trợ lý khoa để cập nhật dữ liệu theo mã lớp.</p>}
            <ul className="max-h-56 divide-y overflow-auto">
              {rows.map(({ sectionId, classCode, courseName, issues }) => (
                <li key={sectionId} className="space-y-1 py-2">
                  {classCode ? <><strong>{classCode}</strong> · {courseName} · #{sectionId}</> : <><strong>#{sectionId}</strong> · {courseName}</>}
                  {issues.map((issue) => (
                    <div key={issue.reason} className="flex flex-wrap items-center justify-between gap-1 text-xs">
                      <span>{issue.severity === "blocking" && "Bắt buộc · "}{guidance[issue.reason]}</span>
                      {onFix && !previewPending && issue.action !== "contact" &&
                        <Button size="sm" variant="outline" disabled={loading} onClick={() => onFix(issue)}>
                          {issue.action === "teacher" ? "Mở giảng viên" : "Mở lớp"}
                        </Button>}
                    </div>
                  ))}
                </li>
              ))}
            </ul>
          </>}
          {mode === "automatic" && <>
            {testerMode && <p>Đang kiểm thử với giờ sinh tự động. Kết quả chỉ để xem.</p>}
            <Button disabled={loading || !report.canRun} onClick={onRun}>
              {rows.length || testerMode ? "Xếp thử và xem kết quả" : "Chạy xếp lịch tự động"}
            </Button>
          </>}
        </>}
      </section>
      {children?.(Boolean(report?.canRun))}
    </>
  );
}
