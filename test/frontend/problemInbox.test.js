import { describe, expect, it } from "vitest";
import { buildProblemInbox, PROBLEM_TYPE, suggestManualSlots } from "../../frontend/src/adapters/problemInbox";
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

describe("suggestManualSlots (smart multi-problem & diverse suggestions)", () => {
  it("hợp nhất ràng buộc đa vấn đề (KHAC_CO_SO + SATURDAY_CONSENT) và đa dạng ngày/buổi thay vì dồn 3 ô sát nhau trong Thứ 2", () => {
    const data = {
      numDays: 7,
      slotsPerDay: 12,
      ltPool: 5,
      labPool: 5,
      teachers: [{ id: 6, name: "Nguyễn Tiến Dũng", type: "GUEST" }],
      classes: [
        {
          sectionId: 10,
          classCode: "BCE4005",
          teacherId: 6,
          roomType: "LAB",
          duration: 3,
          khuVuc: "CongTy",
          programParts: ["ECE"],
          cohortParts: ["K22"],
        },
        {
          sectionId: 11,
          classCode: "BCE4003",
          teacherId: 6,
          roomType: "LAB",
          duration: 3,
          khuVuc: "MyDinh",
          programParts: ["ECE"],
          cohortParts: ["K23"],
        },
      ],
      submissions: [],
    };
    const placed = [
      // BCE4005 đang ở Thứ 7 (day=5) tiết 10-12 -> vừa khác cơ sở với BCE4003 vừa dính Thứ 7
      { id: 10, teacherId: 6, roomType: "LAB", duration: 3, slot: 5 * 12 + 9, khuVuc: "CongTy" },
      // BCE4003 ở Thứ 7 (day=5) và 1 buổi khác ở Thứ 3 (day=1) tại Mỹ Đình -> phải né cả Thứ 3 và Thứ 7
      { id: 11, teacherId: 6, roomType: "LAB", duration: 3, slot: 5 * 12 + 0, khuVuc: "MyDinh" },
      { id: 12, teacherId: 6, roomType: "LAB", duration: 3, slot: 1 * 12 + 0, khuVuc: "MyDinh" },
    ];

    const slots = suggestManualSlots(10, data, placed, {
      limit: 6,
      problemTypes: [PROBLEM_TYPE.KHAC_CO_SO, PROBLEM_TYPE.SATURDAY_CONSENT],
    });
    expect(slots.length).toBe(6);
    // Không được gợi ý Thứ 7 (day=5) hay Thứ 3 (day=1 vì khác cơ sở Mỹ Đình)
    expect(slots.every((s) => s.day < 5 && s.day !== 1)).toBe(true);
    expect(slots.every((s) => s.resolvesAll)).toBe(true);
    // Top 3 ô phải rải đều 3 ngày khác nhau (Thứ 2, Thứ 4, Thứ 5) thay vì dính chùm 3 ô ở Thứ 2
    const top3Days = new Set(slots.slice(0, 3).map((s) => s.day));
    expect(top3Days.size).toBe(3);
  });

  it("ưu tiên ô cùng cơ sở (dồn ngày đi lại) và vẫn giữ chất lượng sạch trên đa dạng ngày", () => {
    const data = {
      numDays: 7,
      slotsPerDay: 12,
      ltPool: 5,
      labPool: 5,
      teachers: [{ id: 8, name: "Vũ Văn In", type: "RESIDENT" }],
      classes: [
        {
          sectionId: 20,
          classCode: "FTH2010",
          teacherId: 8,
          roomType: "LT",
          duration: 2,
          khuVuc: "HoaLac",
          programParts: ["FTH"],
          cohortParts: ["K24"],
        },
        {
          sectionId: 21,
          classCode: "FTH2011",
          teacherId: 8,
          roomType: "LT",
          duration: 2,
          khuVuc: "HoaLac",
          programParts: ["FTH"],
          cohortParts: ["K23"],
        },
      ],
      submissions: [
        // GV khai giờ rảnh ở Thứ 4 (day=2, slot 26) và Thứ 5 (day=3, slot 38)
        { sectionId: 20, windowSlots: [2 * 12 + 2, 3 * 12 + 2] },
      ],
    };
    const placed = [
      // FTH2010 đang đứng lẻ ở Thứ 2 (day=0)
      { id: 20, teacherId: 8, roomType: "LT", duration: 2, slot: 0 * 12 + 0, khuVuc: "HoaLac" },
      // GV đã có sẵn 1 buổi ở Hòa Lạc vào Thứ 5 (day=3, tiết 1-2)
      { id: 21, teacherId: 8, roomType: "LT", duration: 2, slot: 3 * 12 + 0, khuVuc: "HoaLac" },
    ];

    const slots = suggestManualSlots(20, data, placed, {
      limit: 4,
      problemTypes: [PROBLEM_TYPE.DI_LAI],
    });
    // Ô đầu tiên phải là Thứ 5 (day=3): vừa đúng giờ rảnh GV (inWindow) vừa dồn cùng cơ sở (sameCampus)
    expect(slots[0]).toMatchObject({
      day: 3,
      inWindow: true,
      sameCampus: true,
      studentFree: true,
      resolvesAll: true,
    });
    // Ô thứ hai vẫn phải là ô đúng giờ rảnh GV (Thứ 4, day=2) trước các ô ngoài giờ rảnh
    expect(slots[1]).toMatchObject({
      day: 2,
      inWindow: true,
      studentFree: true,
    });
  });

  it("giữ tương thích ngược khi truyền số nguyên limit như trước", () => {
    const data = {
      numDays: 6,
      slotsPerDay: 12,
      teachers: [{ id: 1, name: "GV A", type: "GUEST" }],
      classes: [{ sectionId: 1, classCode: "A1", teacherId: 1, roomType: "LT", duration: 2 }],
    };
    const slots = suggestManualSlots(1, data, [{ id: 1, teacherId: 1, roomType: "LT", duration: 2, slot: 0 }], 3);
    expect(slots).toHaveLength(3);
    expect(slots[0]).toHaveProperty("slot");
    expect(slots[0]).toHaveProperty("label");
  });
});
