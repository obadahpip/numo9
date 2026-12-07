import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl, testFormatMessage } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { MiniCalendarData } from "./api";
import { DEADLINES, deadline, json, MAPLE } from "./fixtures";
import { MiniCalendar } from "./MiniCalendar";

/**
 * O-04-T16 — the organisation mini-calendar (K-05 widget; exported for the O-05 portal home).
 * Acceptance: the widget equals the list — every row of the widget's answer is on its day in the
 * grid and in the list under it, and another month shows exactly the rows the organisation list
 * API returns for that month. The backend half (widget rows == list rows) is
 * tests/test_deadlines_widget.py.
 */

const DATA: MiniCalendarData = {
  month: "2026-07",
  range: { from: "2026-06-29", to: "2026-08-02" },
  items: DEADLINES.slice(0, 3),
  next: DEADLINES.slice(1, 3),
};

afterEach(() => vi.restoreAllMocks());

function show(data: MiniCalendarData = DATA) {
  return renderWithIntl(
    <MiniCalendar
      org={MAPLE}
      data={data}
      locale="en-CA"
      t={testFormatMessage()}
      today="2026-07-20"
    />,
  );
}

it("draws each row on its day with its icon, and the next ones below", async () => {
  const { container } = show();
  const grid = screen.getByRole("group", { name: "Deadlines this month" });
  expect(within(grid).getAllByRole("button", { name: /2026, 1 deadline$/ })).toHaveLength(2);
  const days = [...container.querySelectorAll("button[data-mini-day]")].map((b) =>
    b.getAttribute("data-mini-day"),
  );
  expect(days).toEqual(["2026-07-15", "2026-07-31"]); // 3 Aug is outside the grid
  expect(screen.getByRole("heading", { name: "Next due" })).toBeVisible();
  const rows = [...container.querySelectorAll("[data-mini-row]")].map((r) =>
    r.getAttribute("data-mini-row"),
  );
  expect(rows).toEqual(DATA.next.map((d) => d.id)); // the list equals the widget's rows
  await expectNoAxeViolations(container);
});

it("a day shows its rows; another month comes from the organisation list", async () => {
  const august = [
    deadline({ id: "a1", due_date: "2026-08-14", type: "payroll_remittance" }),
    deadline({ id: "a2", due_date: "2026-08-31", type: "qst_return" }),
  ];
  const asked: URL[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = new URL(String(input), "http://numo9.test");
    asked.push(url);
    return json({ range: {}, count: 2, deadlines: august });
  });
  const user = userEvent.setup();
  const { container } = show();
  await user.click(container.querySelector("button[data-mini-day='2026-07-15']")!);
  expect(screen.getByRole("heading", { name: /^On / })).toBeVisible();
  expect(
    [...container.querySelectorAll("[data-mini-row]")].map((r) => r.getAttribute("data-mini-row")),
  ).toEqual(["d0"]);
  await user.click(screen.getByRole("button", { name: "Next month" }));
  await waitFor(() =>
    expect(container.querySelector("button[data-mini-day='2026-08-14']")).not.toBeNull(),
  );
  expect(asked[0]!.pathname).toBe(`/api/v1/o/${MAPLE}/deadlines`);
  expect([asked[0]!.searchParams.get("from"), asked[0]!.searchParams.get("to")]).toEqual([
    "2026-07-27",
    "2026-09-06",
  ]);
  const days = [...container.querySelectorAll("button[data-mini-day]")].map((b) =>
    b.getAttribute("data-mini-day"),
  );
  expect(days).toEqual(["2026-08-14", "2026-08-31"]); // exactly the list's rows
  await user.click(screen.getByRole("button", { name: "Previous month" }));
  await waitFor(() =>
    expect(container.querySelector("button[data-mini-day='2026-07-15']")).not.toBeNull(),
  );
  expect(asked).toHaveLength(1); // the widget's own month needs no request
});

it("all caught up", () => {
  show({ ...DATA, items: [], next: [] });
  expect(screen.getByText(/You're all caught up/)).toBeVisible();
});
