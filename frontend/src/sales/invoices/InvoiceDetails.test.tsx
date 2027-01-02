import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl, testFormatMessage } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import type { InvoiceListRow } from "./api";
import { invoice, INVOICE_ID, ORG, serveJson } from "./fixtures";
import { InvoiceDetails, invoiceHistory } from "./InvoiceDetails";

/** Z-03 — an invoice opened inside the list: lines, totals, history and the usual actions. */
afterEach(() => vi.unstubAllGlobals());

const posted = invoice({
  number: "104",
  status: "approved",
  status_label: "Approved",
  approved_at: "2026-06-16T14:00:00Z",
  sent_at: "2026-06-16T15:00:00Z",
  amount_paid: "100.00",
  amount_due: "465.00",
  taxes: [{ key: "hst_on", name: "HST (ON)", amount: "65.00" }],
});
const row = {
  kind: "invoice",
  id: INVOICE_ID,
  status: "approved",
  overdue: true,
  url: `/o/${ORG}/sales/invoices/${INVOICE_ID}`,
} as InvoiceListRow;

function serve(answer: () => { status?: number; body: unknown }, permissions: string[] = []) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) =>
        url.endsWith("/my-permissions")
          ? { body: { permissions } }
          : url.endsWith(`/invoices/${INVOICE_ID}`)
            ? answer()
            : { status: 404, body: {} },
      ),
    ),
  );
}

it("tells the invoice's history, newest first, with the day it went overdue", () => {
  const events = invoiceHistory(posted, true, testFormatMessage(), "en-CA");
  expect(events.map((e) => [e.id, e.title, e.tone])).toEqual([
    ["due", "Went overdue", "attention"],
    ["sent", "Emailed to the customer", "default"],
    ["approved", "Approved and posted", "default"],
  ]);
  const draft = invoiceHistory(invoice({ due_date: null }), false, testFormatMessage(), "en-CA");
  expect(draft.map((e) => e.id)).toEqual(["dated"]);
});

it("shows the lines, the taxes by name and what is left to pay", async () => {
  serve(() => ({ body: posted }), ["sales.invoices.write"]);
  const { container } = renderWithIntl(<InvoiceDetails org={ORG} row={row} />);
  const table = await screen.findByRole("table", { name: "Lines" });
  expect(within(table).getByRole("row", { name: /Design consultation/ })).toHaveTextContent(
    "$250.00",
  );
  expect(container.querySelector('[data-total="hst_on"]')).toHaveTextContent("HST (ON)$65.00");
  expect(container.querySelector('[data-total="paid"]')).toHaveTextContent("-$100.00");
  expect(container.querySelector('[data-total="due"]')).toHaveTextContent("Amount due$465.00");
  expect(screen.getByRole("link", { name: "Open the invoice" })).toHaveAttribute("href", row.url);
  expect(await screen.findByRole("button", { name: "Send again" })).toBeEnabled();
  await expectNoAxeViolations(container);
});

it("offers sending only to someone who may write invoices", async () => {
  serve(() => ({ body: posted }));
  renderWithIntl(<InvoiceDetails org={ORG} row={row} />);
  await screen.findByRole("table", { name: "Lines" });
  expect(screen.queryByRole("button", { name: "Send again" })).toBeNull();
});

it("says when the lines didn't load, and Try again loads them", async () => {
  let down = true;
  serve(() => (down ? { status: 500, body: {} } : { body: posted }));
  const user = userEvent.setup();
  renderWithIntl(<InvoiceDetails org={ORG} row={row} />);
  expect(await screen.findByText("The lines couldn't be loaded")).toBeVisible();
  down = false;
  await user.click(screen.getByRole("button", { name: "Try again" }));
  await waitFor(() => expect(screen.getByRole("table", { name: "Lines" })).toBeVisible());
});
