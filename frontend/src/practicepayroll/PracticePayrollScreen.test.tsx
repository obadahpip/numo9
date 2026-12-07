import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { actionFor } from "./api";
import {
  BIRCH,
  BIRCH_SCHEDULE,
  CEDAR,
  HARBOUR,
  HARBOUR_RUN,
  MAPLE,
  MAPLE_RUN,
  overview,
  PRACTICE,
} from "./fixtures";
import { PracticePayrollScreen } from "./PracticePayrollScreen";

/**
 * N-10-T06 — practice payroll overview: figures, filter chips with counts, one row per assigned
 * organisation with next pay date, run, status chip (icon + word), remittance due and the action
 * that opens the organisation (Run payroll with the period pre-selected, Continue / Open run, Set up
 * a pay schedule); the filter in the address; empty and error states.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(body: unknown, status = 200) {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        return { status, body };
      }),
    ),
  );
  return urls;
}

it("lists the organisations with their next pay and the action into the organisation", async () => {
  const urls = serve(overview());
  const { container } = renderWithIntl(<PracticePayrollScreen practice={PRACTICE} />);
  const table = await screen.findByRole("table", { name: "Organisations and their next pay" });
  expect(urls[0]).toBe(`/api/v1/practice/payroll/overview?practice=${PRACTICE}`);
  expect(
    screen.getByText("Organisations you run payroll for · today December 6, 2026"),
  ).toBeVisible();
  const rows = within(table).getAllByRole("row").slice(1);
  expect(rows.map((r) => within(r).getByRole("rowheader").textContent)).toEqual([
    "Harbour Café Ltd.",
    "Maple & Pine Supply Co.",
    "Birch Holdings Inc.1 off-cycle run open",
    "Cedar Ridge Landscaping",
  ]);
  const [harbour, maple, birch, cedar] = rows as [
    HTMLElement,
    HTMLElement,
    HTMLElement,
    HTMLElement,
  ];
  expect(harbour).toHaveTextContent("December 4, 2026");
  expect(harbour).toHaveTextContent("2 days late");
  expect(harbour).toHaveTextContent("2026-49 · Calculated");
  expect(within(harbour).getByText("Overdue")).toBeVisible();
  expect(
    within(harbour).getByRole("link", { name: "Continue run 2026-49: Harbour Café Ltd." }),
  ).toHaveAttribute("href", `/o/${HARBOUR}/payroll/runs/${HARBOUR_RUN}`);
  expect(maple).toHaveTextContent("Awaiting approval");
  expect(maple).toHaveTextContent("December 15, 2026 · $14,212.30");
  expect(
    within(maple).getByRole("link", { name: "Open run 2026-25: Maple & Pine Supply Co." }),
  ).toHaveAttribute("href", `/o/${MAPLE}/payroll/runs/${MAPLE_RUN}`);
  expect(birch).toHaveTextContent("Due in 9 days");
  expect(birch).toHaveTextContent("Not started");
  expect(
    within(birch).getByRole("link", { name: "Run payroll: Birch Holdings Inc." }),
  ).toHaveAttribute(
    "href",
    `/o/${BIRCH}/payroll/runs/new?schedule=${BIRCH_SCHEDULE}&period_start=2026-12-01`,
  );
  expect(cedar).toHaveTextContent("No pay schedule");
  expect(
    within(cedar).getByRole("link", { name: "Set up a pay schedule: Cedar Ridge Landscaping" }),
  ).toHaveAttribute("href", `/o/${CEDAR}/payroll/settings#pay-schedules`);
  expect(screen.getByText("4 organisations · most urgent first")).toBeVisible();
  await expectNoAxeViolations(container);
});

it("figures and chips filter the list; the filter goes into the address", async () => {
  serve(overview());
  const user = userEvent.setup();
  window.history.replaceState(null, "", `/p/${PRACTICE}/payroll`);
  renderWithIntl(<PracticePayrollScreen practice={PRACTICE} initialFilter="attention" />);
  const table = await screen.findByRole("table");
  expect(within(table).getAllByRole("row")).toHaveLength(4); // header + 3 needing attention
  expect(screen.getByRole("button", { name: "Needs attention 3" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await user.click(screen.getByRole("button", { name: "Remittances due 2" }));
  expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(3);
  expect(window.location.search).toBe("?filter=remittances");
  await user.click(screen.getByRole("button", { name: /^1\s*Overdue$/ }));
  expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(2);
  await user.click(screen.getByRole("button", { name: "All 4" }));
  expect(window.location.search).toBe("");
  await user.type(screen.getByLabelText("Search organisation"), "birch");
  const left = within(screen.getByRole("table")).getAllByRole("row").slice(1);
  expect(left).toHaveLength(1);
  await user.click(screen.getByRole("button", { name: "No pay schedule 1" }));
  expect(screen.getByText("No organisation matches this filter.")).toBeVisible();
});

it("practice admins switch between their organisations and the whole practice", async () => {
  const urls = serve(overview({ scope: "all", scopes: ["mine", "all"] }));
  const user = userEvent.setup();
  renderWithIntl(<PracticePayrollScreen practice={PRACTICE} />);
  await user.click(await screen.findByRole("button", { name: "My organisations" }));
  expect(urls.at(-1)).toContain("scope=mine");
});

it("empty: explains assignment; error: retry", async () => {
  serve(overview({ results: [], counts: { ...overview().counts, all: 0 } }));
  const { unmount } = renderWithIntl(<PracticePayrollScreen practice={PRACTICE} />);
  expect(await screen.findByText("No organisation to run payroll for yet")).toBeVisible();
  expect(screen.getByRole("link", { name: "Open directory" })).toHaveAttribute(
    "href",
    `/p/${PRACTICE}/directory`,
  );
  unmount();
  serve({ detail: "Not found." }, 404);
  renderWithIntl(<PracticePayrollScreen practice={PRACTICE} />);
  expect(await screen.findByText("Payroll didn't load")).toBeVisible();
  expect(screen.getByRole("button", { name: "Try again" })).toBeVisible();
});

it("actionFor: a draft or calculated run continues, submitted / approved opens", () => {
  const [harbour, maple, birch, cedar] = overview().results;
  expect(actionFor(harbour!).kind).toBe("continue");
  expect(actionFor(maple!).kind).toBe("open");
  expect(actionFor(birch!).kind).toBe("run");
  expect(actionFor(cedar!).kind).toBe("setUp");
});
