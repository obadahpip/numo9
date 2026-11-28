import type { Page } from "@playwright/test";

/**
 * D-09 — the invoices list's API mocked for Playwright: `GET invoices?tab=…` (rows of the tab and
 * every tab's count, D-09-T05), the saved views (`views?list=sales.invoices`, D-09-T03) and the
 * bulk actions (`invoices/bulk`, D-09-T04).
 */
export const ORG = "acme";

export const TAB_COUNTS: Record<string, number> = {
  all: 9,
  draft: 2,
  awaiting_approval: 1,
  awaiting_payment: 5,
  overdue: 3,
  paid: 1,
  credit_notes: 2,
  void: 1,
};

export function invoice(n: number, extra: Record<string, unknown> = {}) {
  const id = `aaaaaaaa-0000-4000-8000-${String(n).padStart(12, "0")}`;
  return {
    kind: "invoice",
    id,
    number: `INV-${String(n).padStart(4, "0")}`,
    number_display: `INV-${String(n).padStart(4, "0")}`,
    revision: 0,
    revised: false,
    overdue: true,
    status: "sent",
    status_label: "Sent",
    is_opening: false,
    customer: { id: "c1", name: "ON Customer Ltd" },
    reference: "",
    date: "2026-08-01",
    due_date: "2026-08-31",
    total: "452.00",
    amount_paid: "0.00",
    amount_due: "452.00",
    url: `/o/${ORG}/sales/invoices/${id}`,
    ...extra,
  };
}

export interface ListMock {
  /** Every list request's search parameters, in order. */
  requests: URLSearchParams[];
}

export async function mockInvoiceList(
  page: Page,
  rowsOf: (tab: string) => Record<string, unknown>[] = (tab) =>
    tab === "overdue" ? [invoice(1), invoice(2), invoice(3)] : [invoice(1)],
): Promise<ListMock> {
  const mock: ListMock = { requests: [] };
  await page.route(`**/api/v1/o/${ORG}/invoices?*`, (route) => {
    const params = new URL(route.request().url()).searchParams;
    mock.requests.push(params);
    const tab = params.get("tab") ?? "all";
    const rows = rowsOf(tab);
    return route.fulfill({
      json: {
        count: rows.length,
        page: 1,
        pages: 1,
        page_size: 50,
        tab,
        sort: [params.get("sort") ?? "-date"],
        show_voided: params.get("show_voided") === "1",
        as_of: "2026-09-30",
        counts: {},
        tabs: Object.entries(TAB_COUNTS).map(([key, count]) => ({
          key,
          label: key,
          count,
          amount: "0.00",
          gated: false,
        })),
        results: rows,
      },
    });
  });
  await page.route(`**/api/v1/o/${ORG}/views?*`, (route) => route.fulfill({ json: [] }));
  return mock;
}
