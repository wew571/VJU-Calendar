import { describe, expect, it } from "vitest";
import { getAllowedGroups } from "@/constants/nav";
import { clampPageForRole, clampSubForRole, ROLE_DEFINITIONS } from "@/constants/roles";

describe("role navigation and permissions", () => {
  it("keeps schedule access limited to GĐCT and Trợ lý khoa", () => {
    expect(ROLE_DEFINITIONS.gdct.canSchedule).toBe(true);
    expect(ROLE_DEFINITIONS.assistant.canSchedule).toBe(true);
    expect(ROLE_DEFINITIONS.dpct.canSchedule).toBe(false);
    expect(clampPageForRole("schedule", "dpct")).toBe("data");
  });

  it("grants manual course-data and hours tabs only to assistant among business roles", () => {
    for (const role of ["gdct", "dpct", "resident"]) {
      const groups = getAllowedGroups(role);
      expect(groups.some((group) => group.key === "manual")).toBe(false);
      expect(groups.find((group) => group.key === "data").children.map(({ key }) => key))
        .toEqual(["availability"]);
      expect(clampSubForRole("data", "hours", role)).toBe("availability");
    }
    const assistantGroups = getAllowedGroups("assistant");
    expect(assistantGroups.some((group) => group.key === "manual")).toBe(true);
    expect(assistantGroups.find((group) => group.key === "data").children.map(({ key }) => key))
      .toEqual(["hours", "availability"]);
    expect(clampSubForRole("data", "hours", "assistant")).toBe("hours");
  });

  it("limits the resident profile to availability declaration plus template builder", () => {
    expect(ROLE_DEFINITIONS.resident.canDeclareOwnAvailability).toBe(true);
    expect(ROLE_DEFINITIONS.resident.canManageGuests).toBe(false);
    expect(ROLE_DEFINITIONS.resident.canSchedule).toBe(false);
    expect(getAllowedGroups("resident").map(({ key }) => key)).toEqual(["template", "data"]);
  });

  it("exposes Mẫu thời khóa biểu (template) tab to every authenticated role", () => {
    for (const role of ["assistant", "gdct", "dpct", "resident", "viewer"]) {
      const groups = getAllowedGroups(role);
      expect(groups.some((group) => group.key === "template")).toBe(true);
      expect(clampPageForRole("template", role)).toBe("template");
    }
  });
});
