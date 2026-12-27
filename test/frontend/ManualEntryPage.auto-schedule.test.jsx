import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ManualEntryPage from "@/presentation/pages/ManualEntryPage";
import { setTesterMode } from "@/lib/tester-mode";

let app;
let drawerProps;

vi.mock("@/context/AppDataContext", () => ({ useAppData: () => app }));
vi.mock("@/presentation/manual/SectionTable", () => ({
  STATUS_META: {
    ready_auto: { label: "Tự động xếp", tone: "amber" },
    ready_fixed: { label: "Có giờ cố định", tone: "emerald" },
  },
  default: ({ rows, onOpenSection }) => (
    <div>
      {rows.map((row) => (
        <button key={row.sectionId} type="button" onClick={onOpenSection(row.sectionId)}>
          row-{row.classCode}
        </button>
      ))}
    </div>
  ),
}));
vi.mock("@/presentation/manual/SectionEditDrawer", () => ({
  default: (props) => {
    drawerProps = props;
    return (
      <button
        type="button"
        onClick={() => {
          props.onAutoScheduleResult?.({
            mode: "confirmed",
            total: 1,
            scheduledCount: 0,
            scheduled: [],
            unresolved: [{ sectionId: 9, classCode: "VJU2009-1", reason: "NO_CONFIRMED_WINDOW" }],
          });
          props.onClose?.();
        }}
      >
        mock-save-waiting
      </button>
    );
  },
}));
vi.mock("@/presentation/manual/TeacherEditDrawer", () => ({ default: () => null }));
vi.mock("@/presentation/manual/CourseEditDrawer", () => ({ default: () => null }));
vi.mock("@/presentation/manual/ImportExcelDialog", () => ({ default: () => null }));
vi.mock("@/presentation/manual/ExportExcelDialog", () => ({ default: () => null }));
vi.mock("@/presentation/manual/ChotCourseDialog", () => ({ default: () => null }));

beforeEach(() => {
  globalThis.ResizeObserver = class { observe() {} disconnect() {} };
  setTesterMode(false);
  drawerProps = null;
  const classes = [
    {
      sectionId: 8, classCode: "VJU2002-3", courseName: "Giải tích 1",
      teacherId: 2, teacherIds: [2], programParts: ["FTH"], status: "ready_fixed", timeAssumed: false,
    },
    {
      sectionId: 9, classCode: "VJU2009-1", courseName: "Sinh học 1",
      teacherId: 2, teacherIds: [2], programParts: ["FTH"], status: "ready_auto", timeAssumed: true,
    },
    {
      sectionId: 10, classCode: "VJU2007-1", courseName: "Hóa học 1",
      teacherId: 2, teacherIds: [2], programParts: ["FTH"], status: "ready_auto", timeAssumed: true,
    },
    {
      sectionId: 20, classCode: "MTH101-1", courseName: "Toán rời rạc",
      teacherId: 1, teacherIds: [1], programParts: ["BCSE"], status: "ready_auto", timeAssumed: true,
    },
  ];
  app = {
    data: {
      sourceLabel: "Nhập liệu thủ công",
      classes,
      teachers: [{ id: 1, isPlaceholder: true }, { id: 2, isPlaceholder: false }],
      courses: [],
    },
    loading: false,
    assignUnassignedTeachers: vi.fn(),
    autoScheduleTimes: vi.fn().mockResolvedValue({
      autoSchedule: {
        mode: "confirmed",
        total: 2,
        scheduledCount: 1,
        scheduled: [{ sectionId: 9, classCode: "VJU2009-1", timeLabel: "Thứ 3, tiết 2-3" }],
        unresolved: [{ sectionId: 10, classCode: "VJU2007-1", reason: "NO_CONFIRMED_WINDOW" }],
      },
    }),
  };
});

afterEach(() => {
  cleanup();
  setTesterMode(false);
});

