import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * FN-04-T11 — Finance settings, credit terms accounts card on a mocked API: the five roles with
 * their defaults, a refused account shown under its field (nothing saved), then the mapping saved
 * and the last change from the audit log with its history link; axe clean.
 */
const ORG = "acme";
const URL = `**/api/v1/o/${ORG}/finance/credit-terms/accounts`;

const ref = (code: string, name: string) => ({ id: `a-${code}`, code, name });

function payload(penalty: ReturnType<typeof ref> | null, lastChange: unknown = null) {
  return {
    accounts: [
      {
        role: "discount_received",
        label: "discount received",
        account: null,
        default: ref("5050", "Purchase discounts received"),
        choices: [ref("5050", "Purchase discounts received")],
      },
      {
        role: "discount_allowed",
        label: "discount allowed",
        account: null,
        default: ref("4050", "Sales discounts given"),
        choices: [ref("4050", "Sales discounts given")],
      },
      {
        role: "interest_income",
        label: "interest income",
        account: null,
        default: ref("4500", "Interest income"),
        choices: [ref("4500", "Interest income"), ref("4590", "Late payment charges")],
      },
      {
        role: "interest_expense",
        label: "interest expense",
        account: null,
        default: ref("6050", "Interest expense"),
        choices: [ref("6050", "Interest expense"), ref("6055", "Interest and penalties")],
      },
      {
        role: "penalty",
        label: "penalties (not deductible)",
        account: penalty,
        default: ref("6050", "Interest expense"),
        choices: [ref("6050", "Interest expense"), ref("6055", "Interest and penalties")],
      },
    ],
    last_change: lastChange,
  };
}

async function mockAccounts(page: Page) {
  await mockCsrf(page);
  const sent: Record<string, unknown>[] = [];
  await page.route(URL, (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: payload(null) });
    sent.push(jsonBody(route));
    if (sent.length === 1) {
      return route.fulfill({
        status: 400,
        json: {
          code: "finance.credit_terms.invalid_account",
          errors: { penalty: ["Choose an account of type: expense."] },
        },
      });
    }
    return route.fulfill({
      json: payload(ref("6055", "Interest and penalties"), {
        at: "2026-12-02T15:00:00Z",
        by: "Dana Lee",
      }),
    });
  });
  return sent;
}

test("credit terms accounts: refused account, then the mapping saved and audited", async ({
  page,
}) => {
  const sent = await mockAccounts(page);
  await page.goto(`/o/${ORG}/finance/settings`);
  const card = page.locator("[data-credit-terms-accounts]");
  await expect(card.getByRole("heading", { name: "Credit terms accounts" })).toBeVisible();
  await expect(card.getByLabel("Interest income")).toHaveValue("");
  await expect(card.getByLabel("Interest income").locator("option").first()).toHaveText(
    "Default: 4500 Interest income",
  );
  const penalty = card.getByLabel("Penalties (not deductible)");
  await penalty.selectOption("a-6055");
  await card.getByRole("button", { name: "Save" }).click();
  await expect(card.getByText("Choose an account of type: expense.")).toBeVisible();
  await expect(penalty).toHaveAttribute("aria-invalid", "true");
  await card.getByRole("button", { name: "Save" }).click();
  await expect(card.getByRole("status")).toHaveText("Credit terms accounts saved.");
  expect(sent).toEqual([{ penalty: "a-6055" }, { penalty: "a-6055" }]);
  await expect(penalty).toHaveValue("a-6055");
  await expect(card.locator("[data-last-change]")).toContainText("Dana Lee");
  await expect(card.getByRole("link", { name: "History" })).toHaveAttribute(
    "href",
    `/o/${ORG}/settings/audit-log?object_type=finance.FinanceSettings&from=2000-01-01`,
  );
  await expectAccessible(page);
});
