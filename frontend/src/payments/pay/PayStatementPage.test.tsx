import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { payPage, paymentStatus, TOKEN } from "./fixtures";
import { PayPage } from "./PayPage";

/**
 * D-08-T07 — the statement pay page: the shared pay page on the statement API
 * (`/api/v1/public/statement-pay/<token>`), the header naming the customer and the open
 * invoices (oldest due first), one "Pay $1,921.00" button, pre-confirm check then confirm → receipt
 * link on the statement API; axe.
 */
const confirm = vi.fn();
vi.mock("./stripeClient", () => ({
  mountPaymentElement: (el: HTMLElement) => {
    el.textContent = "Stripe Payment Element";
    return Promise.resolve({ confirm, destroy: () => undefined });
  },
}));
afterEach(() => {
  vi.unstubAllGlobals();
  confirm.mockReset();
});

const statement = payPage({
  kind: "statement",
  allow_partial: true,
  superseded: null,
  invoice: {
    number: "",
    date: "2026-12-07",
    due_date: null,
    currency: "CAD",
    customer: "Birch Lane Bakery Ltd.",
    lines: [
      {
        description: "Invoice INV-0099, due 2026-07-01",
        quantity: "1",
        unit_price: "565.00",
        amount: "565.00",
      },
      {
        description: "Invoice INV-0101-1, due 2026-07-15",
        quantity: "1",
        unit_price: "1130.00",
        amount: "1130.00",
      },
      {
        description: "Invoice INV-0102, due 2026-08-14",
        quantity: "1",
        unit_price: "226.00",
        amount: "226.00",
      },
    ],
    subtotal: "1921.00",
    taxes: [],
    total: "1921.00",
    paid: "0.00",
    balance: "1921.00",
  },
});

it("pays the statement's open invoices through the statement API", async () => {
  confirm.mockResolvedValue({ status: "succeeded" });
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push(`${init?.method ?? "GET"} ${url}`);
        if (url.endsWith("/intent"))
          return {
            body: {
              payment: "p9",
              client_secret: "pi_9_secret_x",
              amount: "1921.00",
              currency: "CAD",
            },
          };
        if (url.endsWith("/confirm")) return { body: { ok: true } };
        if (url.includes("/status"))
          return { body: paymentStatus({ amount: "1921.00", balance: "0.00" }) };
        return { body: statement };
      }),
    ),
  );
  const { container } = renderWithIntl(<PayPage token={TOKEN} scope="statement" />);
  expect(
    await screen.findByText(
      "Statement for Birch Lane Bakery Ltd. · 3 open invoices, oldest due first",
    ),
  ).toBeInTheDocument();
  expect(screen.getByText("Open invoices · 3 invoices")).toBeInTheDocument();
  const button = await screen.findByRole("button", { name: "Pay $1,921.00" });
  await waitFor(() => expect(button).toBeEnabled());
  await expectNoAxeViolations(container);
  await userEvent.click(button);
  expect(await screen.findByRole("heading", { name: "Payment received" })).toBeInTheDocument();
  const base = `/api/v1/public/statement-pay/${TOKEN}`;
  expect(calls).toContain(`GET ${base}`);
  expect(calls).toContain(`POST ${base}/intent`);
  expect(calls).toContain(`POST ${base}/confirm`);
  expect(calls.some((c) => c.startsWith(`GET ${base}/status?payment=p9`))).toBe(true);
  expect(calls.some((c) => c.includes("/public/pay/"))).toBe(false);
});
