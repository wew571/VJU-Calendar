import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import SchedulePage from "@/presentation/pages/SchedulePage";
import { useAppData } from "@/context/AppDataContext";
import { DEFAULT_FILTER } from "@/adapters/scheduleView";

vi.mock("@/context/AppDataContext", () => ({ useAppData: vi.fn() }));
vi.mock("@/presentation/timetable/LessonGridBoard", () => ({
  default: ({ onMoveLesson, detailed }) => (
    <button data-detailed={String(Boolean(detailed))} onClick={() => onMoveLesson(1, 4)}>Drop</button>
  ),
}));

afterEach(cleanup);

function drop(extra = {}) {
  const doMoveLesson = vi.fn();
  const onPendingMoveChange = vi.fn();
  useAppData.mockReturnValue({
    data: { classes: [{ sectionId: 1, classCode: "A01", programParts: ["CT"] }],
      teachers: [], courses: [], params: { numDays: 6, slotsPerDay: 13 } },
    guestResult: { lessons: [{ id: 1, teacherId: 1, teacherType: "GUEST", teacherName: "Test",
      courseName: "Math", slot: 1, duration: 2, day: 0, period: 1 }] },
    doMoveLesson, ...extra,
  });
  render(<SchedulePage role="assistant" filter={DEFAULT_FILTER} onFilterChange={vi.fn()}
    onPendingMoveChange={onPendingMoveChange} />);
  fireEvent.click(screen.getByText("Drop"));
  return { doMoveLesson, onPendingMoveChange };
}

function apply() {
  fireEvent.click(screen.getByRole("button", { name: "Áp dụng" }));
  fireEvent.click(screen.getByRole("button", { name: "Xác nhận cập nhật" }));
}

it("protects a pending move and releases navigation only after applying", async () => {
  const { doMoveLesson, onPendingMoveChange } = drop();
  expect(onPendingMoveChange).toHaveBeenLastCalledWith(true);
  expect(window.dispatchEvent(new Event("beforeunload", { cancelable: true }))).toBe(false);
  apply();
  await screen.findByText(/Đã cập nhật bản nháp/);
  expect(doMoveLesson).toHaveBeenCalledWith(1, 4);
  await waitFor(() => expect(onPendingMoveChange).toHaveBeenLastCalledWith(false));
  expect(window.dispatchEvent(new Event("beforeunload", { cancelable: true }))).toBe(true);
});

it.each([true, false])("only asks for reasons on overridable conflicts (%s)", async (overridable) => {
  const { doMoveLesson } = drop();
  const body = overridable ? { conflict: { roomFull: true } } : { locked: true };
  doMoveLesson.mockRejectedValue({ status: 409, body });
  apply();
  await waitFor(() => expect(doMoveLesson).toHaveBeenCalled());
  if (overridable) expect(await screen.findByRole("textbox", { name: /Lý do/ })).toBeVisible();
  else {
    expect(screen.queryByText("Ô này đang có vấn đề")).toBeNull();
    expect(screen.getByRole("button", { name: "Áp dụng" })).toBeEnabled();
  }
});

it("keeps detailed=false on normal view even when lesson count is small", () => {
  useAppData.mockReturnValue({
    data: { classes: [{ sectionId: 1, classCode: "A01", programParts: ["CT"] }],
      teachers: [], courses: [], params: { numDays: 7, slotsPerDay: 12 } },
    guestResult: { lessons: [{ id: 1, teacherId: 1, teacherType: "GUEST", teacherName: "Test",
      courseName: "Math", slot: 1, duration: 2, day: 0, period: 1 }] },
    doMoveLesson: vi.fn(),
  });
  render(<SchedulePage role="assistant" filter={DEFAULT_FILTER} onFilterChange={vi.fn()} />);
  expect(screen.getByText("Drop")).toHaveAttribute("data-detailed", "false");
});

it("does not leave a selected draft while a move awaits confirmation", async () => {
  const showOfficial = vi.fn().mockResolvedValue(true);
  drop({ plan: { name: "A" }, showOfficial });
  const back = screen.getByRole("button", { name: "Về lịch chính thức" });
  expect(back).toBeDisabled();
  fireEvent.click(back);
  expect(showOfficial).not.toHaveBeenCalled();
  apply();
  await waitFor(() => expect(back).toBeEnabled());
});
