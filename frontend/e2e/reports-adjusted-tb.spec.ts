import { expect, test, type Page } from "@playwright/test";

import { ACCOUNTS, ADJUSTMENTS, CATEGORIES, IDS, TB } from "../src/reports/adjusted/fixtures";
import { mockCsrf } from "./auth-helpers";

/**
 * K-10-T07 — the adjusted trial balance screen (`/o/acme/reports/adjusted-trial-balance`): the
 * TB grid with the adjustment band and AJE chips, the row "+" opening the AJE drawer with the
 * row's account prefilled, saving a draft, and Post selected through the confirmation with its
 * outcome. Server answers are mocked; the server side is backend/tests/test_adjustments_*.py.
 */
test.use({ viewport: { width: 1440, height: 900 } });

interface Seen {
  created: unknown[];
  posted: unknown[];
}

async function serve(page: Page): Promise<Seen> {
  await mockCsrf(page);
  const seen: Seen = { created: [], posted: [] };
  await page.route("**/api/v1/o/acme/reports/adjusted-tb*", (r) => r.fulfill({ json: TB }));
  await page.route("**/api/v1/o/acme/reports/proposed-adjustments/post", (r) => {
    seen.posted.push(r.request().postDataJSON());
    return r.fulfill({
      json: {
        results: [
          {
            adjustment: {
              ...ADJUSTMENTS[0],
              status: "posted",
              state: "posted",
              journal: { id: "j1", number: "JE-000015", status: "posted" },
            },
            outcome: "posted",
            problems: [],
          },
        ],
      },
    });
  });
  await page.route("**/api/v1/o/acme/reports/proposed-adjustments", (r) => {
    if (r.request().method() === "POST") {
      seen.created.push(r.request().postDataJSON());
      return r.fulfill({
        status: 201,
        json: { ...ADJUSTMENTS[0], id: "new", number: 3, label: "AJE-3" },
      });
    }
    return r.fulfill({ json: { results: ADJUSTMENTS } });
  });
  await page.route("**/api/v1/o/acme/accounts?*", (r) =>
    r.fulfill({ json: { count: ACCOUNTS.length, results: ACCOUNTS } }),
  );
  await page.route("**/api/v1/o/acme/tax-adjustment-categories", (r) =>
    r.fulfill({ json: { results: CATEGORIES } }),
  );
  return seen;
}

test("grid, chips, totals and the check strip", async ({ page }) => {
  await serve(page);
  await page.goto("/o/acme/reports/adjusted-trial-balance");
  await expect(page.getByRole("heading", { name: "Adjusted trial balance" })).toBeVisible();
  const petty = page.locator('[data-row="account:1000"]');
  await expect(petty).toContainText("1000 · Petty Cash");
  await expect(petty.getByRole("button", { name: "Open AJE-1" })).toBeVisible();
  await expect(page.locator('[data-row="total"]')).toContainText("$1,114.17");
  await expect(page.locator("[data-check]")).toHaveAttribute("data-check", "balanced");
});

test("+ on a row opens the drawer prefilled and saves a draft", async ({ page }) => {
  const seen = await serve(page);
  await page.goto("/o/acme/reports/adjusted-trial-balance");
  await page
    .getByRole("button", { name: "Add an adjustment to 5590 · Business Fees & Licenses" })
    .click();
  const drawer = page.getByRole("dialog", { name: "New adjustment" });
  await expect(drawer.getByRole("combobox", { name: "Account, line 2" })).toHaveValue(
    "5590 · Business Fees & Licenses",
  );
  const first = drawer.getByRole("combobox", { name: "Account, line 1" });
  await first.click();
  await first.fill("1400");
  await page.getByRole("option", { name: /Prepaid expenses/ }).click();
  await drawer.getByLabel("Debit, line 1").fill("120.00");
  await drawer.getByLabel("Credit, line 2").fill("120.00");
  await expect(drawer.getByRole("status")).toContainText("Debits $120.00 = credits $120.00");
  await drawer.getByRole("button", { name: "Save draft" }).click();
  await expect.poll(() => seen.created.length).toBe(1);
  expect(seen.created[0]).toMatchObject({
    book: "both",
    journal_type: "adjusting",
    lines: [
      { account: IDS.prepaid, debit: "120.00" },
      { account: IDS.fees, credit: "120.00" },
    ],
  });
});

test("Post selected confirms and lists the outcome", async ({ page }) => {
  const seen = await serve(page);
  await page.goto("/o/acme/reports/adjusted-trial-balance");
  await page.getByRole("checkbox", { name: "Select AJE-2" }).click();
  await page.getByRole("button", { name: "Post selected (1)" }).click();
  await page
    .getByRole("dialog", { name: "Post 1 adjustment?" })
    .getByRole("button", { name: "Post" })
    .click();
  await expect.poll(() => seen.posted.length).toBe(1);
  expect(seen.posted[0]).toEqual({ adjustments: [IDS.aje2] });
  await expect(page.getByText("AJE-2 posted as JE-000015.")).toBeVisible();
});

test("K-10-T08: export links carry the period and book; Send to working paper waits for L-03", async ({
  page,
}) => {
  await serve(page);
  await page.goto("/o/acme/reports/adjusted-trial-balance");
  await page.getByText("Export").click();
  await expect(page.locator('[data-export="xlsx"]')).toHaveAttribute(
    "href",
    "/api/v1/o/acme/reports/adjusted-trial-balance/export?date_from=2026-01-01&date_to=2026-12-31&book=accounting&file=xlsx",
  );
  const send = page.getByRole("button", { name: "Send to working paper" });
  await expect(send).toBeDisabled();
  await expect(page.getByText("Working paper templates are coming soon.")).toBeVisible();
});
