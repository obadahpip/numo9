import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { bankAccount, ORG, serveJson } from "../fixtures";
import type { ReconciliationReport } from "./api";
import { ReconciliationReportScreen } from "./ReconciliationReport";

/**
 * F-05-T14 — the reconciliation report screen: summary with the difference chip, explained-by
 * figures, the unreconciled statement lines and unpresented ledger items with their totals, the
 * footnote, and PDF / Excel export links to `report/export` for the same date. The export's rows
 * are the screen's rows in the same order (backend/tests/test_reconciliation_report_export.py).
 */
afterEach(() => vi.unstubAllGlobals());

const ID = bankAccount().id;

const REPORT: ReconciliationReport = {
  bank_account: { id: ID, name: "Business Chequing" },
  as_of: "2026-05-31",
  enabled: true,
  opening_balance: "9880.00",
  opening_date: "2026-01-01",
  statement_balance: "18402.11",
  statement_balance_source: "statement",
  reconciled_balance: "18402.11",
  difference: "0.00",
  ledger_balance: "17461.74",
  progress: { reconciled: 38, total: 39 },
  unreconciled_lines: {
    count: 1,
    total: "0.00",
    results: [
      {
        id: "s1",
        date: "2026-05-31",
        amount: "0.00",
        description: "INTEREST PAID",
        payee: "",
        reference: "",
        status: "uncoded",
        reconciled: false,
      },
    ],
  },
  unpresented: {
    count: 2,
    total: "-940.37",
    results: [
      {
        ref: "j1:2",
        journal: { id: "j1", number: "JE-001042" },
        line: 2,
        date: "2026-05-29",
        amount: "-1640.37",
        kind: "spend",
        source: { type: "banking.banktransaction", id: "t1" },
        contact: "Harbour Movers",
        description: "Cheque 1042",
      },
      {
        ref: "j2:2",
        journal: { id: "j2", number: "JE-001043" },
        line: 2,
        date: "2026-05-30",
        amount: "700.00",
        kind: "receive",
        source: { type: "banking.banktransaction", id: "t2" },
        contact: "Birch & Co.",
        description: "Deposit",
      },
    ],
  },
};

function serve(urls: string[], report = REPORT) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        if (url.includes("/reconcile/report")) return { body: report };
        return { status: 404, body: {} };
      }),
    ),
  );
}

it("shows the summary, the items with their totals and the footnote", async () => {
  serve([]);
  renderWithIntl(<ReconciliationReportScreen org={ORG} account={ID} />);
  expect(
    await screen.findByRole("heading", { name: "Bank reconciliation — Business Chequing" }),
  ).toBeInTheDocument();
  expect(screen.getByText(/As at 31 May 2026 · Statement balance entered for/)).toBeInTheDocument();
  // Green at $0.00.
  expect(screen.getByText("Difference $0.00").closest("[data-difference-chip]")!.className).toMatch(
    /success/,
  );

  const summary = document.querySelector("[data-summary]")!;
  expect(Array.from(summary.children).map((cell) => cell.textContent)).toEqual([
    "Statement balance",
    "$18,402.11",
    "Reconciled ledger balance",
    "$18,402.11",
    "Difference",
    "$0.00",
  ]);
  const explained = document.querySelector("[data-explained]")!;
  expect(Array.from(explained.children).map((cell) => cell.textContent)).toEqual([
    "Unreconciled statement lines (1)",
    "$0.00",
    "Unpresented ledger items (2)",
    "-$940.37",
    "Ledger balance",
    "$17,461.74",
  ]);

  const items = screen.getByRole("table", { name: "Unpresented ledger items" });
  const rows = within(items).getAllByRole("row");
  expect(rows.map((row) => row.textContent)).toEqual([
    "DateJournalDescriptionAmount",
    "29 May 2026JE-001042Harbour Movers · Cheque 1042-$1,640.37",
    "30 May 2026JE-001043Birch & Co. · Deposit$700.00",
    "Total unpresented ledger items-$940.37",
  ]);
  expect(within(items).getByRole("link", { name: "JE-001042" })).toHaveAttribute(
    "href",
    `/o/${ORG}/accounting/journals/j1`,
  );
  const lines = screen.getByRole("table", { name: "Unreconciled statement lines" });
  expect(within(lines).getByText("INTEREST PAID")).toBeInTheDocument();

  expect(screen.getByText("38 of 39 lines reconciled.")).toBeInTheDocument();
  expect(
    screen.getByText("Reconciled since the opening reconciled balance ($9,880.00 on 1 Jan 2026)."),
  ).toBeInTheDocument();
});

it("exports PDF and Excel for the date on screen; Update runs another date", async () => {
  const urls: string[] = [];
  serve(urls);
  const user = userEvent.setup();
  renderWithIntl(<ReconciliationReportScreen org={ORG} account={ID} />);
  const group = await screen.findByRole("group", { name: "Export" });
  const base = `/api/v1/o/${ORG}/bank-accounts/${ID}/reconcile/report/export`;
  expect(within(group).getByRole("link", { name: "PDF" })).toHaveAttribute(
    "href",
    `${base}?file=pdf&as_of=2026-05-31`,
  );
  expect(within(group).getByRole("link", { name: "Excel (.xlsx)" })).toHaveAttribute(
    "href",
    `${base}?file=xlsx&as_of=2026-05-31`,
  );
  const date = screen.getByLabelText("As at");
  await user.clear(date);
  await user.type(date, "2026-04-30");
  await user.click(screen.getByRole("button", { name: "Update" }));
  await waitFor(() => expect(urls.at(-1)).toContain("/reconcile/report?as_of=2026-04-30"));
});

it("the difference chip is not green while the difference isn't 0.00", async () => {
  serve([], { ...REPORT, difference: "-12.00" });
  renderWithIntl(<ReconciliationReportScreen org={ORG} account={ID} />);
  const chip = await screen.findByText("Difference -$12.00");
  expect(chip.closest("[data-difference-chip]")).not.toBeNull();
  expect(chip.closest("[data-difference-chip]")!.className).not.toMatch(/success/);
});
