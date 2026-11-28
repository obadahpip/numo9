import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import {
  ORG,
  PAYMENT_ID,
  payment,
  paymentHandler,
  serveJson,
  type Call,
  type Extra,
} from "./fixtures";
import { PaymentScreen } from "./PaymentScreen";
import { PaymentsList } from "./PaymentsList";

/** D-05-T09 — the payments list and one payment: its allocations, the credit it kept, delete
 * (void) with a reason; a reconciled payment's refusal is shown as the server words it. */
afterEach(() => vi.unstubAllGlobals());

function serve(extra?: Extra) {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(serveJson(paymentHandler(calls, extra))));
  return calls;
}

it("lists payments with links to Receive payment and customer credits", async () => {
  serve();
  renderWithIntl(<PaymentsList org={ORG} />);
  expect(await screen.findByText("Maple Dental")).toBeVisible();
  expect(screen.getByRole("link", { name: "Receive payment" })).toHaveAttribute(
    "href",
    `/o/${ORG}/sales/payments/new`,
  );
  expect(screen.getByRole("link", { name: "Customer credits" })).toBeVisible();
  expect(screen.getByText("Posted")).toBeVisible();
});

it("shows the allocations and the credit kept, and deletes with a reason", async () => {
  const calls = serve((url, method) =>
    url.endsWith(`/payments-received/${PAYMENT_ID}`) && method === "GET"
      ? {
          body: payment({
            amount: "700.00",
            credit: "48.00",
            credits: [
              {
                id: "cr1",
                source: "overpayment",
                source_label: "Overpayment",
                customer: { id: "c", name: "Maple Dental" },
                date: "2026-06-15",
                amount: "48.00",
                applied: "0.00",
                refunded: "0.00",
                remaining: "48.00",
                currency: "CAD",
                payment: null,
                url: "",
              },
            ],
          }),
        }
      : undefined,
  );
  renderWithIntl(<PaymentScreen org={ORG} id={PAYMENT_ID} />);
  await screen.findByRole("link", { name: "INV-0101" });
  const list = document.querySelector("[data-allocations]") as HTMLElement;
  expect(
    within(list)
      .getAllByRole("link")
      .map((a) => a.textContent),
  ).toEqual(["INV-0101", "INV-0102", "INV-0103"]);
  expect(document.querySelector("[data-credit-left]")).toHaveTextContent(
    "$48.00 of this payment is kept as a credit for Maple Dental.",
  );
  const button = screen.getByRole("button", { name: "Delete payment" });
  expect(button).toBeDisabled();
  await userEvent.type(screen.getByRole("textbox", { name: "Reason" }), "Bounced");
  await userEvent.click(button);
  expect(await screen.findByText("The payment was deleted (voided).")).toBeVisible();
  const removed = calls.find((c) => c.method === "DELETE")!;
  expect(removed.url).toContain(`/payments-received/${PAYMENT_ID}?reason=Bounced`);
  expect(screen.getByText("Void")).toBeVisible();
});

it("shows why a reconciled payment can't be deleted", async () => {
  serve((url, method) =>
    method === "DELETE"
      ? {
          status: 409,
          body: {
            code: "sales.payment.reconciled",
            detail:
              "This payment is reconciled with the RBC Chequing statement line of 2026-06-15.",
          },
        }
      : undefined,
  );
  renderWithIntl(<PaymentScreen org={ORG} id={PAYMENT_ID} />);
  await userEvent.type(await screen.findByRole("textbox", { name: "Reason" }), "Bounced");
  await userEvent.click(screen.getByRole("button", { name: "Delete payment" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "reconciled with the RBC Chequing statement line",
  );
});
