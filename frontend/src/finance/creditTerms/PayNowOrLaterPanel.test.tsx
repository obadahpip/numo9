import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { CostOfForgoing, InterestAccrued } from "./bannerApi";
import { InterestAccruedChip } from "./InterestAccruedChip";
import { PayNowOrLaterPanel, payUrl } from "./PayNowOrLaterPanel";

/**
 * FN-04-T14 — the bill's "pay now or later" banner (F5): both choices, the cost of waiting from
 * the formula registry, the two actions; captured and missed states; E-07's notice as fallback
 * without the Finance product; no banner when the bill has none. The invoice's "interest accrued"
 * chip on an overdue posted invoice.
 */
afterEach(() => vi.unstubAllGlobals());

function banner(over: Partial<CostOfForgoing> = {}): CostOfForgoing {
  return {
    bill: { id: "b-1" },
    state: "open",
    currency: "CAD",
    discount_pct: "2",
    discount_days: 10,
    net_days: 30,
    bill_date: "2026-12-01",
    discount_until: "2026-12-11",
    due_date: "2026-12-31",
    amount_due: "1130.00",
    discount: "22.60",
    pay_now: "1107.40",
    pay_later: "1130.00",
    extra_days: 20,
    days_left: 6,
    captured_on: null,
    annual_cost: "0.3724489795918367",
    annual_cost_pct: "37.24",
    formula: {
      key: "finance.cost_of_forgoing_discount",
      version: 1,
      scope: "platform",
      is_default: true,
      expression: "(d/(1-d))*(365/(N-D))",
      inputs: { d: "0.02", N: "30", D: "10" },
    },
    ...over,
  };
}

function serve(status: number, body: unknown) {
  const seen: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        seen.push(url);
        return { status, body };
      }),
    ),
  );
  return seen;
}

it("offers both choices with the cost of waiting and the actions", async () => {
  const seen = serve(200, banner());
  const { container } = renderWithIntl(
    <PayNowOrLaterPanel org="acme" billId="b-1" search="BILL-0107" />,
  );
  const region = await screen.findByRole("region", { name: "Pay now or later?" });
  expect(seen[0]).toContain("/api/v1/o/acme/finance/bills/b-1/cost-of-forgoing");
  expect(region).toHaveTextContent("2 % off if paid within 10 days, otherwise due in 30 days.");
  expect(region.querySelector("[data-choice=discount]")).toHaveTextContent(
    "Pay by Friday, December 11, 2026",
  );
  expect(region.querySelector("[data-choice=discount]")).toHaveTextContent(
    "Pay $1,107.40 · save $22.60 (2 %)",
  );
  expect(region.querySelector("[data-choice=due]")).toHaveTextContent(
    "Pay $1,130.00 · 20 more days of credit",
  );
  expect(region.querySelector("[data-cost-of-waiting]")).toHaveTextContent(
    "Cost of waiting: 37.24 % a year",
  );
  expect(region.querySelector("[data-cost-of-waiting]")).toHaveTextContent(
    "(d ÷ (1 − d)) × (365 ÷ (30 − 10)) · Numo9 default formula",
  );
  expect(screen.getByText("6 days left")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Pay $1,107.40 now" })).toHaveAttribute(
    "href",
    "/o/acme/purchases/payment-batches/new?q=BILL-0107",
  );
  expect(screen.getByRole("link", { name: "Schedule for Dec 31, 2026" })).toHaveAttribute(
    "href",
    "/o/acme/purchases/payment-batches/new?date=2026-12-31&q=BILL-0107",
  );
  await expectNoAxeViolations(container);
});

it("names a client's formula version", async () => {
  serve(200, banner({ formula: { ...banner().formula!, is_default: false, version: 2 } }));
  renderWithIntl(<PayNowOrLaterPanel org="acme" billId="b-1" />);
  expect(await screen.findByText(/formula version 2/)).toBeInTheDocument();
});

it.each([
  [
    banner({ state: "captured", captured_on: "2026-12-09", pay_now: null }),
    "captured",
    "Discount captured — $22.60 taken on Dec 9, 2026",
  ],
  [
    banner({ state: "missed", pay_now: null }),
    "missed",
    "Discount window closed on Dec 11, 2026 — $22.60 missed",
  ],
])("shows the %s state", async (body, state, text) => {
  serve(200, body);
  const { container } = renderWithIntl(<PayNowOrLaterPanel org="acme" billId="b-1" />);
  expect(await screen.findByText(text)).toBeInTheDocument();
  expect(container.querySelector(`[data-pay-now-or-later=${state}]`)).not.toBeNull();
});

it("falls back to E-07's notice without the Finance product, and shows nothing for none", async () => {
  serve(402, { code: "feature.not_in_package", product: "finance" });
  renderWithIntl(<PayNowOrLaterPanel org="acme" billId="b-1" fallback={<p>E-07 notice</p>} />);
  expect(await screen.findByText("E-07 notice")).toBeInTheDocument();

  serve(200, banner({ state: "none" }));
  const { container } = render(
    <IntlWrapper>
      <PayNowOrLaterPanel org="acme" billId="b-2" fallback={<p>fallback</p>} />
    </IntlWrapper>,
  );
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(container).toBeEmptyDOMElement();
});

it("builds the batch builder links", () => {
  expect(payUrl("acme", "")).toBe("/o/acme/purchases/payment-batches/new");
  expect(payUrl("acme", "A B", "2026-12-31")).toBe(
    "/o/acme/purchases/payment-batches/new?date=2026-12-31&q=A+B",
  );
});

describe("InterestAccruedChip", () => {
  const accrued: InterestAccrued = {
    invoice: { id: "i-1" },
    as_at: "2026-11-30",
    overdue: true,
    accrued: "22.19",
    currency: "CAD",
    skipped: null,
    calculation: { start: "2026-10-16", end: "2026-11-30", days: 45, balance: "1000.00" },
    terms: { rate_pct: "1.5", period: "month" },
  };

  it("shows the interest accrued on an overdue posted invoice", async () => {
    const seen = serve(200, accrued);
    renderWithIntl(
      <InterestAccruedChip
        org="acme"
        invoice={{ id: "i-1", status: "approved", due_date: "2026-10-16" }}
      />,
    );
    expect(await screen.findByText("Interest accrued: $22.19")).toBeInTheDocument();
    expect(
      screen.getByText(
        "45 days overdue on $1,000.00 at 1.5 % per month; charged by the next interest run.",
      ),
    ).toBeInTheDocument();
    expect(seen[0]).toContain("/api/v1/o/acme/finance/invoices/i-1/interest-accrued");
  });

  it("asks nothing for a draft or a not-yet-due invoice", async () => {
    const seen = serve(200, accrued);
    const { container } = renderWithIntl(
      <>
        <InterestAccruedChip
          org="acme"
          invoice={{ id: "i-1", status: "draft", due_date: "2026-10-16" }}
        />
        <InterestAccruedChip
          org="acme"
          invoice={{ id: "i-2", status: "approved", due_date: "2999-01-01" }}
        />
      </>,
    );
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(seen).toEqual([]);
    expect(container).toBeEmptyDOMElement();
  });
});
