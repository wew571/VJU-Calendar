import { afterEach, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { buildScheduleView } from "@/adapters/scheduleView";
import { buildProblemInbox } from "@/adapters/problemInbox";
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

it("does not report phantom teacher clashes for waiting sections or duplicate co-teacher names in DI_LAI", () => {
  const data = {
    slotsPerDay: 13,
    khoiCaHoc: { "hoa lac": [[1, 10]] },
    teachers: [
      { id: 1, name: "GV Chinh", type: "GUEST" },
      { id: 2, name: "GV Dong Giang", type: "GUEST" },
    ],
    classes: [
      { sectionId: 10, courseName: "Mon A", teacherId: 1, teacherIds: [1], teacherName: "GV Chinh", teacherType: "GUEST", day: 0, periodStart: 1, periodEnd: 2, duration: 2, location: "Hòa Lạc", program: "BCSE", cohort: "VJU2026" },
      { sectionId: 11, courseName: "Mon B", teacherId: 1, teacherIds: [1], teacherName: "GV Chinh", teacherType: "GUEST", day: 0, periodStart: 1, periodEnd: 2, duration: 2, location: "Hòa Lạc", program: "BCSE", cohort: "VJU2026" },
      { sectionId: 20, courseName: "Mon C1", teacherId: 1, teacherIds: [1, 2], teacherName: "GV Chinh", teacherType: "GUEST", day: 1, periodStart: 1, periodEnd: 2, duration: 2, location: "Hòa Lạc", program: "BCSE", cohort: "VJU2026" },
      { sectionId: 21, courseName: "Mon C2", teacherId: 1, teacherIds: [1, 2], teacherName: "GV Chinh", teacherType: "GUEST", day: 2, periodStart: 1, periodEnd: 2, duration: 2, location: "Hòa Lạc", program: "BCSE", cohort: "VJU2026" },
    ],
  };
  const guestResult = {
    overrides: { 20: { slot: 13 }, 21: { slot: 26 } },
    lessons: [
      { id: 10, courseName: "Mon A", teacherId: 1, teacherIds: [1], teacherName: "GV Chinh", teacherType: "GUEST", slot: 0, day: 0, period: 0, duration: 2, location: "Hòa Lạc", khuVuc: "hoa lac" },
      { id: 20, courseName: "Mon C1", teacherId: 1, teacherIds: [1, 2], teacherName: "GV Chinh", teacherType: "GUEST", slot: 13, day: 1, period: 0, duration: 2, location: "Hòa Lạc", khuVuc: "hoa lac" },
      { id: 21, courseName: "Mon C2", teacherId: 1, teacherIds: [1, 2], teacherName: "GV Chinh", teacherType: "GUEST", slot: 26, day: 2, period: 0, duration: 2, location: "Hòa Lạc", khuVuc: "hoa lac" },
    ],
  };
  const residentResult = { lessons: [], automaticSchedule: { waiting: [{ sectionId: 11 }] } };
  const inbox = buildProblemInbox(data, guestResult, residentResult, null);
  expect(inbox.items.filter((i) => i.type === "CLASH")).toEqual([]);
  const diLai = inbox.items.filter((i) => i.type === "DI_LAI");
  expect(diLai.map((i) => i.teacherName).sort()).toEqual(["GV Chinh", "GV Dong Giang"]);
});
