import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { listPlans, changePlan } from "../../frontend/src/services/schedulerService";
import SavedSchedulesPage from "../../frontend/src/presentation/pages/SavedSchedulesPage";

vi.mock("../../frontend/src/services/schedulerService", () => ({
  changePlan: vi.fn(),
  listPlans: vi.fn(async () => ({
    plans: ["A", "B"].map((planId, i) => ({ planId, datasetId: "same", name: planId,
      ownerId: 1, creator: "test", status: "draft", baseRevision: 1, version: 1, stale: i === 1 })),
    assistants: [], userId: 1,
  })),
  getPlan: async (planId) => ({ lessons: [{ id: 1, courseName: "Toán", teacherId: 1,
    teacherName: "An", slot: planId === "A" ? 0 : 1 }], slotsPerDay: 13, total: 1 }),
}));

it("compares saved lessons and blocks stale application", async () => {
  render(<SavedSchedulesPage role="assistant" />);
  const select = await screen.findByLabelText("So sánh với");
  fireEvent.change(select, { target: { value: "B" } });
  expect(await screen.findByText("1 buổi khác nhau")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "B" }));
  expect(screen.getByRole("button", { name: "Áp dụng" }).disabled).toBe(true);
});

it("requires a reason for return, separates approval from publication", async () => {
  const pending = { planId: "P", ownerId: 2, sharedWith: 1, status: "submitted", name: "Mẫu", version: 2 };
  const data = { plans: [pending], userId: 1, assistants: [] };
  listPlans.mockResolvedValueOnce(data).mockResolvedValueOnce({
    ...data, plans: [{ ...pending, status: "approved", version: 3 }],
  });
  changePlan.mockResolvedValueOnce({ plan: { ...pending, status: "approved" } });
  render(<SavedSchedulesPage role="assistant" />);
  const back = await screen.findByRole("button", { name: "Trả lại" });
  expect(back.disabled).toBe(true);
  expect(screen.queryByRole("button", { name: "Áp dụng" })).toBeNull();
  fireEvent.change(screen.getByLabelText("Lý do trả lại"), { target: { value: "Cần sửa" } });
  expect(back.disabled).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "Duyệt" }));
  expect(await screen.findByRole("button", { name: "Công bố" })).toBeTruthy();
  expect(changePlan).toHaveBeenCalledWith(pending, "approve", {});
});

it("offers revalidation only for independently published changes", async () => {
  listPlans.mockResolvedValueOnce({ userId: 1, assistants: [], plans: [
    { planId: "Z", ownerId: 2, sharedWith: 1, status: "approved", name: "Z", version: 3,
      stale: true, canMerge: true },
  ] });
  render(<SavedSchedulesPage role="assistant" />);
  expect(await screen.findByText(/kiểm tra lại xung đột/)).toBeVisible();
  await waitFor(() => expect(screen.getByRole("button", { name: "Công bố" })).toBeEnabled());
});
