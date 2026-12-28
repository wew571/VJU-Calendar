import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import SchedulePage from "@/presentation/pages/SchedulePage";
import { useAppData } from "@/context/AppDataContext";
import { DEFAULT_FILTER } from "@/adapters/scheduleView";

vi.mock("@/context/AppDataContext", () => ({ useAppData: vi.fn() }));
vi.mock("@/presentation/timetable/LessonGridBoard", () => ({
  default: ({ onMoveLesson, onPlace, detailed }) => (
    <div>
      <button data-detailed={String(Boolean(detailed))} onClick={() => onMoveLesson(1, 4)}>Drop</button>
      {onPlace && <button onClick={() => onPlace(1, 4)}>QuickPlace</button>}
    </div>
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

it("auto unlocks, moves, and relocks immediately on quick-place for Excel import locks", async () => {
  const doMoveLesson = vi.fn();
  const doRelockMoveSection = vi.fn().mockResolvedValue({ classCode: "ECE2006" });
  useAppData.mockReturnValue({
    data: {
      classes: [{
        sectionId: 1, classCode: "ECE2006", courseName: "Thủy lực", programParts: ["ECE"],
        duration: 2, sectionChot: { by: "Nhập từ Excel", at: "2026-12-28T19:48:00", tuFile: true },
      }],
      teachers: [], courses: [], params: { numDays: 7, slotsPerDay: 12 },
    },
    guestResult: { lessons: [{ id: 1, classCode: "ECE2006", courseName: "Thủy lực",
      teacherId: 1, teacherType: "GUEST", teacherName: "Test", slot: 60, duration: 2, day: 5, period: 0 }] },
    doMoveLesson,
    doRelockMoveSection,
  });
  render(<SchedulePage role="assistant" filter={DEFAULT_FILTER} onFilterChange={vi.fn()} />);
  fireEvent.click(screen.getByText("QuickPlace"));
  await waitFor(() => expect(doRelockMoveSection).toHaveBeenCalledWith(1, 4));
  expect(doMoveLesson).not.toHaveBeenCalled();
  expect(await screen.findByText(/Đã tự bỏ chốt, dời ECE2006/)).toBeVisible();
});

it("shows 1-step inline confirmation dialog before relock-moving a manually locked class", async () => {
  const doMoveLesson = vi.fn();
  const doRelockMoveSection = vi.fn().mockResolvedValue({ classCode: "BCE4005" });
  useAppData.mockReturnValue({
    data: {
      classes: [{
        sectionId: 1, classCode: "BCE4005", courseName: "Thực tập", programParts: ["ECE"],
        duration: 2, sectionChot: { by: "Trợ lý khoa A", at: "2026-12-28T10:00:00", note: "GV xác nhận" },
      }],
      teachers: [], courses: [], params: { numDays: 7, slotsPerDay: 12 },
    },
    guestResult: { lessons: [{ id: 1, classCode: "BCE4005", courseName: "Thực tập",
      teacherId: 1, teacherType: "GUEST", teacherName: "Test", slot: 60, duration: 2, day: 5, period: 0 }] },
    doMoveLesson,
    doRelockMoveSection,
  });
  render(<SchedulePage role="assistant" filter={DEFAULT_FILTER} onFilterChange={vi.fn()} />);
  fireEvent.click(screen.getByText("QuickPlace"));

  // Chưa gọi API trước khi người dùng xác nhận trong popup 1 bước
  expect(doRelockMoveSection).not.toHaveBeenCalled();
  expect(await screen.findByText("Xác nhận bỏ chốt, dời giờ & chốt lại")).toBeVisible();
  expect(screen.getByText(/Trợ lý khoa A/)).toBeVisible();

  fireEvent.click(screen.getByRole("button", { name: "Bỏ chốt, dời giờ & chốt lại" }));
  await waitFor(() => expect(doRelockMoveSection).toHaveBeenCalledWith(1, 4, { confirmManualLock: true }));
  expect(doMoveLesson).not.toHaveBeenCalled();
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
