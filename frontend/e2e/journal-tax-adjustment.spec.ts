import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { pickAccount } from "./journal-helpers";

/**
 * K-07-T17/T18 — a tax adjustment journal: its lines are framed as the tax book, and each revenue
 * or expense line asks for its Schedule 1 category (required; the chosen one's description shows);
 * the lines go to the tax book with their category.
 */
const ORG = "acme";
const account = (id: string, code: string, name: string, type: string, subtype: string) => ({
  id,
  code,
  name,
  description: "",
  type,
  type_label: type,
  subtype,
  subtype_label: subtype,
  parent: null,
  depth: 1,
  has_children: false,
  system_role: "",
  system_role_label: "",
  is_bank: subtype === "bank",
  gifi: null,
  require_contact: false,
  require_tracking: false,
  require_attachment: false,
  default_tax_key: "",
  status: "active",
  archived_at: null,
  balance: { accounting: "0.00", tax: "0.00" },
});

test.use({ viewport: { width: 1440, height: 900 } });

test("a tax adjustment requires a Schedule 1 category and shows its description", async ({
  page,
}) => {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/accounts?*`, (route) =>
    route.fulfill({
      json: {
        count: 2,
        results: [
          account(
            "64006400-0000-4000-8000-000000000001",
            "6400",
            "Amortization",
            "expense",
            "amortisation",
          ),
          account(
            "17001700-0000-4000-8000-000000000002",
            "1700",
            "Equipment",
            "asset",
            "fixed_asset",
          ),
        ],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/tax-adjustment-categories`, (route) =>
    route.fulfill({
      json: {
        results: [
          {
            key: "cca",
            name: "Capital cost allowance",
            description: "Capital cost allowance claimed instead of book amortization.",
            schedule1_line: "403",
            direction: "deduction",
          },
        ],
      },
    }),
  );
  const checks: { lines: { book: string; tax_category: string | null }[] }[] = [];
  await page.route(`**/api/v1/o/${ORG}/journals/check`, (route) => {
    checks.push(route.request().postDataJSON());
    return route.fulfill({
      json: {
        ok: true,
        errors: [],
        shortfalls: [],
        adviser: false,
        needs: { attachment: false, contact_lines: [] },
      },
    });
  });
  await page.goto(`/o/${ORG}/accounting/journals/new`);
  await page.getByRole("radio", { name: "Tax adjustment" }).check({ force: true });
  await expect(page.getByRole("radio", { name: "Tax adjustment" })).toBeChecked();
  await expect(page.locator("[data-tax-book]")).toBeVisible();
  await expect(page.locator("[data-tax-book-label]")).toHaveText("Tax book");

  await pickAccount(page, 1, "6400", /Amortization/);
  const category = page.getByLabel("Schedule 1 category, line 1");
  await expect(category).toHaveAttribute("aria-required", "true");
  await expect(page.locator("[data-category-required]")).toBeVisible();
  await category.selectOption("cca");
  await expect(
    page.getByText("Capital cost allowance claimed instead of book amortization."),
  ).toBeVisible();
  await page.getByLabel("Debit, line 1").fill("4500.00");
  await pickAccount(page, 2, "1700", /Equipment/);
  await page.getByLabel("Credit, line 2").fill("4500.00");
  await expect
    .poll(() => checks.at(-1)?.lines.map((l) => [l.book, l.tax_category]))
    .toEqual([
      ["tax", "cca"],
      ["tax", null],
    ]);
  await expectAccessible(page);
});
