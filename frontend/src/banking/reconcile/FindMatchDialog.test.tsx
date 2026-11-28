import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { bankAccount, ORG, serveJson } from "../fixtures";
import type { FindResults, ReconcileLine } from "./api";
import { FindMatchDialog } from "./FindMatchDialog";
import { SplitDialog } from "./SplitDialog";

/**
 * F-05-T13 — Find & match: multi-select with the live difference, Match disabled until the
 * difference is 0.00, Space ticks / ↑↓ move, bills marked as not payable yet; Split: the created
 * part defaults to what the matched parts leave, Split and match disabled until 0.00 is left.
 */
afterEach(() => vi.unstubAllGlobals());

const ID = bankAccount().id;
const line = (amount: string, description: string): ReconcileLine => ({
  id: "l1",
  date: "2026-05-14",
  amount,
  description,
  payee: "",
  reference: "",
  status: "uncoded",
  reconciled: false,
});
const invoice = (n: string, contact: string, open: string, date: string) => ({
  id: `inv-${n}`,
  number: `INV-${n}`,
  contact: { id: `c-${n}`, name: contact },
  date,
  due_date: null,
  total: open,
  open_balance: open,
});
const FOUND: FindResults = {
  invoices: [
    invoice("0201", "Lakeshore Kitchens", "1250.00", "2026-05-02"),
    invoice("0204", "Harbour Interiors", "2000.00", "2026-05-04"),
    invoice("0209", "Birch & Co.", "1152.50", "2026-05-06"),
    invoice("0210", "Birch & Co.", "980.00", "2026-05-07"),
  ],
  bills: [
    {
      id: "bill-1",
      number: "BILL-0007",
      supplier_invoice_no: "A-1",
      contact: { id: "s1", name: "Office Depot" },
      date: "2026-05-05",
      due_date: null,
      total: "100.00",
      amount_due: "100.00",
      payable: false,
    },
  ],
  ledger_lines: [],
};

const account = (id: string, code: string, name: string, type: string, subtype: string) => ({
  id,
  code,
  name,
  type,
  subtype,
  subtype_label: "",
  system_role: "",
  is_bank: false,
  depth: 1,
  has_children: false,
});

function serve(urls: string[], found: FindResults = FOUND) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        if (url.includes("/reconcile/find")) return { body: found };
        if (url.includes("/accounts?status=active"))
          return {
            body: {
              count: 2,
              results: [
                account("fees", "6150", "Bank fees", "expense", "operating_expense"),
                account("sales", "4000", "Sales", "revenue", "revenue"),
              ],
            },
          };
        if (url.includes("/bank-transactions/tax-default")) return { body: { code: "" } };
        return { status: 404, body: {} };
      }),
    ),
  );
}

const difference = () =>
  within(screen.getByLabelText("Totals")).getByText("Difference").nextElementSibling!;

it("Match is disabled until the ticked rows total the line to the cent", async () => {
  const urls: string[] = [];
  serve(urls);
  const onMatch = vi.fn(async () => true);
  const onOpenChange = vi.fn();
  const user = userEvent.setup();
  renderWithIntl(
    <FindMatchDialog
      org={ORG}
      account={ID}
      line={line("4402.50", "DEPOSIT 3 CHEQUES")}
      currency="CAD"
      window={7}
      open
      onOpenChange={onOpenChange}
      onMatch={onMatch}
      busy={false}
      refusal={null}
    />,
  );
  const dialog = await screen.findByRole("dialog", {
    name: "Find & match — DEPOSIT 3 CHEQUES · $4,402.50",
  });
  await within(dialog).findByText("Invoice INV-0201");
  const find = new URL(
    urls.find((u) => u.includes("/reconcile/find"))!,
    "http://x",
  );
  expect(find.searchParams.get("from")).toBe("2026-05-07");
  expect(find.searchParams.get("to")).toBe("2026-05-21");
  expect(find.searchParams.get("kinds")).toBe("invoice,bill,ledger");

  const match = within(dialog).getByRole("button", { name: "Match" });
  expect(match).toBeDisabled();
  await user.click(screen.getByRole("checkbox", { name: "Select Invoice INV-0201" }));
  expect(difference()).toHaveTextContent("$3,152.50");
  expect(match).toBeDisabled();
  await user.click(screen.getByRole("checkbox", { name: "Select Invoice INV-0204" }));
  await user.click(screen.getByRole("checkbox", { name: "Select Invoice INV-0209" }));
  expect(difference()).toHaveTextContent("$0.00");
  expect(
    within(screen.getByLabelText("Totals")).getByText("Selected").nextElementSibling,
  ).toHaveTextContent("$4,402.50");
  expect(screen.getByText("Exact total")).toBeInTheDocument();
  expect(match).toBeEnabled();

  // A bill counts as money out: the difference moves and Match is disabled again.
  await user.click(screen.getByRole("checkbox", { name: "Select Bill BILL-0007" }));
  expect(difference()).toHaveTextContent("$100.00");
  expect(match).toBeDisabled();
  expect(
    screen.getByText("Bill payments from reconciliation aren't available yet"),
  ).toBeInTheDocument();
  await user.click(screen.getByRole("checkbox", { name: "Select Bill BILL-0007" }));

  await user.click(match);
  expect(onMatch).toHaveBeenCalledWith(
    {
      ledger_lines: [],
      invoices: [
        { invoice: "inv-0201", amount: "1250.00" },
        { invoice: "inv-0204", amount: "2000.00" },
        { invoice: "inv-0209", amount: "1152.50" },
      ],
      bills: [],
    },
    "Matched to 3 items",
  );
  await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
});

