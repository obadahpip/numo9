import { expect, test } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * FN-04-T15 — Credit terms & interest on a mocked API: the four tabs with tiles, total row and
 * GL tie-out, the export links; then the interest run preview (customer rows, minimum noted,
 * skipped reason, posting preview) and the run created with the preview's total; axe clean.
 */
const ORG = "acme";
const FINANCE = `**/api/v1/o/${ORG}/finance`;

const discounts = {
  side: "purchase",
  date_from: "2026-10-01",
  date_to: "2026-12-05",
  group_by: "contact",
  groups: [
    {
      key: "c1",
      label: "Northwind Lumber Ltd.",
      captured_count: 9,
      captured: "642.10",
      missed_count: 2,
      missed: "180.00",
      share: "78.1",
    },
  ],
  captured: "642.10",
  captured_count: 9,
  missed: "180.00",
  missed_count: 2,
  share: "78.1",
  tieout: { gl_discount: "642.10", gl_tax_share: "0.00", difference: "0.00" },
};

const interest = (kind: string) => ({
  kind,
  date_from: "2026-10-01",
  date_to: "2026-12-05",
  groups: [
    {
      key: "k1",
      label: kind === "charged" ? "ON Customer Ltd" : "Northwind Lumber Ltd.",
      documents: 1,
      items: 2,
      amount: "27.19",
      non_deductible: "0.00",
    },
  ],
  total: "27.19",
  documents: 1,
  items: 2,
  non_deductible: "0.00",
  tieout: {
    accounts: [{ id: "a", code: "4500", name: "Interest income" }],
    gl: "27.19",
    difference: "0.00",
  },
});

const preview = {
  as_at: "2026-11-30",
  account: { id: "a", code: "4500", name: "Interest income" },
  tax_code: "sales.exempt",
  total: "22.19",
  charges: [
    {
      contact: { id: "k1", name: "ON Customer Ltd" },
      currency: "CAD",
      total: "22.19",
      lines: [
        {
          invoice: { id: "i1", number: "INV-0042" },
          currency: "CAD",
          due_date: "2026-10-16",
          balance: "1000.00",
          terms: { rate_pct: "1.5", period: "month", method: "simple" },
          calculation: {
            start: "2026-10-16",
            end: "2026-11-30",
            days: 45,
            balance: "1000.00",
            amount: "22.19",
            minimum_applied: false,
          },
          amount: "22.19",
          skipped: null,
        },
      ],
    },
  ],
  skipped: [
    {
      invoice: { id: "i3", number: "INV-0051" },
      contact: { id: "k2", name: "QC Customer Inc" },
      currency: "CAD",
      due_date: "2026-10-16",
      balance: "3390.00",
      terms: null,
      calculation: null,
      amount: "0.00",
      skipped: "disputed",
    },
  ],
};

test("credit terms & interest: tabs, tie-out, export", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`${FINANCE}/discounts/analytics?**`, (r) => r.fulfill({ json: discounts }));
  await page.route(`${FINANCE}/terms-interest/charged?**`, (r) =>
    r.fulfill({ json: interest("charged") }),
  );
  await page.route(`${FINANCE}/supplier-interest?**`, (r) =>
    r.fulfill({ json: interest("received") }),
  );
  await page.goto(`/o/${ORG}/finance/credit-terms`);
  await expect(page.getByRole("heading", { name: "Credit terms & interest" })).toBeVisible();
  await expect(page.locator("[data-tile=share]")).toContainText("78.1 %");
  await expect(page.locator("[data-total]")).toContainText("$642.10");
  await expect(page.locator("[data-tieout=ok]")).toBeVisible();
  await expect(page.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
    "href",
    /credit-terms\/export\?.*tab=captured&export=csv/,
  );
  await expectAccessible(page);
  await page.getByRole("tab", { name: "Interest charged" }).click();
  await expect(page.getByRole("rowheader", { name: "ON Customer Ltd" })).toBeVisible();
  await page.getByRole("tab", { name: "Interest received" }).click();
  await expect(page.getByRole("rowheader", { name: "Northwind Lumber Ltd." })).toBeVisible();
});

test("interest run: preview then create", async ({ page }) => {
  await mockCsrf(page);
  const sent: Record<string, unknown>[] = [];
  await page.route(`${FINANCE}/terms-interest/runs/preview?**`, (r) =>
    r.fulfill({ json: preview }),
  );
  await page.route(`${FINANCE}/terms-interest/runs`, (route) => {
    sent.push(jsonBody(route));
    return route.fulfill({
      status: 201,
      json: {
        as_at: "2026-11-30",
        total: "22.19",
        invoices: [
          {
            id: "n1",
            number: "INV-0060",
            status: "approved",
            contact: "ON Customer Ltd",
            currency: "CAD",
            total: "22.19",
            url: `/o/${ORG}/sales/invoices/n1`,
          },
        ],
      },
    });
  });
  await page.goto(`/o/${ORG}/finance/credit-terms/interest-run`);
  await page.getByLabel("Charge interest up to").fill("2026-11-30");
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByRole("table", { name: /ON Customer Ltd/ })).toContainText("INV-0042");
  await expect(page.locator("[data-skipped]")).toContainText("Disputed");
  await expect(page.locator("[data-posting]")).toContainText("Cr 4500 Interest income");
  await expectAccessible(page);
  await page.getByRole("button", { name: "Create 1 interest invoice" }).click();
  await expect(page.getByRole("status")).toContainText("1 interest invoice created");
  expect(sent).toEqual([{ as_at: "2026-11-30", expected_total: "22.19", drafts: false }]);
});
