import { screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import type { BillRow } from "./api";
import { BillDetails, billOverdue } from "./BillDetails";
import { bill, BILL_ID, ORG, serveJson } from "./fixtures";

/** Z-03 — a bill opened inside the list. */
afterEach(() => vi.unstubAllGlobals());

const row = (over: Partial<BillRow> = {}): BillRow => ({
  ...bill({ status: "awaiting_payment", number: "BILL-0007" }),
  ...over,
});

it("is overdue the day after its due date, while something is owed", () => {
  const day = (iso: string) => new Date(`${iso}T09:00:00`);
  expect(billOverdue(row(), day("2026-07-15"))).toBe(false);
  expect(billOverdue(row(), day("2026-07-16"))).toBe(true);
  expect(billOverdue(row({ status: "paid" }), day("2026-07-16"))).toBe(false);
  expect(billOverdue(row({ due_date: null }), day("2026-07-16"))).toBe(false);
});

it("shows the lines, what is held back and paid, and the way to the bill", async () => {
  const held = bill({
    status: "awaiting_payment",
    holdback_outstanding: "50.00",
    amount_paid: "100.00",
    amount_due: "358.50",
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) =>
        url.endsWith(`/bills/${BILL_ID}`) ? { body: held } : { status: 404, body: {} },
      ),
    ),
  );
  const { container } = renderWithIntl(<BillDetails org={ORG} row={row()} />);
  const table = await screen.findByRole("table", { name: "Lines" });
  expect(within(table).getByRole("row", { name: /Tiles/ })).toHaveTextContent("$45.00");
  const total = (key: string) => container.querySelector(`[data-total="${key}"]`);
  expect(total("holdback")).toHaveTextContent("Held back-$50.00");
  expect(total("paid")).toHaveTextContent("-$100.00");
  expect(total("due")).toHaveTextContent("$358.50");
  expect(screen.getByRole("link", { name: "Open the bill" })).toHaveAttribute("href", row().url);
});
