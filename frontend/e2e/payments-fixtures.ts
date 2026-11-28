import type { Page } from "@playwright/test";

/** Shared mocks of the payments received specs (D-05-T09–T11): the shapes of payments_api.py. */
export const ORG = "acme";
export const CUSTOMER = "c0c0c0c0-0000-4000-8000-000000000001";
export const BANK = "ba0ba0ba-0000-4000-8000-000000000001";
export const PAYMENT = "9a9a9a9a-0000-4000-8000-000000000001";

export const OPEN = [
  {
    id: "1a1a1a1a-0000-4000-8000-000000000001",
    number: "INV-0101",
    due: "2026-05-31",
    owed: "113.00",
  },
  {
    id: "1a1a1a1a-0000-4000-8000-000000000002",
    number: "INV-0102",
    due: "2026-06-14",
    owed: "200.00",
  },
  {
    id: "1a1a1a1a-0000-4000-8000-000000000003",
    number: "INV-0103",
    due: "2026-07-01",
    owed: "339.00",
  },
].map((i) => ({
  id: i.id,
  number: i.number,
  status: "sent",
  reference: "",
  date: "2026-05-01",
  due_date: i.due,
  total: i.owed,
  amount_due: i.owed,
  suggested: "0.00",
  url: `/o/${ORG}/sales/invoices/${i.id}`,
}));

export function payment(over: Record<string, unknown> = {}) {
  return {
    id: PAYMENT,
    status: "posted",
    status_label: "Posted",
    customer: { id: CUSTOMER, name: "Maple Dental" },
    bank_account: { id: BANK, name: "RBC Chequing" },
    date: "2026-06-15",
    amount: "652.00",
    allocated: "652.00",
    credit: "0.00",
    unallocated: "0.00",
    currency: "CAD",
    reference: "",
    url: `/o/${ORG}/sales/payments/${PAYMENT}`,
    journal: null,
    version: 1,
    allocations: [],
    credits: [],
    reconciled: null,
    ...over,
  };
}

/** Customers, bank accounts and the customer's open invoices (`creditAvailable` unused credit). */
export async function mockPaymentReference(page: Page, creditAvailable = "0.00") {
  await page.route(`**/api/v1/o/${ORG}/contacts?*`, (r) =>
    r.fulfill({
      json: {
        count: 1,
        next_offset: null,
        role_counts: {},
        results: [{ id: CUSTOMER, display_name: "Maple Dental", roles: ["customer"] }],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/bank-accounts*`, (r) =>
    r.fulfill({ json: { results: [{ id: BANK, display_name: "RBC Chequing" }] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/payments-received/open-invoices*`, (r) =>
    r.fulfill({
      json: {
        customer: { id: CUSTOMER, name: "Maple Dental" },
        credit_available: creditAvailable,
        results: OPEN,
      },
    }),
  );
}
