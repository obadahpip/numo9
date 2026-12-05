import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { ORG, serveJson } from "../fixtures";
import { linesInRange, loanOf, type PenaltySuggestion } from "./api";
import { LoanScheduleDrill } from "./LoanScheduleDrill";
import { TaxSuggestionCard } from "./TaxSuggestionCard";

/**
 * FN-05-T12 — finance report screens: the loan drill shows the schedule lines of the figure's
 * period with status and journal; the tax-adjustment suggestion card (interest report, tax / side
 * by side) shows the penalty interest and its draft journal lines, creates the draft once and then
 * links to it; zero state when nothing is to adjust.
 */
afterEach(() => vi.unstubAllGlobals());

const PERIOD = { date_from: "2026-07-01", date_to: "2026-07-31" };
const SUGGESTION: PenaltySuggestion = {
  kind: "penalty_interest",
  ...PERIOD,
  amount: "75.00",
  bills: [{ bill: "BILL-0007", supplier: "Cedar Supply Co.", amount: "75.00" }],
  account: "6055",
  category: "fines_penalties",
  schedule1_line: "128",
  lines: [
    { account: "3560", debit: "75.00", credit: "0.00", book: "tax" },
    {
      account: "6055",
      debit: "0.00",
      credit: "75.00",
      book: "tax",
      tax_category: "fines_penalties",
    },
  ],
  existing: null,
};

const line = (n: number, date: string, status: "posted" | "scheduled") => ({
  n,
  due: date,
  date,
  opening: "1000.00",
  payment: "100.00",
  extra: "0.00",
  interest: "5.00",
  principal: "95.00",
  closing: "905.00",
  cumulative_interest: "5.00",
  status,
  negative_amortisation: false,
  posted_journal: status === "posted" ? { id: "j1", number: "1042", date, status: "posted" } : null,
  draws: null,
  repayments: null,
});

test("helpers: loan of a drill and lines in a range", () => {
  expect(loanOf({ loan: "L1", account: "2690" })).toBe("L1");
  expect(loanOf({ account: "2690" })).toBeNull();
  const lines = [line(1, "2027-01-01", "posted"), line(2, "2027-02-01", "scheduled")];
  expect(linesInRange(lines, { from: "2027-01-15", to: "2027-03-31" }).map((l) => l.n)).toEqual([
    2,
  ]);
  expect(linesInRange(lines, { to: "2027-01-31" }).map((l) => l.n)).toEqual([1]);
});

test("the loan drill lists the schedule lines of the period", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson(() => ({
        body: { lines: [line(1, "2027-01-01", "posted"), line(2, "2027-02-01", "scheduled")] },
      })),
    ),
  );
  renderWithIntl(
    <LoanScheduleDrill org={ORG} loan="L1" range={{ from: "2027-01-01", to: "2027-01-31" }} />,
  );
  expect(await screen.findByText(/No\. 1/)).toBeInTheDocument();
  expect(screen.queryByText(/No\. 2/)).not.toBeInTheDocument();
  expect(screen.getByText("Posted")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Journal 1042" })).toHaveAttribute(
    "href",
    `/o/${ORG}/accounting/journals/j1`,
  );
  expect(screen.getByRole("link", { name: "Open the loan" })).toHaveAttribute(
    "href",
    `/o/${ORG}/finance/loans/L1?tab=schedule`,
  );
});

test("the suggestion card creates the draft once, then links to it", async () => {
  let created = false;
  const fetch = vi.fn(
    serveJson((url, init) => {
      if (init?.method === "POST") {
        created = true;
        return {
          status: 201,
          body: {
            ...SUGGESTION,
            existing: { id: "e1", number: null, status: "draft", date: "2026-07-31" },
          },
        };
      }
      expect(url).toContain("tax-adjustments/penalty-interest?date_from=2026-07-01");
      return { body: SUGGESTION };
    }),
  );
  vi.stubGlobal("fetch", fetch);
  renderWithIntl(<TaxSuggestionCard org={ORG} period={PERIOD} />);
  expect(await screen.findByText(/Not-deductible penalty interest/)).toBeInTheDocument();
  expect(screen.getByText(/Schedule 1 line 128/)).toBeInTheDocument();
  expect(screen.getByText(/Dr 3560/)).toBeInTheDocument();
  expect(screen.getByText(/Cr 6055/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Create draft" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Draft journal created");
  expect(created).toBe(true);
  expect(screen.getByRole("link", { name: /Already drafted/ })).toHaveAttribute(
    "href",
    `/o/${ORG}/accounting/journals/e1`,
  );
  expect(screen.queryByRole("button", { name: "Create draft" })).not.toBeInTheDocument();
});

test("zero state: nothing to adjust", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(serveJson(() => ({ body: { ...SUGGESTION, amount: "0.00", lines: [], bills: [] } }))),
  );
  renderWithIntl(<TaxSuggestionCard org={ORG} period={PERIOD} />);
  expect(await screen.findByText(/nothing to adjust/)).toBeInTheDocument();
});
