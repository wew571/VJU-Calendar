// TC-S2-BS-11 / TC-S2-BS-15: GDCT/DPCT chi thay GV thinh giang cua CTDT minh
// (kem GV dung chung); GDCT xem toan truong o che do chi doc.
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import TeacherAvailabilityPage from "@/presentation/pages/TeacherAvailabilityPage";
import { phamViGdct, openLessonInManual } from "@/presentation/pages/SchedulePage";

const teachers = [
  { id: 1, name: "GV FTH", nameRaw: "GV FTH", type: "GUEST", programs: ["FTH"], availabilitySlots: [] },
  { id: 2, name: "GV BCSE", nameRaw: "GV BCSE", type: "GUEST", programs: ["BCSE"], availabilitySlots: [] },
  { id: 3, name: "GV dùng chung", nameRaw: "GV dùng chung", type: "GUEST", programs: [], availabilitySlots: [] },
];

vi.mock("@/context/AppDataContext", () => ({
  useAppData: () => ({
    data: { teachers, classes: [] },
    loading: false,
    generateAllTeacherAvailability: vi.fn(),
  }),
}));

describe("GV thỉnh giảng theo CTĐT (TC-S2-BS-15)", () => {
  it("GĐCT FTH thấy GV FTH và GV dùng chung, không thấy GV BCSE", () => {
    render(<TeacherAvailabilityPage role="gdct" assignedProgram="FTH" />);
    expect(screen.getByText("GV FTH")).toBeInTheDocument();
    expect(screen.getByText("GV dùng chung")).toBeInTheDocument();
    expect(screen.queryByText("GV BCSE")).not.toBeInTheDocument();
    expect(screen.getByText(/Đang lọc theo CTĐT FTH/)).toBeInTheDocument();
  });

  it("ĐPCT không gán CTĐT và Trợ lý khoa thấy toàn bộ", () => {
    const { unmount } = render(<TeacherAvailabilityPage role="dpct" assignedProgram="" />);
    expect(screen.getByText("GV BCSE")).toBeInTheDocument();
    unmount();
    render(<TeacherAvailabilityPage role="assistant" assignedProgram="" />);
    expect(screen.getByText("GV BCSE")).toBeInTheDocument();
  });
});

describe("GĐCT xem toàn trường chỉ đọc (TC-S2-BS-11)", () => {
  it("mặc định khoá CTĐT và được sửa; xem toàn trường thì bỏ khoá nhưng chỉ đọc", () => {
    const base = { role: "gdct", assignedProgram: "FTH", programExists: true };
    expect(phamViGdct({ ...base, xemToanTruong: false })).toEqual({
      programCuaGdct: "FTH", fixedProgram: "FTH", canEdit: true,
    });
    expect(phamViGdct({ ...base, xemToanTruong: true })).toEqual({
      programCuaGdct: "FTH", fixedProgram: null, canEdit: false,
    });
    expect(phamViGdct({ role: "assistant", assignedProgram: "", programExists: false, xemToanTruong: false }).canEdit).toBe(true);
  });

  it("gđct bị chặn mở Dữ liệu học phần trong openLessonInManual", () => {
    const alert = vi.spyOn(window, "alert").mockImplementation(() => {});
    const onOpen = vi.fn();
    expect(openLessonInManual({ role: "gdct", lesson: { id: 1, classCode: "F1" }, onOpen })).toBe(false);
    expect(alert).toHaveBeenCalled();
    expect(onOpen).not.toHaveBeenCalled();
  });
});
