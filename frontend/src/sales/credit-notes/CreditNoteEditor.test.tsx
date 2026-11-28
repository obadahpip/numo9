import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { CreditNoteEditor } from "./CreditNoteEditor";
import { CreditThisInvoice } from "./CreditThisInvoice";
import {
  BANK_ID,
  CUSTOMER,
  GATED,
  INVOICE_ID,
  NOTE_ID,
  OPEN_INVOICES,
  ORG,
  REVENUE,
  creditNoteHandler,
  serveJson,
} from "./fixtures";

/**
 * D-06-T09 — the credit note editor: the invoice editor's grid under a red "Credit note" chip; a
 * credit note is entered and approved (saved, then approved, in one click); an approved one is
 * applied to **two invoices in one flow** (one request with both amounts), an amount above an
 * invoice's balance or a total above what is left flagged before anything is sent; a refund is
 * recorded from a bank account; a filed GST/HST period offers the late adjustment; "Credit this
 * invoice" opens the copied draft; a package without credit notes shows the locked panel in place
 * (402, gap-14).
 */
afterEach(() => vi.unstubAllGlobals());

function serve(extra?: Parameters<typeof creditNoteHandler>[1]) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(serveJson(creditNoteHandler(calls, extra))));
  return calls;
}

it("enters a credit note on the invoice grid under a red chip and approves it", async () => {
  const calls = serve();
  const navigate = vi.fn();
  renderWithIntl(<CreditNoteEditor org={ORG} navigate={navigate} />);
  const form = await screen.findByRole("form", { name: "New credit note" });
  expect(within(form).getByText("Credit note").closest("[data-credit-note-chip]")).not.toBeNull();
  const customer = within(form).getByRole("combobox", { name: "Customer" });
  await waitFor(() => expect(within(customer).getAllByRole("option")).toHaveLength(2));
  await userEvent.selectOptions(customer, CUSTOMER);
  await userEvent.type(screen.getByRole("textbox", { name: "Description, line 1" }), "Returned");
  await userEvent.type(screen.getByRole("textbox", { name: "Unit price, line 1" }), "100");
  await userEvent.click(within(form).getByRole("button", { name: "Approve" }));
  await waitFor(() =>
    expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/sales/credit-notes/${NOTE_ID}`),
  );
  const created = calls.find((c) => c.method === "POST" && c.url.endsWith("/credit-notes"))!;
  expect(created.body).toMatchObject({
    customer: CUSTOMER,
    lines: [{ description: "Returned", unit_price: "100.00", account: REVENUE }],
  });
  expect(calls.some((c) => c.url.endsWith(`/${NOTE_ID}/approve`))).toBe(true);
  expect(await screen.findByText(/CN-0001 approved: revenue and sales tax/)).toBeVisible();
  expect(await screen.findByRole("region", { name: "Apply to invoices" })).toBeVisible();
  expect(screen.getByRole("group", { name: "Period" })).toBeVisible(); // the period ribbon
});

it("applies one credit note to two invoices in one flow", async () => {
  const calls = serve();
  renderWithIntl(<CreditNoteEditor org={ORG} id={NOTE_ID} />);
  const panel = await screen.findByRole("region", { name: "Apply to invoices" });
  const first = await within(panel).findByRole("textbox", {
    name: "Amount to apply to INV-0011",
  });
  const second = within(panel).getByRole("textbox", { name: "Amount to apply to INV-0012" });
  await userEvent.type(first, "113.01");
  expect(within(panel).getByRole("alert")).toHaveTextContent("INV-0011 owes only");
  expect(within(panel).getByRole("button", { name: "Apply" })).toBeDisabled();
  await userEvent.clear(first);
  await userEvent.type(first, "113");
  await userEvent.type(second, "114");
  expect(within(panel).getByRole("alert")).toHaveTextContent("more than the");
  await userEvent.clear(second);
  await userEvent.type(second, "100");
  expect(panel.querySelector("[data-apply-total]")).toHaveTextContent("213.00");
  await userEvent.click(within(panel).getByRole("button", { name: "Apply" }));
  await waitFor(() => expect(calls.some((c) => c.url.endsWith("/apply"))).toBe(true));
  const applied = calls.filter((c) => c.url.endsWith("/apply"));
  expect(applied).toHaveLength(1); // both invoices, one request
  expect(applied[0]!.body).toEqual({
    applications: [
      { invoice: OPEN_INVOICES[0]!.id, amount: "113.00" },
      { invoice: OPEN_INVOICES[1]!.id, amount: "100.00" },
    ],
  });
  expect(await screen.findByText("Applied to 2 invoices.")).toBeVisible();
  const list = document.querySelector("[data-applications]") as HTMLElement;
  expect(within(list).getByRole("link", { name: "INV-0011" })).toBeVisible();
  expect(within(list).getByRole("link", { name: "INV-0012" })).toBeVisible();
});

it("records a refund from a bank account", async () => {
  const calls = serve();
  renderWithIntl(<CreditNoteEditor org={ORG} id={NOTE_ID} />);
  const form = await screen.findByRole("region", { name: "Refund to the customer" });
  const bank = within(form).getByRole("combobox", { name: "Paid from" });
  await waitFor(() => expect(within(bank).getAllByRole("option")).toHaveLength(2));
  await userEvent.selectOptions(bank, BANK_ID);
  await userEvent.type(within(form).getByRole("textbox", { name: "Reference" }), "Chq 7");
  await userEvent.click(within(form).getByRole("button", { name: "Record refund" }));
  await waitFor(() => expect(calls.some((c) => c.url.endsWith("/refund"))).toBe(true));
  expect(calls.find((c) => c.url.endsWith("/refund"))!.body).toMatchObject({
    bank_account: BANK_ID,
    amount: "226.00",
    reference: "Chq 7",
  });
  expect(await screen.findByText("Refund recorded.")).toBeVisible();
  expect(document.querySelector("[data-refunds]")).toHaveTextContent("TD Chequing");
});

it("offers the late adjustment when the date is in a filed GST/HST period", async () => {
  let refused = false;
  const calls = serve((url) => {
    if (url.endsWith("/approve") && !refused) {
      refused = true;
      return {
        status: 400,
        body: {
          code: "sales.invoice.filed_period",
          detail: "The GST/HST period 1 Apr – 30 Jun 2026 is filed.",
        },
      };
    }
    return undefined;
  });
  renderWithIntl(<CreditNoteEditor org={ORG} />);
  const form = await screen.findByRole("form", { name: "New credit note" });
  const customer = within(form).getByRole("combobox", { name: "Customer" });
  await waitFor(() => expect(within(customer).getAllByRole("option")).toHaveLength(2));
  await userEvent.selectOptions(customer, CUSTOMER);
  await userEvent.type(screen.getByRole("textbox", { name: "Unit price, line 1" }), "100");
  await userEvent.click(within(form).getByRole("button", { name: "Approve" }));
  expect(await screen.findByText(/is filed/)).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Approve as a late adjustment" }));
  await waitFor(() =>
    expect(
      calls.some(
        (c) =>
          c.url.endsWith("/approve") &&
          (c.body as { late_adjustment?: boolean } | null)?.late_adjustment === true,
      ),
    ).toBe(true),
  );
});

it("credits an invoice: the copied draft opens", async () => {
  const calls = serve();
  const navigate = vi.fn();
  renderWithIntl(
    <CreditThisInvoice
      org={ORG}
      invoice={{ id: INVOICE_ID, status: "approved" }}
      navigate={navigate}
    />,
  );
  await userEvent.click(screen.getByRole("button", { name: "Credit this invoice" }));
  await waitFor(() =>
    expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/sales/credit-notes/${NOTE_ID}`),
  );
  expect(calls.find((c) => c.url.endsWith("/from-invoice"))!.body).toEqual({ invoice: INVOICE_ID });
});

it("offers Credit this invoice only on a posted invoice", () => {
  serve();
  const { container } = renderWithIntl(
    <CreditThisInvoice
      org={ORG}
      invoice={{ id: INVOICE_ID, status: "draft" }}
      navigate={vi.fn()}
    />,
  );
  expect(container).toBeEmptyDOMElement();
});

it("shows the locked panel in place when the package has no credit notes (gap-14)", async () => {
  serve((url) =>
    url.endsWith(`/credit-notes/${NOTE_ID}`) ? { status: 402, body: GATED } : undefined,
  );
  const assign = vi.fn();
  renderWithIntl(<CreditNoteEditor org={ORG} id={NOTE_ID} navigate={assign} />);
  expect(
    await screen.findByRole("heading", { name: "Accounting isn't in this organisation's package" }),
  ).toBeVisible();
  expect(screen.getByText(/included in Complete/)).toBeVisible();
  expect(assign).not.toHaveBeenCalled(); // no redirect
});
