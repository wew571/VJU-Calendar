import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import TeacherAvailabilityPage from "@/presentation/pages/TeacherAvailabilityPage";

let appData;

vi.mock("@/context/AppDataContext", () => ({
  useAppData: () => appData,
}));

beforeEach(() => {
  localStorage.clear();
  appData = {
    data: {
      classes: [],
      teachers: [
        { id: 1, name: "Giảng viên thỉnh giảng", nameRaw: "Giảng viên thỉnh giảng", type: "GUEST" },
        { id: 2, name: "Giảng viên cơ hữu", nameRaw: "Giảng viên cơ hữu", type: "RESIDENT" },
      ],
    },
    loading: false,
  };
});

describe("resident availability profile", () => {
  it("opens on the resident list and shows the selected profile data", async () => {
    render(<TeacherAvailabilityPage role="resident" teacherId={2} />);

    expect(screen.getByRole("tab", { name: /cơ hữu/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByRole("tab", { name: /thỉnh giảng/ })).not.toBeInTheDocument();
    expect(screen.getByText(/Đang xem hồ sơ Giảng viên cơ hữu/)).toBeInTheDocument();

    expect(screen.getByRole("cell", { name: "Giảng viên cơ hữu" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("explains when no resident profile exists in the loaded data", () => {
    appData = {
      ...appData,
      data: { ...appData.data, teachers: [appData.data.teachers[0]] },
    };

    render(<TeacherAvailabilityPage role="resident" teacherId={2} />);

    expect(screen.getByText("Chưa có hồ sơ giảng viên cơ hữu trong dữ liệu.")).toBeInTheDocument();
    expect(screen.getByText(/Chưa có hồ sơ giảng viên cơ hữu trong dữ liệu hiện tại\./))
      .toBeInTheDocument();
  });
});
