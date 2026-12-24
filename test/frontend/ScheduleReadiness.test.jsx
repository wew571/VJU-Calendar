import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import ScheduleReadiness from "@/presentation/schedule/ScheduleReadiness";
import { checkReadiness } from "@/services/schedulerService";

vi.mock("@/services/schedulerService", () => ({ checkReadiness: vi.fn() }));
afterEach(() => { cleanup(); vi.resetAllMocks(); });

const first = { sectionId: 0, classCode: "A01", reason: "NO_CONFIRMED_WINDOW", teacherId: 0, action: "teacher" };
const report = { total: 2, affected: 1, canRun: true, issues: [first, { ...first, reason: "SHARED_SESSION", action: "section" }] };

it("counts one meeting once and opens the relevant teacher without running the solver", async () => {
  checkReadiness.mockResolvedValue(report);
  const fix = vi.fn(), run = vi.fn();
  render(<ScheduleReadiness mode="automatic" onFix={fix} onRun={run} />);
  expect(await screen.findByText(/1\/2 buổi cần kiểm tra/)).toBeVisible();
  expect(screen.getAllByText("A01")).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Mở giảng viên" }));
  expect(fix).toHaveBeenCalledWith(first);
  expect(run).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: /Xếp thử/ }));
  expect(run).toHaveBeenCalledOnce();
});

it("offers guidance only to a restricted role and rejects an empty scope", async () => {
  checkReadiness.mockResolvedValueOnce(report).mockResolvedValueOnce({ total: 0, issues: [], canRun: false });
  const ui = render(<ScheduleReadiness mode="automatic" onRun={vi.fn()} />);
  expect(await screen.findByText(/Liên hệ Trợ lý khoa/)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Mở giảng viên" })).toBeNull();
  ui.rerender(<ScheduleReadiness mode="automatic" scope={{ programs: ["B"] }} onRun={vi.fn()} />);
  expect(await screen.findByText(/Không có buổi/)).toBeVisible();
  expect(screen.queryByRole("button", { name: /Xếp thử/ })).toBeNull();
});

it("does not let a previous request enable the wrong scope", async () => {
  let resolve;
  checkReadiness.mockReturnValueOnce(new Promise((done) => { resolve = done; }))
    .mockResolvedValueOnce({ ...report, canRun: false });
  const child = (allowed) => <button disabled={!allowed}>Run</button>;
  const ui = render(<ScheduleReadiness mode="steps">{child}</ScheduleReadiness>);
  ui.rerender(<ScheduleReadiness mode="steps" scope={{ programs: ["B"] }}>{child}</ScheduleReadiness>);
  await screen.findByText("A01");
  resolve(report);
  await Promise.resolve();
  expect(screen.getByText("Run")).toBeDisabled();
});
