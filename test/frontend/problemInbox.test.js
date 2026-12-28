import { describe, expect, it } from "vitest";
import { buildProblemInbox, PROBLEM_TYPE } from "../../frontend/src/adapters/problemInbox";
import { buildScheduleView } from "../../frontend/src/adapters/scheduleView";

describe("teacher conflicts in an automatic scheduling preview", () => {
  const data = {
    slotsPerDay: 13,
    submissions: [171, 174].map((sectionId) => ({
      sectionId, teacherId: 122, teacherType: "GUEST", duration: 4, windowSlots: [5],
    })),
  };
  const residentResult = { lessons: [], automaticSchedule: { pending: true } };
  const lesson = (id) => ({ id, teacherId: 122, teacherType: "GUEST", duration: 4, slot: 5 });
  const clashes = (lessons) =>
    buildProblemInbox(data, { lessons, unplaced: [] }, residentResult).items
      .filter((item) => item.type === PROBLEM_TYPE.CLASH);

  it("does not report a collision with a section left without a time", () => {
    expect(clashes([lesson(174)])).toEqual([]);
  });

  it("still reports a collision between classes with an assigned time", () => {
    expect(clashes([lesson(171), lesson(174)])).toMatchObject([
      { sectionIds: [171, 174], day: 0, whenShort: "T2·6-9" },
    ]);
  });
});

it("marks conflicting external classes and lists waiting classes outside the grid", () => {
  const data = {
    slotsPerDay: 13,
    classes: [1, 2, 3].map((id) => ({
      sectionId: id, classCode: `C${id}`, courseId: id, courseName: `Môn ${id}`,
      programParts: ["BICA"], cohortParts: ["VJU2025"], teacherType: "GUEST",
      boQua: id < 3, day: id < 3 ? 0 : null, sectionChot: id < 3 ? { tuFile: true } : null,
    })),
  };
  const guestResult = {
    lessons: [1, 2].map((id) => ({ id, boQua: true, teacherType: "GUEST", day: 0, period: 5, slot: 5, duration: 4 })),
    unplaced: [],
  };
  const residentResult = { lessons: [], automaticSchedule: {
    pending: true, waiting: [{ sectionId: 3, classCode: "C3", courseName: "Môn 3", reason: "NO_CONFIRMED_WINDOW" }],
  } };
  const inbox = buildProblemInbox(data, guestResult, residentResult);
  const view = buildScheduleView({ data, guestResult, residentResult, inbox, filter: { onlyProblems: true } });
  expect(inbox.items.find((p) => p.type === PROBLEM_TYPE.SINH_VIEN)?.fix).toMatch(/Liên hệ đơn vị điều phối/);
  expect(view.gridLessons.map((lesson) => lesson.id)).toEqual([1, 2]);
  expect(view.waitingRows).toMatchObject([{
    id: 3, slot: null, hasProblem: true, problems: [{ fix: expect.stringMatching(/giờ rảnh đã xác nhận/) }],
  }]);
});

it("keeps server guidance, deduplicates the waiting list and includes teachers without placed lessons", () => {
  const data = {
    slotsPerDay: 12,
    teachers: [{ id: 17, name: "An" }],
    classes: [{ sectionId: 9, teacherId: 17, classCode: "BIO", programParts: ["X"] }],
  };
  const row = { sectionId: 9, reason: "CONSTRAINTS", detail: "Phòng bận", fix: "Đổi phòng" };
  const residentResult = { lessons: [], unplaced: [{ id: 9 }], automaticSchedule: { waiting: [row, row] } };
  const inbox = buildProblemInbox(data, null, residentResult);
  const view = buildScheduleView({ data, residentResult, inbox, filter: { teacherId: "17", search: "bio" } });
  expect(view.teacherOptions).toMatchObject([{ value: "17" }]);
  expect(view.waitingRows).toMatchObject([{ id: 9, problems: [{ detail: row.detail, fix: row.fix }] }]);
  expect(view.problemCount).toBe(1);
  expect(view.gridLessons).toEqual([]);
  expect(buildScheduleView({ data, residentResult, inbox, filter: { search: "math" } }).waitingRows).toEqual([]);
});
