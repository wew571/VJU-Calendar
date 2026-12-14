import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DENSITY_LEVELS, densityLevel, densityRanges } from "@/adapters/dayPeriod";
import DensityNavigator from "@/presentation/schedule/DensityNavigator";

describe("dayPeriod — thang mật độ bản đồ nhiệt (FB-28)", () => {
  it("chuẩn hóa bậc mật độ khi max <= 5 và khi co giãn với max > 5", () => {
    expect(DENSITY_LEVELS).toBe(5);
    expect(densityLevel(0, 5)).toBe(0);
    expect(densityLevel(-2, 5)).toBe(0);
    expect(densityLevel(1, 3)).toBe(1);
    expect(densityLevel(3, 3)).toBe(3);

    // Khi cao điểm = 14 lớp, 1..14 được co giãn đều thành 5 bậc (d1..d5)
    expect(densityLevel(1, 14)).toBe(1);
    expect(densityLevel(3, 14)).toBe(2);
    expect(densityLevel(8, 14)).toBe(3);
    expect(densityLevel(11, 14)).toBe(4);
    expect(densityLevel(14, 14)).toBe(5);
  });

  it("sinh chú giải khoảng lớp thật khớp từng bậc cho nhiều cao điểm khác nhau", () => {
    expect(densityRanges(0)).toEqual([]);
    expect(densityRanges(3)).toEqual([
      { level: 1, from: 1, to: 1, label: "1" },
      { level: 2, from: 2, to: 2, label: "2" },
      { level: 3, from: 3, to: 3, label: "3" },
    ]);

    const ranges14 = densityRanges(14);
    expect(ranges14).toHaveLength(5);
    expect(ranges14[0].from).toBe(1);
    expect(ranges14[4].to).toBe(14);
    for (let i = 1; i < ranges14.length; i++) {
      expect(ranges14[i].from).toBe(ranges14[i - 1].to + 1);
    }
  });
});

describe("DensityNavigator — Bản đồ nhiệt tuần (FR-D4 / FB-28)", () => {
  function sampleView() {
    // 7 ngày x 4 tiết, cao điểm 10 lớp tại Thứ 2 tiết 2
    const grid = Array.from({ length: 7 }, () => [0, 0, 0, 0]);
    grid[0][0] = 2;
    grid[0][1] = 10;
    grid[6][3] = 5;
    return { grid, numDays: 7, slotsPerDay: 4, maxDensity: 10 };
  }

  it("hiển thị đủ tiêu đề, ma trận ngày x tiết, chú giải màu và vô hiệu hóa ô trống", () => {
    render(<DensityNavigator view={sampleView()} activeCell={null} onPickCell={vi.fn()} />);

    expect(screen.getByText("Số lớp học cùng lúc")).toBeInTheDocument();
    expect(screen.getByText(/cao điểm 10 lớp/i)).toBeInTheDocument();
    expect(screen.getByText("T2")).toBeInTheDocument();
    expect(screen.getByText("CN")).toBeInTheDocument();
    expect(screen.getByText("trống")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Bỏ chọn" })).not.toBeInTheDocument();

    const emptyCell = screen.getByRole("button", { name: "Thứ 3 tiết 1, 0 lớp" });
    expect(emptyCell).toBeDisabled();
    expect(emptyCell.closest("td")).toHaveClass("d0");

    const peakCell = screen.getByRole("button", { name: "Thứ 2 tiết 2, 10 lớp" });
    expect(peakCell).toBeEnabled();
    expect(peakCell).toHaveTextContent("10");
    expect(peakCell.closest("td")).toHaveClass("d5");

    const sundayCell = screen.getByRole("button", { name: "Chủ nhật tiết 4, 5 lớp" });
    expect(sundayCell).toBeEnabled();
    expect(sundayCell.closest("td")).toHaveClass("d3");
  });

  it("cho phép bấm chọn một ô và bấm lại hoặc bấm Bỏ chọn để hủy lọc", async () => {
    const user = userEvent.setup();
    const onPickCell = vi.fn();
    const view = sampleView();

    const { rerender } = render(
      <DensityNavigator view={view} activeCell={null} onPickCell={onPickCell} />,
    );

    const cellMonP1 = screen.getByRole("button", { name: "Thứ 2 tiết 1, 2 lớp" });
    await user.click(cellMonP1);
    expect(onPickCell).toHaveBeenCalledWith({ day: 0, period: 0 });

    rerender(
      <DensityNavigator view={view} activeCell={{ day: 0, period: 0 }} onPickCell={onPickCell} />,
    );
    expect(cellMonP1.closest("td")).toHaveClass("picked");

    await user.click(cellMonP1);
    expect(onPickCell).toHaveBeenLastCalledWith(null);

    await user.click(screen.getByRole("button", { name: "Bỏ chọn" }));
    expect(onPickCell).toHaveBeenLastCalledWith(null);
  });
});
