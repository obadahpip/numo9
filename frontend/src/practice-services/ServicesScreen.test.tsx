import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { json, PRACTICE, SERVICES } from "./fixtures";
import { ServicesScreen } from "./ServicesScreen";

/**
 * O-01-T10 — services list (wireframe o01-600): service + code, category, billing, price today,
 * next price, tax code, "Client sees" chip; search; category filter; archived behind a toggle
 * with its count; empty state offering the starter set (o01-602). No axe violations.
 */

function mockApi(services = SERVICES) {
  const calls: { method: string; url: string }[] = [];
  let list = services;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://numo9.test");
    const method = init?.method ?? "GET";
    calls.push({ method, url: url.pathname + url.search });
    if (url.pathname.endsWith("/csrf")) return json({ csrfToken: "t" });
    if (url.pathname === "/api/v1/practice/services/starter") {
      list = SERVICES;
      return json({ practice: PRACTICE, count: 5, archived_count: 0, services: [] });
    }
    if (url.pathname === "/api/v1/practice/services")
      return json({ practice: PRACTICE, count: list.length, archived_count: 1, services: list });
    return json({}, 404);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

it("lists live services with prices, next price and the client chip", async () => {
  const calls = mockApi();
  const { container } = renderWithIntl(<ServicesScreen practice={PRACTICE} />);
  const grid = await screen.findByRole("grid", { name: "Services" });
  expect(calls[0]!.url).toBe(`/api/v1/practice/services?practice=${PRACTICE}&archived=all`);
  const rows = within(grid).getAllByRole("row").slice(1);
  expect(rows).toHaveLength(2); // the archived one is hidden
  expect(rows[0]).toHaveTextContent("Monthly bookkeeping");
  expect(rows[0]).toHaveTextContent("SVC-001");
  expect(rows[0]).toHaveTextContent("$350.00");
  expect(rows[0]).toHaveTextContent("$375.00 from 2027-01-01");
  expect(rows[0]).toHaveTextContent("Portal");
  expect(rows[1]).toHaveTextContent("$12.00 / employee");
  expect(rows[1]).toHaveTextContent("Internal only");
  await expectNoAxeViolations(container);
}, 30_000);

it("searches, shows archived services on demand", async () => {
  mockApi();
  const user = userEvent.setup();
  renderWithIntl(<ServicesScreen practice={PRACTICE} />);
  const grid = await screen.findByRole("grid", { name: "Services" });
  await user.type(screen.getByPlaceholderText("Search services"), "payroll");
  await waitFor(() => expect(within(grid).getAllByRole("row")).toHaveLength(2));
  expect(within(grid).getAllByRole("row")[1]).toHaveTextContent("Payroll run");
  await user.clear(screen.getByPlaceholderText("Search services"));
  await user.click(screen.getByRole("checkbox", { name: "Show archived (1)" }));
  await waitFor(() => expect(within(grid).getAllByRole("row")).toHaveLength(4));
  expect(screen.getByText("Old review").parentElement).toHaveTextContent("Archived");
}, 30_000);

it("offers the starter set on the empty state", async () => {
  const calls = mockApi([]);
  const user = userEvent.setup();
  renderWithIntl(<ServicesScreen practice={PRACTICE} />);
  expect(await screen.findByRole("heading", { name: "Add your first service" })).toBeVisible();
  expect(screen.getAllByRole("button", { name: "New service" })).toHaveLength(2);
  await user.click(screen.getByRole("button", { name: "Add the starter set (5)" }));
  expect(await screen.findByRole("grid", { name: "Services" })).toBeVisible();
  expect(calls.some((c) => c.method === "POST" && c.url.includes("/services/starter"))).toBe(true);
  expect(await screen.findByText("5 starter services added.")).toBeInTheDocument();
}, 30_000);

it("shows the error state with retry", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(json({}, 500));
  renderWithIntl(<ServicesScreen practice={PRACTICE} />);
  expect(await screen.findByText("We couldn't load your services.")).toBeVisible();
  expect(screen.getByRole("button", { name: "Try again" })).toBeVisible();
}, 30_000);
