import { afterEach, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { buildScheduleView } from "@/adapters/scheduleView";
import ScheduleComparison from "@/presentation/schedule/ScheduleComparison";
import ProblemInbox from "@/presentation/schedule/ProblemInbox";

afterEach(cleanup);
const zero = { students: 0, teachers: 0, rooms: 0, campuses: 0 };
const comparison = {
  phase: "automatic", total: 2, beforePlaced: 2, placed: 1, canSave: false,
  solverStatus: "OPTIMAL", waiting: [0], lost: [0], missingTeachers: [0],
  added: [], moved: [], replaced: [], unchanged: [1],
  changes: [{ sectionId: 0, classCode: "M01", fromSlot: 0, toSlot: null, reason: "MISSING_TEACHER" }],
  conflicts: zero, beforeConflicts: zero, outsideConflicts: zero, beforeOutsideConflicts: zero,
};

it("keeps the solve totals even when the view contains no matches", () => {
  const view = buildScheduleView({ data: { classes: [] }, filter: { search: "none" },
    residentResult: { comparison, lessons: [] } });
  expect(view.lessons).toEqual([]);
  expect(view.comparison.waiting).toEqual([0]);
  expect(buildScheduleView({ data: null }).comparison).toBeNull();
});

it("distinguishes zero conflicts from coverage and explains the loss", () => {
  render(<ScheduleComparison report={comparison} canManageData />);
  expect(screen.getByRole("alert")).toHaveTextContent("Giảm 1 buổi");
  expect(screen.getByText(/Chưa thể lưu/)).toBeVisible();
  fireEvent.click(screen.getByText(/Mất giờ/));
  expect(screen.getByText(/M01/)).toBeVisible();
  expect(screen.getByText(/Chưa phân công/)).toBeVisible();
});

it("keeps tester output read-only even with full coverage", () => {
  render(<ScheduleComparison report={{ ...comparison, placed: 2, waiting: [], lost: [],
    testerMode: true, canSave: true }} canManageData />);
  expect(screen.getByText(/chỉ để xem/i)).toBeVisible();
});

it("does not imply a clean schedule when a filtered inbox is empty", () => {
  render(<ProblemInbox inbox={{ total: 0, daLoc: true }} comparison={comparison} />);
  expect(screen.getByText(/1 buổi chờ xếp/)).toBeVisible();
  expect(screen.queryByText(/không có vấn đề/i)).toBeNull();
});

it("directs an unfinished guest run to the resident step", () => {
  render(<ScheduleComparison report={{ ...comparison, phase: "guest", missingTeachers: [],
    changes: [{ sectionId: 0, reason: "NEXT_PHASE" }] }} canManageData />);
  expect(screen.getByText(/Hãy ghép cơ hữu/)).toBeVisible();
});
