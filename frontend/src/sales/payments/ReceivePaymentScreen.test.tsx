import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import {
  BANK_ID,
  CUSTOMER,
  OPEN_INVOICES,
  ORG,
  PAYMENT_ID,
  paymentHandler,
  serveJson,
  type Call,
  type Extra,
} from "./fixtures";
import { ReceivePaymentScreen } from "./ReceivePaymentScreen";

/**
 * D-05-T09 — Receive payment: a payment over **three invoices** in a few steps (customer, amount —
 * the table auto-allocates oldest due first — record); the running unallocated amount; an
 * overpayment / prepayment notice in plain language; amounts above an invoice's balance or above
 * the payment flagged before anything is sent; Auto-allocate re-applies the plan after a manual
 * edit; a payment dated before an invoice is warned about; a server refusal is shown.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(extra?: Extra) {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(serveJson(paymentHandler(calls, extra))));
  return calls;
}

async function start(extra?: Extra) {
  const calls = serve(extra);
  const navigate = vi.fn();
  renderWithIntl(<ReceivePaymentScreen org={ORG} navigate={navigate} />);
  const form = await screen.findByRole("group", { name: "Payment details" });
  const customer = within(form).getByRole("combobox", { name: "Customer" });
  await waitFor(() => expect(within(customer).getAllByRole("option")).toHaveLength(2));
  const bank = within(form).getByRole("combobox", { name: "Deposited into" });
  await waitFor(() => expect(bank).toHaveValue(BANK_ID)); // the only bank account, chosen
  await userEvent.selectOptions(customer, CUSTOMER);
  await screen.findByRole("textbox", { name: "Payment for INV-0101" });
  return { calls, navigate, form };
}

const field = (invoice: string) => screen.getByRole("textbox", { name: `Payment for ${invoice}` });
const table = () => document.querySelector("[data-allocation-table]") as HTMLElement;

it("records a payment over three invoices, auto-allocated oldest due first", async () => {
  const { calls, navigate, form } = await start();
  await userEvent.type(within(form).getByRole("textbox", { name: "Amount received" }), "652");
  expect(field("INV-0101")).toHaveValue("113.00");
  expect(field("INV-0102")).toHaveValue("200.00");
  expect(field("INV-0103")).toHaveValue("339.00");
  expect(table().querySelector("[data-unallocated]")).toHaveTextContent("Unallocated $0.00");
  expect(table().querySelector("[data-credit-notice]")).toBeNull();
  await userEvent.type(within(form).getByRole("textbox", { name: "Reference" }), "Cheque 1042");
  await userEvent.click(screen.getByRole("button", { name: "Record payment" }));
  await waitFor(() =>
    expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/sales/payments/${PAYMENT_ID}`),
  );
  const posted = calls.filter((c) => c.method === "POST" && c.url.endsWith("/payments-received"));
  expect(posted).toHaveLength(1);
  expect(posted[0]!.body).toEqual({
    customer: CUSTOMER,
    bank_account: BANK_ID,
    date: expect.any(String),
    amount: "652.00",
    reference: "Cheque 1042",
    allocations: OPEN_INVOICES.map((i) => ({ invoice: i.id, amount: i.amount_due })),
  });
});

it("says in plain language that an overpayment or a prepayment is kept as a credit", async () => {
  const { form } = await start();
  const amount = within(form).getByRole("textbox", { name: "Amount received" });
  await userEvent.type(amount, "700");
  expect(table().querySelector("[data-unallocated]")).toHaveTextContent("Unallocated $48.00");
  expect(table().querySelector("[data-credit-notice]")).toHaveTextContent(
    "Maple Dental paid $48.00 more than the invoices it pays. Numo9 keeps $48.00 as a credit",
  );
  await userEvent.click(screen.getByRole("button", { name: "Clear amounts" }));
  expect(table().querySelector("[data-credit-notice]")).toHaveTextContent(
    "No invoice is paid, so Numo9 keeps all $700.00 as a prepayment credit for Maple Dental",
  );
});

it("flags amounts above an invoice or above the payment; Auto-allocate fixes them", async () => {
  const { form } = await start();
  await userEvent.type(within(form).getByRole("textbox", { name: "Amount received" }), "300");
  expect(field("INV-0102")).toHaveValue("187.00");
  await userEvent.clear(field("INV-0101"));
  await userEvent.type(field("INV-0101"), "113.01");
  expect(within(table()).getByRole("alert")).toHaveTextContent("INV-0101 owes only $113.00");
  expect(screen.getByRole("button", { name: "Record payment" })).toBeDisabled();
  await userEvent.clear(field("INV-0101"));
  await userEvent.type(field("INV-0101"), "113");
  await userEvent.type(field("INV-0103"), "50");
  expect(within(table()).getByRole("alert")).toHaveTextContent(
    "The invoices add up to $50.00 more than the payment",
  );
  // the amount no longer drives the table once it was edited by hand…
  await userEvent.click(screen.getByRole("button", { name: "Auto-allocate" }));
  expect(within(table()).queryByRole("alert")).toBeNull();
  expect(
    [field("INV-0101"), field("INV-0102"), field("INV-0103")].map(
      (f) => (f as HTMLInputElement).value,
    ),
  ).toEqual(["113.00", "187.00", ""]);
});

it("warns when the payment is dated before an invoice it pays, and shows a refusal", async () => {
  const { form } = await start((url, method) =>
    url.endsWith("/payments-received") && method === "POST"
      ? { status: 409, body: { code: "lock.violation", detail: "Bank is locked to 2026-06-30." } }
      : undefined,
  );
  const date = within(form).getByLabelText("Date received");
  await userEvent.clear(date);
  await userEvent.type(date, "2026-05-10");
  await userEvent.type(within(form).getByRole("textbox", { name: "Amount received" }), "200");
  expect(table().querySelector("[data-date-warning]")).toHaveTextContent(
    "This payment is dated before invoice INV-0102",
  );
  await userEvent.click(screen.getByRole("button", { name: "Record payment" }));
  expect(await screen.findByText("Bank is locked to 2026-06-30.")).toBeVisible();
});
