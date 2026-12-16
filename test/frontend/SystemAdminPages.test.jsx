import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import SystemConfigPage from "@/presentation/pages/SystemConfigPage";
import UserManagementPage from "@/presentation/pages/UserManagementPage";

const mockApi = vi.hoisted(() => ({
  getSystemConfig: vi.fn(),
  updateSystemConfig: vi.fn(),
  resetSystemConfig: vi.fn(),
  listUsers: vi.fn(),
  createUserAccount: vi.fn(),
  updateUserAccount: vi.fn(),
}));

vi.mock("@/services/api", () => mockApi);
vi.mock("@/context/AppDataContext", () => ({
  useAppData: () => ({
    data: {
      classes: [{ programParts: ["BCSE", "FTH"] }],
      teachers: [{ id: 5, name: "TS. Nguyen Van A", type: "RESIDENT" }],
    },
    refreshData: vi.fn().mockResolvedValue(null),
  }),
}));
vi.mock("@/context/EventLogContext", () => ({
  useEventLog: () => ({ log: vi.fn() }),
}));

const SAMPLE_CONFIG = {
  calendar: {
    numDays: 7,
    slotsPerDay: 13,
    defaultDuration: 2,
    maxImportedPeriod: 16,
    dayLabels: ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"],
    slotDayNames: ["Thu 2", "Thu 3", "Thu 4", "Thu 5", "Thu 6", "Thu 7", "Chu nhat"],
  },
  rooms: { ltPool: 60, labPool: 40 },
  teacherDayLimits: { GUEST: 5, RESIDENT: 4 },
  campuses: {
    priority: ["hoa lac", "my dinh"],
    sessionBlocks: { "hoa lac": [[2, 5], [6, 13]], "my dinh": [[1, 5], [6, 13]] },
  },
  solver: { timeLimitSeconds: 30, numSearchWorkers: 2, crossProgramCombinationLimit: 5000 },
  legacyDataParams: { seed: 0, pctPreSubmitted: 100, numForcedConflicts: 0 },
  availabilityGenerator: {
    sessionBlocks: {
      morning: { startPeriod: 2, endPeriod: 5, selectionGroup: "daytime" },
      afternoon: { startPeriod: 6, endPeriod: 9, selectionGroup: "daytime" },
      evening: { startPeriod: 10, endPeriod: 12, selectionGroup: "evening" },
    },
    selectionGroupWeights: { daytime: 90, evening: 10 },
    generationChanceByBlockStage: { "0": 100, "1": 35, "2": 10, "3OrMore": 0 },
    maxGeneratedBlocksPerDay: 1,
    replaceExistingAvailability: true,
  },
};

beforeEach(() => {
  vi.clearAllMocks();
});
afterEach(cleanup);

describe("SystemConfigPage", () => {
  it("loads all 6 parameter sections and saves updated rooms/solver settings", async () => {
    const user = userEvent.setup();
    mockApi.getSystemConfig.mockResolvedValue({ config: SAMPLE_CONFIG });
    mockApi.updateSystemConfig.mockImplementation(async (cfg) => ({ config: cfg }));

    render(<SystemConfigPage />);

    await waitFor(() => expect(screen.getByText(/1\. Lịch tuần/i)).toBeInTheDocument());
    expect(screen.getByText(/2\. Quỹ phòng học/i)).toBeInTheDocument();
    expect(screen.getByText(/3\. Giới hạn ngày dạy/i)).toBeInTheDocument();
    expect(screen.getByText(/4\. Khối ca theo cơ sở/i)).toBeInTheDocument();
    expect(screen.getByText(/5\. Tham số bộ giải CP-SAT/i)).toBeInTheDocument();
    expect(screen.getByText(/6\. Tham số bộ sinh đề xuất giờ rảnh/i)).toBeInTheDocument();

    const ltInput = screen.getByLabelText("Số phòng lý thuyết (LT)");
    await user.clear(ltInput);
    await user.type(ltInput, "72");

    await user.click(screen.getByRole("button", { name: /Lưu cấu hình/i }));

    await waitFor(() => expect(mockApi.updateSystemConfig).toHaveBeenCalledTimes(1));
    expect(mockApi.updateSystemConfig.mock.calls[0][0].rooms.ltPool).toBe(72);
    expect(screen.getByText(/Đã lưu và áp dụng cấu hình/i)).toBeInTheDocument();
  });
});

describe("UserManagementPage", () => {
  it("lists accounts, creates a new VJU gdct user, and toggles account active status", async () => {
    const user = userEvent.setup();
    mockApi.listUsers.mockResolvedValue({
      users: [
        {
          id: 1,
          username: "admin",
          email: "admin@vju.ac.vn",
          role: "assistant",
          roleLabel: "Trợ lý khoa",
          program: null,
          teacherId: null,
          isActive: true,
        },
        {
          id: 2,
          username: "dpct1",
          email: "dpct1@vju.ac.vn",
          role: "dpct",
          roleLabel: "Điều phối CT",
          program: null,
          teacherId: null,
          isActive: true,
        },
      ],
    });
    mockApi.createUserAccount.mockResolvedValue({
      user: {
        id: 3,
        username: "gdct_bcse",
        email: "gdct.bcse@vju.ac.vn",
        role: "gdct",
        roleLabel: "Giám đốc CT",
        program: "BCSE",
        teacherId: null,
        isActive: true,
      },
    });
    mockApi.updateUserAccount.mockResolvedValue({
      user: {
        id: 2,
        username: "dpct1",
        email: "dpct1@vju.ac.vn",
        role: "dpct",
        roleLabel: "Điều phối CT",
        program: null,
        teacherId: null,
        isActive: false,
      },
    });

    render(<UserManagementPage currentUser={{ id: 1, username: "admin", role: "assistant" }} />);

    await waitFor(() => expect(screen.getByText("dpct1")).toBeInTheDocument());

    await user.type(screen.getByLabelText(/Tên đăng nhập/i), "gdct_bcse");
    await user.type(screen.getByLabelText(/Email VJU/i), "gdct.bcse@vju.ac.vn");
    await user.type(screen.getByLabelText(/Mật khẩu/i), "secure-vju-pass-123");
    await user.type(screen.getByLabelText(/Chương trình đào tạo/i), "BCSE");
    await user.click(screen.getByRole("button", { name: /Tạo tài khoản/i }));

    await waitFor(() => expect(mockApi.createUserAccount).toHaveBeenCalledWith({
      username: "gdct_bcse",
      email: "gdct.bcse@vju.ac.vn",
      password: "secure-vju-pass-123",
      role: "gdct",
      program: "BCSE",
      teacherId: null,
    }));
    expect(screen.getByText("gdct_bcse")).toBeInTheDocument();

    const lockButtons = screen.getAllByRole("button", { name: "Khóa" });
    await user.click(lockButtons[1]);
    await waitFor(() => expect(mockApi.updateUserAccount).toHaveBeenCalledWith(2, { isActive: false }));
  });
});
