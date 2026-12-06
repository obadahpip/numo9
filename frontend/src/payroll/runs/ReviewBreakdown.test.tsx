import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { explainUrl } from "./explainApi";
import { explanationAtMaximum } from "./explainFixtures";
import { RUN_ID } from "./fixtures";
import { PayRunWizardScreen } from "./PayRunWizardScreen";
import { breakdownOf } from "./ReviewBreakdown";
import { calculatedRun, JULIEN, MAYA, reviewGrid } from "./reviewFixtures";
import { runUrl } from "./runApi";

/**
 * N-04-T26 — the per-employee breakdown of the review step: CPP / QPP, EI / QPIP, income tax,
 * other deductions, net and employer cost per employee with totals; "CPP max reached" badge and
 * the §3.5 sentence; every computed amount opens "Explain this deduction" on its steps; `E`
 * explains the selected employee, arrows move between rows.
 */
afterEach(() => vi.unstubAllGlobals());

const BASE = runUrl("org-1", RUN_ID);

/** A cell's text without the decorative ⓘ of its explain button. */
const text = (cell: HTMLElement) => (cell.textContent ?? "").replace("\u24D8", "");

function serve() {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        calls.push(url);
        if (url.startsWith(`${BASE}/lines?`)) return { body: reviewGrid() };
        if (url.endsWith("/explain")) return { body: explanationAtMaximum() };
        return { body: calculatedRun() };
      }),
    ),
  );
  return calls;
}

async function openReview() {
  renderWithIntl(<PayRunWizardScreen org="org-1" id={RUN_ID} />);
  return screen.findByRole("table", {
    name: "Breakdown of 3 employees: gross, source deductions, net pay and employer cost",
  });
}

it("breaks each employee down with totals, the CPP max badge and its sentence", async () => {
  serve();
  const table = await openReview();
  // A calculated run opens on step 3.
  expect(screen.getByRole("listitem", { current: "step" })).toHaveTextContent("Review");
  const maya = within(table).getByRole("row", { name: /Maya Chen/ });
  const cells = within(maya).getAllByRole("cell").map(text);
  expect(cells).toEqual([
    "ON",
    "$2,615.38",
    "$65.20",
    "$42.63",
    "$382.10",
    "$20.00",
    "$2,105.45",
    "$124.88",
  ]);
  // Acceptance: the badge.
  expect(within(maya).getByText("CPP max reached")).toBeInTheDocument();
  expect(
    screen.getByText(
      "Maya Chen reached the 2026 CPP maximum (4,230.45) on this run. No CPP is deducted for the rest of 2026.",
    ),
  ).toBeInTheDocument();
  // Quebec: QPP marked, QPP2 inside; EI + QPIP; Quebec tax in income tax.
  const julien = within(table).getByRole("row", { name: /Julien Tremblay/ });
  const qc = within(julien).getAllByRole("cell").map(text);
  expect(qc.slice(2, 5)).toEqual([
    "$171.15 QPPincl. QPP2 $4.10",
    "$49.24incl. QPIP $12.24",
    "$512.46",
  ]);
  expect(within(julien).queryByText(/max reached/)).toBeNull();
  // Totals equal the rail.
  const totals = within(table).getByRole("row", { name: /Totals/ });
  expect(within(totals).getAllByRole("cell").map(text)).toEqual([
    "$9,019.22",
    "$440.02",
    "$149.86",
    "$1,535.22",
    "$20.00",
    "$6,874.12",
    "$649.82",
  ]);
  await expectNoAxeViolations(document.body);
});

it("an ⓘ opens Explain on the amount's steps", async () => {
  const calls = serve();
  const table = await openReview();
  await userEvent.click(
    within(table).getByRole("button", { name: "Explain CPP / QPP for Maya Chen" }),
  );
  const drawer = await screen.findByRole("dialog", {
    name: "Explain this deduction — Maya Chen · CPP / QPP",
  });
  expect(calls).toContain(explainUrl("org-1", RUN_ID, MAYA.id));
  await waitFor(() => expect(drawer.querySelector('[data-explain-max="cpp"]')).not.toBeNull());
  // Every computed amount of every row has its ⓘ (pension, premiums, tax, net, employer).
  expect(table.querySelectorAll("button[data-explain]")).toHaveLength(15);
});

it("E explains the selected employee; arrows move the selection", async () => {
  const calls = serve();
  const table = await openReview();
  const rows = within(table)
    .getAllByRole("row")
    .filter((r) => r.hasAttribute("data-line"));
  rows[0]!.focus();
  await userEvent.keyboard("{ArrowDown}{ArrowDown}");
  expect(document.activeElement).toBe(rows[2]);
  await userEvent.keyboard("e");
  expect(
    await screen.findByRole("dialog", {
      name: "Explain this deduction — Julien Tremblay · All source deductions",
    }),
  ).toBeInTheDocument();
  expect(calls).toContain(explainUrl("org-1", RUN_ID, JULIEN.id));
});

it("a line without a calculation says so", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) =>
        url.startsWith(`${BASE}/lines?`)
          ? {
              body: reviewGrid({
                lines: [
                  { ...MAYA, statutory: { status: "not_calculated", maxima: [], warnings: [] } },
                ],
              }),
            }
          : { body: calculatedRun() },
      ),
    ),
  );
  renderWithIntl(<PayRunWizardScreen org="org-1" id={RUN_ID} />);
  expect(await screen.findByText("Not calculated")).toBeInTheDocument();
});

it("breakdownOf: other deductions are the deductions that aren't source deductions", () => {
  expect(breakdownOf(MAYA)).toMatchObject({
    pension: 6520,
    premiums: 4263,
    tax: 38210,
    other: 2000,
  });
  expect(breakdownOf(JULIEN)).toMatchObject({ second: 410, qpp: true, qpip: 1224, other: 0 });
});
