/** Pay-page API shapes for tests and Playwright (P-02). */
import type { PayPageData, PaymentStatus } from "./api";

export const TOKEN = "k3VfR8tq2bW9mZx4LpA7nC5yE1uJ6hG0dS8fQwTzY2o";

export function payPage(overrides: Partial<PayPageData> = {}): PayPageData {
  return {
    state: "payable",
    organisation: { name: "Maple & Pine Supply Co." },
    redirect: false,
    allow_partial: false,
    invoice: {
      number: "INV-0101-1",
      date: "2026-12-01",
      due_date: "2026-12-18",
      currency: "CAD",
      customer: "Birch Lane Bakery Ltd.",
      lines: [
        {
          description: "Cedar shelving unit",
          quantity: "2",
          unit_price: "300.00",
          amount: "600.00",
        },
        {
          description: "Installation (hours)",
          quantity: "4",
          unit_price: "75.00",
          amount: "300.00",
        },
      ],
      subtotal: "900.00",
      taxes: [{ name: "HST", amount: "117.00" }],
      total: "1017.00",
      paid: "0.00",
      balance: "1017.00",
    },
    superseded: { from: "INV-0101", to: "INV-0101-1", on: "2026-12-02" },
    payment: {
      available: true,
      unavailable_reason: "",
      publishable_key: "pk_test_pub",
      stripe_account: "acct_1QmapleTEST0001",
      methods: ["card", "acss_debit"],
      wallets: true,
      pending: { count: 0, amount: "0.00" },
    },
    ...overrides,
  };
}

export function paymentStatus(overrides: Partial<PaymentStatus> = {}): PaymentStatus {
  return {
    status: "succeeded",
    amount: "1017.00",
    currency: "CAD",
    method: "Visa •••• 4242",
    failure_message: "",
    receipt_number: "R-2026-0001",
    receipt_available: true,
    paid_at: "2026-12-06T15:00:00Z",
    balance: "0.00",
    ...overrides,
  };
}
