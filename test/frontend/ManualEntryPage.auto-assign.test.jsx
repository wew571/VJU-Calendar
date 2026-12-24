import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ManualEntryPage from "@/presentation/pages/ManualEntryPage";
import { setTesterMode } from "@/lib/tester-mode";

let app;
vi.mock("@/context/AppDataContext", () => ({ useAppData: () => app }));
vi.mock("@/presentation/manual/SectionTable", () => ({
  STATUS_META: { ready_auto: { label: "Tự động xếp", tone: "amber" } },
  default: () => null,
}));
vi.mock("@/presentation/manual/SectionEditDrawer", () => ({ default: () => null }));
vi.mock("@/presentation/manual/TeacherEditDrawer", () => ({ default: () => null }));
vi.mock("@/presentation/manual/CourseEditDrawer", () => ({ default: () => null }));
vi.mock("@/presentation/manual/ImportExcelDialog", () => ({ default: () => null }));
vi.mock("@/presentation/manual/ExportExcelDialog", () => ({ default: () => null }));
vi.mock("@/presentation/manual/ChotCourseDialog", () => ({ default: () => null }));

beforeEach(() => {
  globalThis.ResizeObserver = class { observe() {} disconnect() {} };
  setTesterMode(false);
  const classes = [
    { sectionId: 1, classCode: "M1", teacherId: 1, teacherIds: [1], programParts: ["BCSE"], status: "ready_auto", timeAssumed: true },
    { sectionId: 2, classCode: "M2", teacherId: 2, teacherIds: [2], programParts: ["BCSE"], status: "ready_auto", timeAssumed: true },
    { sectionId: 3, classCode: "M3", teacherId: 1, teacherIds: [1], boQua: true, status: "ready_auto", timeAssumed: true },
  ];
  app = {
    data: { sourceLabel: "Nhập liệu thủ công", classes, teachers: [{ id: 1, isPlaceholder: true }, { id: 2 }], courses: [] },
    loading: false,
    assignUnassignedTeachers: vi.fn().mockResolvedValue({
      autoAssignment: {
        total: 1, assignedCount: 1, mode: "confirmed",
        assignments: [{ sectionId: 1, classCode: "M1", teacherName: "GV A", tier: 0 }],
        unresolved: [],
      },
    }),
    autoScheduleTimes: vi.fn().mockResolvedValue({
      autoAssignment: {
        total: 1, assignedCount: 1, mode: "test",
        assignments: [{ sectionId: 1, classCode: "M1", teacherName: "GV A", tier: 1 }],
        unresolved: [],
      },
      autoSchedule: {
        total: 2, scheduledCount: 2, mode: "test",
        scheduled: [
          { sectionId: 1, classCode: "M1", timeLabel: "Thứ 2, tiết 2-3" },
          { sectionId: 2, classCode: "M2", timeLabel: "Thứ 2, tiết 4-5" },
        ],
        unresolved: [],
      },
    }),
  };
});
afterEach(() => {
  cleanup();
  setTesterMode(false);
});

describe("Tự động phân công giảng viên", () => {
  it("chế độ kiểm thử gộp thành nút phân công và xếp giờ, chỉ gọi API sau xác nhận", async () => {
    setTesterMode(true);
    const user = userEvent.setup();
    render(<ManualEntryPage role="assistant" />);
    expect(screen.queryByRole("button", { name: /^Tự động phân công giảng viên/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Tự động phân công & xếp giờ (2)" }));
    expect(screen.getByRole("dialog")).toHaveTextContent(/Chế độ kiểm thử/);
    expect(app.autoScheduleTimes).not.toHaveBeenCalled();
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Xác nhận" }));
    expect(app.autoScheduleTimes).toHaveBeenCalledWith({ mode: "test", assignTeachers: true });
    expect(await screen.findByText(/Đã phân công 1\/1 lớp/)).toBeInTheDocument();
    expect(screen.getByText(/M1 → GV A/)).toBeInTheDocument();
    expect(screen.getByText(/Đã tự động xếp giờ 2\/2 lớp/)).toBeInTheDocument();
    expect(screen.getByText(/M2 → Thứ 2, tiết 4-5/)).toBeInTheDocument();
  });

  it("mặc định chế độ xác nhận hiện riêng nút phân công GV, có thể hủy mà không gọi API", async () => {
    const user = userEvent.setup();
    render(<ManualEntryPage role="assistant" />);
    await user.click(screen.getByRole("button", { name: "Tự động phân công giảng viên (1)" }));
    expect(screen.getByRole("dialog")).toHaveTextContent(/giảng viên đã được duyệt/);
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Hủy" }));
    expect(app.assignUnassignedTeachers).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Tự động phân công giảng viên (1)" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Xác nhận" }));
    expect(app.assignUnassignedTeachers).toHaveBeenCalledWith("confirmed");
  });

  it("không hiện nút cho người không có quyền quản lý dữ liệu", () => {
    render(<ManualEntryPage role="viewer" />);
    expect(screen.queryByRole("button", { name: /Tự động phân công/ })).not.toBeInTheDocument();
  });
});
