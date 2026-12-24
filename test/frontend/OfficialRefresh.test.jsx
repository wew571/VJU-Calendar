import { act, renderHook, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { AppDataProvider, useAppData } from "@/context/AppDataContext";
import { apiDownload, apiGet } from "@/services/api";
import { getData, getResults } from "@/services/schedulerService";

vi.mock("@/context/EventLogContext", () => ({ useEventLog: () => ({ log: vi.fn() }) }));
vi.mock("@/services/schedulerService", () => ({ getData: vi.fn(), getResults: vi.fn() }));

it("keeps the draft on failure and ignores late official responses", async () => {
  getData.mockResolvedValueOnce({ classes: [], guestResult: "old" });
  getResults.mockResolvedValue({ plan: { status: "draft" }, guestResult: "draft" });
  const { result } = renderHook(useAppData, { wrapper: AppDataProvider });
  await waitFor(() => expect(result.current.guestResult).toBe("draft"));
  getData.mockRejectedValueOnce(new Error("offline"));
  await act(async () => { await result.current.showOfficial(); });
  expect(result.current.guestResult).toBe("draft");
  let late;
  getData.mockImplementationOnce(() => new Promise(resolve => { late = resolve; }))
    .mockResolvedValueOnce({ classes: [], guestResult: "new", residentResult: null });
  await act(async () => {
    const old = result.current.showOfficial();
    await result.current.showOfficial();
    late({ classes: [], guestResult: "stale" });
    await old;
  });
  expect(result.current.guestResult).toBe("new");
  expect(result.current.plan).toBeNull();
});

it("pins downloads to the displayed data or publication", async () => {
  const fetch = vi.spyOn(globalThis, "fetch");
  try {
    for (const [data, expected] of [[{}, {"X-Revision": "7"}],
      [{ publishedPlanId: "p" }, {"X-Published-Plan": "p"}]]) {
      fetch.mockResolvedValueOnce(new Response(JSON.stringify(data), {
        headers: { "X-Dataset-Id": "d", "X-Revision": "7" },
      })).mockResolvedValueOnce(new Response("{}", {status: 409}));
      await apiGet("/api/data");
      await expect(apiDownload("/api/manual/export", {})).rejects.toMatchObject({status: 409});
      expect(fetch.mock.calls.at(-1)[1].headers).toMatchObject(expected);
    }
  } finally { fetch.mockRestore(); }
});
