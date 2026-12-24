import { expect, it, vi } from "vitest";
import { importCommit, lecturersCommit } from "@/services/schedulerService";
import { apiPost } from "@/services/api";

vi.mock("@/services/api", () => ({ apiPost: vi.fn() }));

it("binds each confirmation to its own preview", () => {
  importCommit("merge", "first");
  lecturersCommit("roster");
  importCommit("replace", "second");
  expect(apiPost.mock.calls).toEqual([
    ["/api/manual/import/commit", { mode: "merge", importId: "first" }],
    ["/api/manual/lecturers/commit", { importId: "roster" }],
    ["/api/manual/import/commit", { mode: "replace", importId: "second" }],
  ]);
});
