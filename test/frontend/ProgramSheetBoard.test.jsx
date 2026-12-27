import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import ProgramSheetBoard from "@/presentation/timetable/ProgramSheetBoard";

const sampleLessons = [
  {
    id: 1,
    courseName: "Giải tích 1",
    teacherName: "TS. Lê Xuân Thanh",
    day: 0,
    period: 1,
    duration: 4,
    roomType: "LT",
    location: "Hòa Lạc",
    cohortParts: ["VJU2026"],
    programParts: ["BCSE"],
    programLabel: "BCSE",
    expectedStudents: 150,
  },
  {
    id: 2,
    courseName: "Triết học Mác - Lênin",
    teacherName: "Phòng Đào tạo điều phối",
    day: 1,
    period: 5,
    duration: 3,
    roomType: "LT",
    location: "Hòa Lạc",
    cohortParts: ["VJU2025"],
    programParts: ["ECE"],
    programLabel: "ECE",
    boQua: true,
    credits: 3,
  },
];

describe("ProgramSheetBoard FATE layout", () => {
  it("hiện tab khóa, hàng nghỉ trưa 12:00–12:50, sĩ số cột, ẩn CN trống và danh sách Phòng ĐT", () => {
    render(<ProgramSheetBoard lessons={sampleLessons} numDays={7} slotsPerDay={10} />);

    expect(screen.getByRole("tab", { name: "VJU2026" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "VJU2025" })).toBeInTheDocument();
    expect(screen.getByText("BCSE (150)")).toBeInTheDocument();
    expect(screen.getAllByText("Nghỉ trưa").length).toBeGreaterThan(0);
    expect(screen.getAllByText("12:00–12:50").length).toBeGreaterThan(0);
    expect(screen.queryByText("Chủ nhật")).not.toBeInTheDocument();
    expect(screen.getByText(/Học phần do Phòng Đào tạo/)).toBeInTheDocument();
    expect(screen.getByText(/Triết học Mác - Lênin \(3 TC\)/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "VJU2026" }));
    expect(screen.getByText("BCSE (150)")).toBeInTheDocument();
    expect(screen.queryByText(/ECE/)).not.toBeInTheDocument();
  });
});
