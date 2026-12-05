import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * FN-04-T13 — Settings › Payment terms on a mocked API: the term editor's late-interest section
 * updates the summary sentence in English and French as you type, an out-of-range monthly rate is
 * flagged and not sent, then the term is saved and the list shows the new sentence; axe clean.
 */
const ORG = "acme";
const LIST = `**/api/v1/o/${ORG}/payment-terms?status=all`;
const ONE = `**/api/v1/o/${ORG}/payment-terms/t-2-10`;

const twoTen = {
  id: "t-2-10",
  code: "2_10_net_30",
  name: "2/10 net 30",
  name_i18n: { "en-ca": "2/10 net 30", "fr-ca": "2/10 net 30" },
  terms_type: "days_after_document",
  days: 30,
  discount_pct: "2.00",
  discount_days: 10,
  discount_base: "total",
  discount_tax_adjust: false,
  late_interest_pct: "0.000",
  late_interest_period: "year",
  late_interest_method: "simple",
  late_interest_grace_days: 0,
  late_interest_minimum: "0.00",
  late_interest_annual_pct: "0",
  status: "active",
  summary: {
    "en-ca": "2 % off if paid within 10 days, otherwise due in 30 days",
    "fr-ca": "Escompte de 2 % si payé dans les 10 jours, sinon payable dans les 30 jours",
  },
};
const SENTENCE =
  "2 % off if paid within 10 days, otherwise due in 30 days; 1.5 % per month interest after 15 days' grace";

async function mockTerms(page: Page) {
  await mockCsrf(page);
  const sent: Record<string, unknown>[] = [];
  await page.route(LIST, (route) => route.fulfill({ json: { results: [twoTen] } }));
  await page.route(ONE, (route) => {
    sent.push(jsonBody(route));
    return route.fulfill({
      json: {
        ...twoTen,
        late_interest_pct: "1.500",
        late_interest_period: "month",
        late_interest_grace_days: 15,
        summary: { "en-ca": SENTENCE, "fr-ca": "…" },
      },
    });
  });
  return sent;
}

test("terms editor: live summary sentence, range check, saved", async ({ page }) => {
  const sent = await mockTerms(page);
  await page.goto(`/o/${ORG}/settings/payment-terms`);
  await expect(page.getByRole("heading", { name: "Payment terms", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: "Edit 2/10 net 30" }).click();
  const editor = page.locator("[data-term-editor]");
  await editor.getByLabel("Per").selectOption("month");
  await editor.getByLabel("Rate (%)").fill("9");
  await expect(editor.getByText(/108 % a year/)).toBeVisible();
  await editor.getByRole("button", { name: "Save term" }).click();
  expect(sent).toEqual([]);
  await editor.getByLabel("Rate (%)").fill("1.5");
  await editor.getByLabel("Grace period (days after the due date)").fill("15");
  await expect(editor.locator("[data-summary-en]")).toHaveText(SENTENCE);
  await expect(editor.locator("[data-summary-fr]")).toContainText(
    "intérêts de 1,5 % par mois après un délai de grâce de 15 jours",
  );
  await expectAccessible(page);
  await editor.getByRole("button", { name: "Save term" }).click();
  await expect(page.getByRole("status")).toHaveText("Payment term 2/10 net 30 saved.");
  expect(sent).toHaveLength(1);
  expect(sent[0]).toMatchObject({
    late_interest_pct: "1.5",
    late_interest_period: "month",
    late_interest_grace_days: 15,
  });
  await expect(page.getByRole("cell", { name: SENTENCE })).toBeVisible();
});
