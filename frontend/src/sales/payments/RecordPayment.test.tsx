import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { invoice } from "@/sales/invoices/fixtures";
import { renderWithIntl } from "@/test/intl";

import {
  BANK_ID,
  CUSTOMER,
  OPEN_INVOICES,
  ORG,
  paymentHandler,
  serveJson,
  type Call,
  type Extra,
} from "./fixtures";
import { InvoicePaymentPanel } from "./InvoicePaymentPanel";
import { ReceivePaymentScreen } from "./ReceivePaymentScreen";

/**
 * D-05-T10 — Record payment from an invoice: Receive payment opens prefilled (the customer, what
 * the invoice still owes, the allocation to that invoice only) and a customer with unused credit
 * is told so, with a link to apply it; the invoice's payment panel offers Record payment only while
 * the invoice owes money.
 */
afterEach(() => vi.unstubAllGlobals());

const SECOND = OPEN_INVOICES[1]!;
const shown = invoice({
  id: SECOND.id,
  number: SECOND.number,
  status: "partially_paid",
  customer: { id: CUSTOMER, name: "Maple Dental" },
  total: "226.00",
  amount_paid: "26.00",
  amount_due: "200.00",
});

function serve(credit = "150.00", extra?: Extra) {
  const calls: Call[] = [];
  const handler = paymentHandler(calls, (url, method) => {
    const special = extra?.(url, method);
    if (special) return special;
    if (url.endsWith(`/invoices/${SECOND.id}`)) return { body: shown };
    if (url.includes("/payments-received/open-invoices"))
      return {
        body: {
          customer: { id: CUSTOMER, name: "Maple Dental" },
          credit_available: credit,
          results: OPEN_INVOICES,
        },
      };
    return undefined;
  });
  vi.stubGlobal("fetch", vi.fn(serveJson(handler)));
  return calls;
}

it("opens Receive payment prefilled from the invoice, with the credit notice", async () => {
  const calls = serve();
  renderWithIntl(<ReceivePaymentScreen org={ORG} invoice={SECOND.id} navigate={vi.fn()} />);
  expect(await screen.findByText("Recording a payment for invoice INV-0102.")).toBeVisible();
  const form = screen.getByRole("group", { name: "Payment details" });
  await waitFor(() =>
    expect(within(form).getByRole("textbox", { name: "Amount received" })).toHaveValue("200.00"),
  );
  expect(within(form).getByRole("combobox", { name: "Customer" })).toHaveValue(CUSTOMER);
  expect(screen.getByRole("textbox", { name: "Payment for INV-0102" })).toHaveValue("200.00");
  expect(screen.getByRole("textbox", { name: "Payment for INV-0101" })).toHaveValue("");
  expect(screen.getByRole("textbox", { name: "Payment for INV-0103" })).toHaveValue("");
  const notice = document.querySelector("[data-available-credit]") as HTMLElement;
  expect(notice).toHaveTextContent(
    "Maple Dental already has $150.00 of unused credit: you can apply it to this invoice",
  );
  expect(within(notice).getByRole("link", { name: "Apply credit" })).toHaveAttribute(
    "href",
    `/o/${ORG}/sales/customer-credits?customer=${CUSTOMER}`,
  );
  await waitFor(() =>
    expect(within(form).getByRole("combobox", { name: "Deposited into" })).toHaveValue(BANK_ID),
  );
  await userEvent.click(screen.getByRole("button", { name: "Record payment" }));
  await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
  expect(calls.find((c) => c.method === "POST")!.body).toMatchObject({
    customer: CUSTOMER,
    amount: "200.00",
    allocations: [{ invoice: SECOND.id, amount: "200.00" }],
  });
});

it("offers Record payment on an invoice that owes money, with the customer's credit", async () => {
  serve();
  const { unmount } = renderWithIntl(<InvoicePaymentPanel org={ORG} invoice={shown} />);
  expect(screen.getByText("$200.00 still owed on this invoice.")).toBeVisible();
  expect(screen.getByRole("link", { name: "Record payment" })).toHaveAttribute(
    "href",
    `/o/${ORG}/sales/payments/new?invoice=${SECOND.id}`,
  );
  expect(await screen.findByText(/already has \$150\.00 of unused credit/)).toBeVisible();
  unmount();
  renderWithIntl(
    <InvoicePaymentPanel org={ORG} invoice={{ ...shown, status: "paid", amount_due: "0.00" }} />,
  );
  expect(screen.queryByRole("link", { name: "Record payment" })).toBeNull();
});

it("shows no credit notice when the customer has none", async () => {
  serve("0.00");
  renderWithIntl(<ReceivePaymentScreen org={ORG} invoice={SECOND.id} navigate={vi.fn()} />);
  await screen.findByText("Recording a payment for invoice INV-0102.");
  await waitFor(() =>
    expect(screen.getByRole("textbox", { name: "Payment for INV-0102" })).toHaveValue("200.00"),
  );
  expect(document.querySelector("[data-available-credit]")).toBeNull();
});
