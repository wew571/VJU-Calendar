// TC-18..TC-20 (BL10 / AC-00.10): nut tu sinh gio ranh an voi nguoi dung thuong,
// hien khi bat "Che do kiem thu", tat lai thi an. Cong tac chi co cho vai tro
// cap nhat duoc gio ranh co huu (Tro ly khoa).
// TC-02 (BL02 / AC-00.2): nut outline/secondary (vd "Bo loc them") co vien do
// o ca trang thai thuong lan hover.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import TeacherAvailabilityPage from "@/presentation/pages/TeacherAvailabilityPage";
import TeacherEditDrawer from "@/presentation/manual/TeacherEditDrawer";
import { AppTopbar } from "@/components/layout/app-topbar";
import { TESTER_MODE_KEY, getTesterMode, setTesterMode } from "@/lib/tester-mode";

const teachers = [
  { id: 1, name: "GV thỉnh giảng", nameRaw: "GV thỉnh giảng", type: "GUEST", org: "Ngoài trường", availabilitySlots: [] },
  { id: 2, name: "GV cơ hữu", nameRaw: "GV cơ hữu", type: "RESIDENT", org: "VJU", availabilitySlots: [] },
];

vi.mock("@/context/AppDataContext", () => ({
  useAppData: () => ({
    data: { numDays: 7, slotsPerDay: 12, teachers, classes: [] },
    loading: false,
    generateAllTeacherAvailability: vi.fn(),
    generateTeacherAvailability: vi.fn(),
    updateManualTeacher: vi.fn(),
    addManualTeacher: vi.fn(),
  }),
}));

const BULK = /Khai toàn bộ giờ rảnh/i;
const SINGLE = /Tự động khai giờ rảnh/i;

beforeAll(() => {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
});

beforeEach(() => {
  setTesterMode(false);
  localStorage.clear();
});

describe("Chế độ kiểm thử (TC-18..TC-20)", () => {
  it("TC-18: mặc định tắt - không có nút tự sinh giờ rảnh", () => {
    expect(getTesterMode()).toBe(false);
    render(<TeacherAvailabilityPage role="assistant" />);
    expect(screen.queryByRole("button", { name: BULK })).not.toBeInTheDocument();
    render(<TeacherEditDrawer data={{ numDays: 7, slotsPerDay: 12, teachers, classes: [] }} teacher={teachers[0]} onClose={vi.fn()} />);
    expect(screen.queryByRole("button", { name: SINGLE })).not.toBeInTheDocument();
  });

  it("TC-19/TC-20: bật trên thanh trên cùng thì hiện nút, tắt lại thì ẩn", async () => {
    const user = userEvent.setup();
    render(
      <>
        <AppTopbar role="assistant" collapsed={false} onToggleSidebar={vi.fn()} onChangeRole={vi.fn()} />
        <TeacherAvailabilityPage role="assistant" />
      </>,
    );
    const toggle = screen.getByRole("button", { name: "Chế độ kiểm thử" });
    expect(toggle).toHaveAttribute("aria-pressed", "false");

    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    expect(localStorage.getItem(TESTER_MODE_KEY)).toBe("1");
    expect(screen.getByRole("button", { name: BULK })).toBeInTheDocument();

    await user.click(toggle);
    expect(localStorage.getItem(TESTER_MODE_KEY)).toBe("0");
    expect(screen.queryByRole("button", { name: BULK })).not.toBeInTheDocument();
  });

  it("vai trò khác không thấy công tắc và chế độ bị tắt khi đổi vai trò", () => {
    setTesterMode(true);
    render(<AppTopbar role="gdct" collapsed={false} onToggleSidebar={vi.fn()} onChangeRole={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Chế độ kiểm thử" })).not.toBeInTheDocument();
    expect(getTesterMode()).toBe(false);
  });

  it("ngăn kéo giảng viên (mode full) hiện nút đơn lẻ khi bật chế độ", () => {
    setTesterMode(true);
    render(<TeacherEditDrawer data={{ numDays: 7, slotsPerDay: 12, teachers, classes: [] }} teacher={teachers[0]} onClose={vi.fn()} />);
    expect(screen.getByRole("button", { name: SINGLE })).toBeInTheDocument();
  });
});

describe("Viền đỏ nút hành động (TC-02)", () => {
  it("outline/secondary có viền màu primary ở trạng thái thường và hover", () => {
    const css = readFileSync(resolve(__dirname, "../../frontend/src/app.css"), "utf8");
    const normal = css.match(/\[data-variant='outline'\],\s*\[data-slot='button'\]\[data-variant='secondary'\] \{([^}]*)\}/);
    const hover = css.match(/\[data-variant='secondary'\]:hover:not\(:disabled\) \{([^}]*)\}/);
    expect(normal?.[1]).toMatch(/border-color:\s*color-mix\(in oklch, var\(--primary\)/);
    expect(hover?.[1]).toMatch(/border-color:\s*var\(--primary\)/);
  });
});
