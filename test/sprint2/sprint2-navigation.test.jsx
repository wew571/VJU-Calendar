import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "@/App";

vi.mock("@/context/EventLogContext", () => ({ EventLogProvider: ({ children }) => children }));
vi.mock("@/context/AppDataContext", () => ({ AppDataProvider: ({ children }) => children }));
vi.mock("@/components/layout/theme-switcher", () => ({ ThemeSwitcher: () => null }));
vi.mock("@/services/api", () => ({
  getAuthSession: vi.fn().mockResolvedValue({
    authenticated: true,
    user: { username: "qa", role: "assistant", program: null, teacherId: null },
    csrfToken: "qa-token",
  }),
  login: vi.fn(),
  logout: vi.fn(),
}));
vi.mock("@/presentation/Footer", () => ({ default: () => null }));
vi.mock("@/presentation/pages/ManualEntryPage", () => ({ default: () => <div data-testid="route-manual" /> }));
vi.mock("@/presentation/pages/GuidePage", () => ({ default: () => <div data-testid="route-guide" /> }));
vi.mock("@/presentation/pages/HistoryPage", () => ({ default: () => <div data-testid="route-history" /> }));
vi.mock("@/presentation/pages/DataPage", () => ({
  default: ({ sub }) => <div data-testid="route-data">{sub}</div>,
}));
vi.mock("@/presentation/pages/SchedulePage", () => ({
  default: ({ filter, onFilterChange }) => (
    <div data-testid="route-schedule">
      <output data-testid="route-filter">{JSON.stringify(filter)}</output>
      <input aria-label="QA schedule search" value={filter.search} onChange={(event) => onFilterChange({ ...filter, search: event.target.value })} />
    </div>
  ),
}));

// Real App, URL adapter, layout and sidebar. Page bodies/providers are isolated:
// these tests prove shell routing, not backend authorization or page data fetching.
beforeEach(() => {
  localStorage.clear();
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
  window.history.replaceState(null, "", "#p=data&s=availability");
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "#");
  localStorage.clear();
});

function assertRoute(page, title) {
  expect(screen.getByTestId(`route-${page}`)).toBeInTheDocument();
  expect(screen.getByRole("heading", { level: 1, name: title })).toBeInTheDocument();
  const menu = within(document.querySelector("aside"));
  expect(menu.getByRole("button", { name: title })).toHaveClass("glass-nav-active");
}
async function renderApp() {
  const mounted = render(<App />);
  await waitFor(() => expect(document.querySelector('[data-testid^="route-"]')).toBeInTheDocument());
  return mounted;
}
describe("Sprint 2 BL02 — authenticated shell navigation", () => {
  it("S2-B02-01: changing a valid hash updates body, title and menu without reload", async () => {
    await renderApp();
    assertRoute("data", "Giảng viên");
    fireEvent.click(screen.getByRole("button", { name: "Thời khoá biểu" }));
    await waitFor(() => assertRoute("schedule", "Thời khoá biểu"));
  });

  it("S2-B02-02: deep links and remount restore subpage and encoded schedule filters [shell portion]", async () => {
    window.history.replaceState(null, "", "#p=data&s=availability");
    const first = await renderApp();
    expect(screen.getByTestId("route-data")).toHaveTextContent("availability");
    expect(screen.getByRole("heading", { level: 1, name: "Giảng viên" })).toBeInTheDocument();
    first.unmount();
    const hash = "#p=schedule&programs=CSE&khoas=K2025&guest=1&resident=0&search=QA";
    window.history.replaceState(null, "", hash);
    const second = await renderApp();
    const expected = { programs: ["CSE"], khoas: ["K2025"], guest: true, resident: false, search: "QA" };
    expect(JSON.parse(screen.getByTestId("route-filter").textContent)).toMatchObject(expected);
    second.unmount();
    await renderApp();
    assertRoute("schedule", "Thời khoá biểu");
    expect(JSON.parse(screen.getByTestId("route-filter").textContent)).toMatchObject(expected);
  });

  it("S2-B02-03: sidebar navigation preserves the selected route", async () => {
    await renderApp();
    fireEvent.click(screen.getByRole("button", { name: "Thời khoá biểu" }));
    assertRoute("schedule", "Thời khoá biểu");
    fireEvent.click(screen.getByRole("button", { name: "Hướng dẫn sử dụng" }));
    assertRoute("guide", "Hướng dẫn sử dụng");
    fireEvent.click(screen.getByRole("button", { name: "Giảng viên" }));
    assertRoute("data", "Giảng viên");
  });

  it("S2-B02-04: invalid page and subpage redirect to valid URL states [route portion]", async () => {
    window.history.replaceState(null, "", "#p=missing-page");
    const first = await renderApp();
    const validPages = ["manual", "schedule", "data", "history", "guide"];
    await waitFor(() => expect(validPages).toContain(new URLSearchParams(window.location.hash.slice(1)).get("p")));
    expect(screen.getByRole("heading", { level: 1 })).not.toBeEmptyDOMElement();
    first.unmount();
    window.history.replaceState(null, "", "#p=data&s=missing-subpage");
    await renderApp();
    await waitFor(() => expect(["hours", "availability"]).toContain(new URLSearchParams(window.location.hash.slice(1)).get("s")));
    expect(["hours", "availability"]).toContain(screen.getByTestId("route-data").textContent);
  });

  it("S2-B02-06: page and search state stay synchronized to the URL", async () => {
    await renderApp();
    const replace = vi.spyOn(window.history, "replaceState");
    fireEvent.click(screen.getByRole("button", { name: "Thời khoá biểu" }));
    await waitFor(() => expect(new URLSearchParams(window.location.hash.slice(1)).get("p")).toBe("schedule"));
    for (const value of ["Q", "QA", "QA-CSE19"]) {
      fireEvent.change(screen.getByRole("textbox", { name: "QA schedule search" }), { target: { value } });
    }
    await waitFor(() => expect(replace).toHaveBeenCalled());
    expect(new URLSearchParams(window.location.hash.slice(1)).get("search")).toBe("QA-CSE19");
  });
});