it("Space ticks the focused row and the arrow keys move between rows", async () => {
  serve([]);
  const user = userEvent.setup();
  renderWithIntl(
    <FindMatchDialog
      org={ORG}
      account={ID}
      line={line("1250.00", "E-TRANSFER")}
      currency="CAD"
      window={7}
      open
      onOpenChange={() => {}}
      onMatch={async () => true}
      busy={false}
      refusal={null}
    />,
  );
  const first = await screen.findByRole("checkbox", { name: "Select Invoice INV-0201" });
  first.focus();
  await user.keyboard(" ");
  expect(first).toBeChecked();
  fireEvent.keyDown(first, { key: "ArrowDown" });
  expect(screen.getByRole("checkbox", { name: "Select Invoice INV-0204" })).toHaveFocus();
  fireEvent.keyDown(document.activeElement!, { key: "ArrowUp" });
  expect(first).toHaveFocus();
  expect(screen.getByRole("button", { name: "Match" })).toBeEnabled();
});

it("shows the server's refusal in the window", async () => {
  serve([]);
  renderWithIntl(
    <FindMatchDialog
      org={ORG}
      account={ID}
      line={line("100.00", "X")}
      currency="CAD"
      window={7}
      open
      onOpenChange={() => {}}
      onMatch={async () => false}
      busy={false}
      refusal="Bills can't be paid from reconciliation yet."
    />,
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Bills can't be paid from reconciliation yet.",
  );
});

it("Split: the created part is what is left; Split and match only at 0.00 left", async () => {
  serve([], {
    invoices: [invoice("0230", "Maple Leaf Supply", "2000.00", "2026-05-10")],
    bills: [],
    ledger_lines: [],
  });
  const onSplit = vi.fn(async () => true);
  const user = userEvent.setup();
  renderWithIntl(
    <SplitDialog
      org={ORG}
      account={ID}
      line={line("1946.30", "DEPOSIT STRIPE PAYOUT")}
      currency="CAD"
      window={7}
      open
      onOpenChange={() => {}}
      onSplit={onSplit}
      busy={false}
      refusal={null}
    />,
  );
  const dialog = await screen.findByRole("dialog", {
    name: "Split — DEPOSIT STRIPE PAYOUT · $1,946.30",
  });
  const submit = within(dialog).getByRole("button", { name: "Split and match" });
  expect(submit).toBeDisabled();
  await user.click(await screen.findByRole("checkbox", { name: "Select Invoice INV-0230" }));
  expect(screen.getByLabelText("Amount")).toHaveValue("-53.70");
  const left = () =>
    within(screen.getByLabelText("Totals")).getByText("Left to split").nextElementSibling!;
  expect(left()).toHaveTextContent("$0.00");
  expect(submit).toBeDisabled(); // no account for the created part yet

  const box = screen.getByRole("combobox", { name: "Account" });
  await user.click(box);
  await user.type(box, "6150");
  await user.click(await screen.findByRole("option", { name: /Bank fees/ }));
  expect(submit).toBeEnabled();

  await user.clear(screen.getByLabelText("Amount"));
  await user.type(screen.getByLabelText("Amount"), "-50.00");
  expect(left()).toHaveTextContent("-$3.70");
  expect(submit).toBeDisabled();
  await user.clear(screen.getByLabelText("Amount"));
  await user.type(screen.getByLabelText("Amount"), "-53.70");
  await user.type(screen.getByLabelText("Description"), "Stripe fee");
  await user.click(submit);
  expect(onSplit).toHaveBeenCalledWith({
    ledger_lines: [],
    invoices: [{ invoice: "inv-0230", amount: "2000.00" }],
    bills: [],
    remainder: { account: "fees", description: "Stripe fee" },
  });
});
