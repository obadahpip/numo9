import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import type { CashRemedy } from "./api";
import { NegativeBalanceNotice, remedyHref } from "./NegativeBalanceNotice";

/**
 * F-07-T06 — the panel's remedy buttons come from the server's suggestions for each shortfall: a
 * transfer from a funded account opens the transfer dialog pre-filled (from, to, amount, date);
 * the Shareholder-loan entry opens a new journal pre-filled (Dr the account / Cr the loan); the
 * form's own remedy comes after them, and at most two are shown.
 */
const ORG = "refined";
const PETTY_BANK = "b1b1b1b1-0000-4000-8000-000000000003";
const CHEQUING = "b1b1b1b1-0000-4000-8000-000000000001";
const PETTY_GL = "10001000-0000-4000-8000-000000000001";
const LOAN_GL = "29002900-0000-4000-8000-000000000002";

const TRANSFER: CashRemedy = {
  kind: "transfer",
  label: "Fund Petty Cash from TD Chequing",
  amount: "994.17",
  date: "2026-06-15",
  from_account: { id: CHEQUING, name: "TD Chequing", balance: "5000.00" },
  to_account: { id: PETTY_BANK, name: "Petty Cash" },
};
const LOAN: CashRemedy = {
  kind: "shareholder_loan",
  label: "Record as owner paid (Shareholder Loan)",
  amount: "994.17",
  date: "2026-06-15",
  narration: "Owner funded Petty Cash",
  entry: "Dr 1000 Petty Cash 994.17 / Cr 2900 Shareholder Loan 994.17",
  lines: [
    {
      account: { id: PETTY_GL, code: "1000", name: "Petty Cash" },
      debit: "994.17",
      credit: "0.00",
    },
    {
      account: { id: LOAN_GL, code: "2900", name: "Shareholder Loan" },
      debit: "0.00",
      credit: "994.17",
    },
  ],
};
const SHORTFALL = {
  account: { id: PETTY_GL },
  message: "Petty Cash would be −994.17 on 15 Jun 2026",
  remedies: [TRANSFER, LOAN],
};

it("suggested remedies become the panel's buttons and open the pre-filled screens", async () => {
  const navigate = vi.fn();
  const formRemedy = vi.fn();
  renderWithIntl(
    <NegativeBalanceNotice
      state="block"
      shortfalls={[SHORTFALL]}
      org={ORG}
      navigate={navigate}
      remedies={[{ id: "receive", label: "Record money coming in", onSelect: formRemedy }]}
    />,
  );
  const group = screen.getByRole("group", { name: "Ways to fix it" });
  const buttons = within(group).getAllByRole("button");
  expect(buttons.map((b) => b.textContent)).toEqual([
    "Fund Petty Cash from TD Chequing ($994.17)",
    "Record as owner paid — Shareholder Loan ($994.17)",
  ]); // at most two: the form's own remedy is left out
  await userEvent.click(buttons[0]!);
  expect(navigate).toHaveBeenLastCalledWith(
    `/o/${ORG}/banking/transfer?from=${CHEQUING}&to=${PETTY_BANK}&amount=994.17&date=2026-06-15`,
  );
  await userEvent.click(buttons[1]!);
  expect(navigate).toHaveBeenLastCalledWith(
    `/o/${ORG}/accounting/journals/new?date=2026-06-15&narration=Owner+funded+Petty+Cash` +
      `&debit=${PETTY_GL}&credit=${LOAN_GL}&amount=994.17`,
  );
});

it("without suggestions (or without org) the form's own remedy is shown", () => {
  renderWithIntl(
    <NegativeBalanceNotice
      state="warn"
      shortfalls={[{ ...SHORTFALL, remedies: [] }]}
      org={ORG}
      remedies={[{ id: "receive", label: "Record money coming in", onSelect: () => {} }]}
      reason=""
      onReasonChange={() => {}}
    />,
  );
  expect(screen.getByRole("button", { name: "Record money coming in" })).toBeInTheDocument();
});

it("remedyHref encodes the organisation and every value", () => {
  expect(remedyHref("a b", { ...TRANSFER, amount: "1000.00" })).toBe(
    `/o/a%20b/banking/transfer?from=${CHEQUING}&to=${PETTY_BANK}&amount=1000.00&date=2026-06-15`,
  );
});
