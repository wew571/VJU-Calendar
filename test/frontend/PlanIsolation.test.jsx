import { expect, it } from "vitest";
import { planStore } from "../../frontend/src/services/planSelection";

it("restores only this account and tab, never sends plan credentials for official data", () => {
  const tab = new Map();
  const first = planStore(tab, 1);
  first.select({ planId: "mine", version: 4, payload: "private" });
  expect(planStore(tab, 1).headers("/api/results")).toEqual({
    "X-Plan-Id": "mine", "X-Plan-Version": "4",
  });
  expect(first.headers("/api/data")).toEqual({});
  expect(first.headers("/api/manual/export")).toEqual({});
  expect(planStore(tab, 2).headers("/api/results")).toEqual({});
  expect(planStore(new Map(), 1).headers("/api/results")).toEqual({});
  expect(JSON.stringify([...tab])).not.toContain("private");
  first.select(null);
  expect(first.headers("/api/results")).toEqual({});
});
