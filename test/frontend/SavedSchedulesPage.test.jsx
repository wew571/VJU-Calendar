import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import SavedSchedulesPage from "../../frontend/src/presentation/pages/SavedSchedulesPage";

vi.mock("../../frontend/src/services/schedulerService", () => ({
  listPlans: async () => ({
    plans: ["A", "B"].map((planId, i) => ({ planId, datasetId: "same", name: planId,
      ownerId: 1, creator: "test", status: "draft", baseRevision: 1, version: 1, stale: i === 1 })),
    assistants: [], userId: 1,
  }),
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
