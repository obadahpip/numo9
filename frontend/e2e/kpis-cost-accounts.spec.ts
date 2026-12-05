import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * H-13-T07 — cost accounts for KPIs on a mocked API: a fixed-cost account and an account group
 * added, a variable cost; a refused item shown beside it (nothing saved), then the mapping saved
 * and the last change from the audit log with its history link; axe clean.
 */
const ORG = "acme";
const URL = `**/api/v1/o/${ORG}/analytics/kpis/cost-accounts`;

const account = (code: string, name: string, sub = 0) => ({
  id: `a-${code}`,
  code,
  name,
  subtype: "operating_expense",
  sub_accounts: sub,
});
const groups = [
  { subtype: "cost_of_sales", label: "Cost of sales" },
  { subtype: "operating_expense", label: "Operating expense" },
  { subtype: "amortisation", label: "Amortization" },
  { subtype: "other_expense", label: "Other expense" },
];

function payload(saved: boolean) {
  return {
    fixed: saved
      ? [
          {
            id: "r1",
            type: "account",
            account: account("6905", "Premises", 1),
            subtype: "",
            label: "",
          },
          {
            id: "r2",
            type: "group",
            account: null,
            subtype: "amortisation",
            label: "Amortization",
          },
        ]
      : [],
    variable: saved
      ? [
          {
            id: "r3",
            type: "account",
            account: account("5100", "Freight out"),
            subtype: "",
            label: "",
          },
        ]
      : [],
    choices: {
      accounts: [
        account("5100", "Freight out"),
        account("5400", "Rent"),
        account("6905", "Premises", 1),
      ],
      groups,
    },
    last_change: saved ? { at: "2026-12-04T15:00:00Z", by: "Dana Lee" } : null,
  };
}

async function mockMapping(page: Page) {
  await mockCsrf(page);
  const sent: Record<string, unknown>[] = [];
  await page.route(URL, (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: payload(false) });
    sent.push(jsonBody(route));
    if (sent.length === 1) {
      return route.fulfill({
        status: 400,
        json: {
          code: "kpis.cost_accounts.invalid",
          errors: { "fixed.2": "5400 Rent is already a variable cost." },
        },
      });
    }
    return route.fulfill({ json: payload(true) });
  });
  return sent;
}

test("KPI cost accounts: refused item, then the mapping saved and audited", async ({ page }) => {
  const sent = await mockMapping(page);
  await page.goto(`/o/${ORG}/reports/kpis/cost-accounts`);
  const card = page.locator("[data-kpi-cost-accounts]");
  await expect(card.getByRole("heading", { name: "Cost accounts for KPIs" })).toBeVisible();
  const fixed = card.locator("[data-cost-kind=fixed]");
  const variable = card.locator("[data-cost-kind=variable]");
  await fixed.getByLabel("Add account or account group").selectOption("a:a-6905");
  await fixed.getByLabel("Add account or account group").selectOption("g:amortisation");
  await variable.getByLabel("Add account or account group").selectOption("a:a-5100");
  await fixed.getByLabel("Add account or account group").selectOption("a:a-5400");
  await card.getByRole("button", { name: "Save" }).click();
  await expect(card.getByText("5400 Rent is already a variable cost.")).toBeVisible();
  await expect(card.getByRole("alert")).toContainText("Nothing was saved");
  await fixed.getByRole("button", { name: "Remove 5400 · Rent" }).click();
  await card.getByRole("button", { name: "Save" }).click();
  await expect(card.getByRole("status")).toHaveText("Cost accounts saved.");
  expect(sent[1]).toEqual({
    fixed: [{ account: "a-6905" }, { subtype: "amortisation" }],
    variable: [{ account: "a-5100" }],
  });
  await expect(fixed.getByText("6905 · Premises (+1 sub-account)")).toBeVisible();
  await expect(card.locator("[data-last-change]")).toContainText("Dana Lee");
  await expect(card.getByRole("link", { name: "History" })).toHaveAttribute(
    "href",
    `/o/${ORG}/settings/audit-log?object_type=kpis.KpiCostAccount&from=2000-01-01`,
  );
  await expectAccessible(page);
});