describe("Tự động xếp giờ trên Dữ liệu học phần", () => {
  it("chế độ bình thường hiện riêng nút Tự động xếp giờ theo bộ lọc đang hiển thị", async () => {
    const user = userEvent.setup();
    render(<ManualEntryPage role="assistant" />);

    expect(screen.getByRole("button", { name: "Tự động phân công giảng viên (1)" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tự động xếp giờ (3)" })).toBeInTheDocument();

    const search = screen.getByPlaceholderText("Tìm mã lớp, học phần, GV, #id");
    await user.type(search, "VJU");
    expect(screen.getByRole("button", { name: "Tự động xếp giờ (2)" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Tự động xếp giờ (2)" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent(/2 lớp chưa có giờ đang hiển thị/);
    await user.click(within(dialog).getByRole("button", { name: "Xác nhận" }));

    expect(app.autoScheduleTimes).toHaveBeenCalledWith({
      mode: "confirmed",
      sectionIds: [9, 10],
    });
    expect(await screen.findByText(/Đã tự động xếp giờ 1\/2 lớp/)).toBeInTheDocument();
    expect(screen.getByText(/VJU2009-1 → Thứ 3, tiết 2-3/)).toBeInTheDocument();
    expect(screen.getByText(/VJU2007-1 · Giảng viên chưa khai giờ rảnh đã xác nhận/)).toBeInTheDocument();
  });

  it("chế độ kiểm thử gộp thành 1 nút chạy toàn bộ dữ liệu kể cả khi đang lọc", async () => {
    setTesterMode(true);
    const user = userEvent.setup();
    render(<ManualEntryPage role="assistant" />);

    const search = screen.getByPlaceholderText("Tìm mã lớp, học phần, GV, #id");
    await user.type(search, "VJU");

    expect(screen.queryByRole("button", { name: /^Tự động xếp giờ/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Tự động phân công giảng viên/ })).not.toBeInTheDocument();
    // 3 distinct classes across entire dataset (9, 10 unscheduled + 20 both unassigned & unscheduled)
    await user.click(screen.getByRole("button", { name: "Tự động phân công & xếp giờ (3)" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent(/toàn bộ dữ liệu/);
    await user.click(within(dialog).getByRole("button", { name: "Xác nhận" }));

    expect(app.autoScheduleTimes).toHaveBeenCalledWith({
      mode: "test",
      assignTeachers: true,
    });
  });

  it("hiện thông báo kết quả xếp giờ trả về từ SectionEditDrawer khi lưu đơn lẻ", async () => {
    const user = userEvent.setup();
    render(<ManualEntryPage role="assistant" />);

    await user.click(screen.getByRole("button", { name: "row-VJU2009-1" }));
    expect(drawerProps?.onAutoScheduleResult).toBeTypeOf("function");
    await user.click(screen.getByRole("button", { name: "mock-save-waiting" }));

    expect(await screen.findByText(/Đã tự động xếp giờ 0\/1 lớp/)).toBeInTheDocument();
    expect(screen.getByText(/VJU2009-1 · Giảng viên chưa khai giờ rảnh đã xác nhận/)).toBeInTheDocument();
  });

  it("hiện danh sách các lớp tự xếp đã được xoay lại khi backend tự điều chỉnh", async () => {
    app.autoScheduleTimes = vi.fn().mockResolvedValue({
      autoSchedule: {
        mode: "confirmed",
        total: 1,
        scheduledCount: 1,
        scheduled: [{ sectionId: 10, classCode: "VJU2007-1", timeLabel: "Thứ 2, tiết 2-3" }],
        rearrangedCount: 1,
        rearranged: [{
          sectionId: 9,
          classCode: "VJU2009-1",
          oldTimeLabel: "Thứ 2, tiết 2-3",
          timeLabel: "Thứ 2, tiết 4-5",
        }],
        unresolved: [],
      },
    });
    const user = userEvent.setup();
    render(<ManualEntryPage role="assistant" />);

    await user.click(screen.getByRole("button", { name: "Tự động xếp giờ (3)" }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Xác nhận" }));

    expect(await screen.findByText(/Đã tự động xoay lại 1 lớp tự xếp khác/)).toBeInTheDocument();
    expect(screen.getByText(/VJU2009-1: Thứ 2, tiết 2-3 → Thứ 2, tiết 4-5/)).toBeInTheDocument();
  });

  it("không hiện nút xếp giờ tự động cho vai trò không có quyền quản lý dữ liệu", () => {
    render(<ManualEntryPage role="viewer" />);
    expect(screen.queryByRole("button", { name: /Tự động xếp giờ/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Tự động phân công/ })).not.toBeInTheDocument();
  });

  it("phân biệt lịch thử, thời lượng ước tính và lý do còn chờ", async () => {
    setTesterMode(true);
    app.autoScheduleTimes = vi.fn().mockResolvedValue({ autoSchedule: {
      mode: "test", total: 2, scheduledCount: 1,
      summary: { total: 2, withTime: 1, withTeacher: 2, waiting: 1, estimated: 1, changes: 0, simulation: true },
      unresolved: [{ sectionId: 10, classCode: "M10", diagnostic: {
        message: "Lịch có sẵn chặn các phương án", suggestion: "Kiểm tra giờ chốt.",
        blockingClasses: ["M12"], trace: { excelRow: 17, duration: 3, valid: 2, free: 0 },
      } }],
    } });
    const user = userEvent.setup();
    render(<ManualEntryPage role="assistant" />);
    await user.click(screen.getByRole("button", { name: /Tự động phân công & xếp giờ/ }));
    await user.click(screen.getByRole("button", { name: "Xác nhận" }));
    expect(await screen.findByText(/Lịch kiểm thử · cần xác minh/)).toBeInTheDocument();
    expect(screen.getByText(/Đủ giờ 1\/2 · Có giảng viên 2\/2/)).toBeInTheDocument();
    expect(screen.getByText(/Thời lượng ước tính 1 buổi/)).toBeInTheDocument();
    expect(screen.getByText(/Lớp liên quan · M12/)).toBeInTheDocument();
    await user.click(screen.getByText(/dòng Excel 17/));
    expect(screen.getByText(/cần 3 tiết liên tiếp/)).toBeVisible();
  });

  it("xem trước đổi giờ Excel rồi mới xác nhận đúng đề xuất", async () => {
    setTesterMode(true);
    app.autoScheduleTimes = vi.fn().mockResolvedValueOnce({
      excelPreview: { id: "draft1", autoSchedule: {
        total: 3, scheduledCount: 3, additionalCount: 1,
        rearranged: [{ sectionId: 11, classCode: "M11", oldTimeLabel: "T2", timeLabel: "T4" }],
      } },
    }).mockResolvedValueOnce({});
    const user = userEvent.setup();
    render(<ManualEntryPage role="assistant" />);
    await user.click(screen.getByRole("button", { name: /Tự động phân công & xếp giờ/ }));
    await user.click(screen.getByRole("checkbox", { name: /đổi giờ Excel/ }));
    await user.click(screen.getByRole("button", { name: "Xem trước" }));
    expect(app.autoScheduleTimes).toHaveBeenCalledWith({ mode: "test", assignTeachers: true, previewExcelMoves: true });
    expect(await screen.findByText(/M11.*T2 → T4/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Lưu đề xuất" }));
    expect(app.autoScheduleTimes).toHaveBeenLastCalledWith({ confirmExcelMoves: "draft1" });
  });

  it("chuyển phương án rồi chỉ lưu mã đề xuất gần giờ Excel", async () => {
    setTesterMode(true);
    const option = (id, timeLabel, distance) => ({ id, autoSchedule: {
      scheduledCount: 1, total: 1, rearrangedCount: 1,
      impact: { dayChanges: 0, distance, late: 0, weekends: 0 },
      rearranged: [{ sectionId: 1, classCode: "M01", oldTimeLabel: "T2", timeLabel }],
    } });
    app.autoScheduleTimes = vi.fn().mockResolvedValueOnce({ excelPreview: {
      ...option("primary", "T6", 48), alternative: option("near", "T3", 12),
    } }).mockResolvedValueOnce({});
    const user = userEvent.setup();
    render(<ManualEntryPage role="assistant" />);
    await user.click(screen.getByRole("button", { name: /Tự động phân công & xếp giờ/ }));
    await user.click(screen.getByRole("checkbox", { name: /đổi giờ Excel/ }));
    await user.click(screen.getByRole("button", { name: "Xem trước" }));
    expect(await screen.findByText(/M01.*T2 → T6/)).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: /Gần giờ Excel hơn/ }));
    expect(screen.getByText(/M01.*T2 → T3/)).toBeInTheDocument();
    expect(app.autoScheduleTimes).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Lưu đề xuất" }));
    expect(app.autoScheduleTimes).toHaveBeenLastCalledWith({ confirmExcelMoves: "near" });
  });
});

it("phân công và xếp giờ thật không bật mô phỏng", async () => {
  const user = userEvent.setup();
  render(<ManualEntryPage role="assistant" />);
  await user.click(screen.getByRole("button", { name: "Xếp theo giờ GV đã xác nhận" }));
  const dialog = screen.getByRole("dialog");
  expect(dialog).toHaveTextContent("kể cả lớp ngoài bộ lọc");
  await user.click(within(dialog).getByRole("button", { name: "Xác nhận" }));
  expect(app.autoScheduleTimes).toHaveBeenCalledWith({ mode: "confirmed", assignTeachers: true });
});
