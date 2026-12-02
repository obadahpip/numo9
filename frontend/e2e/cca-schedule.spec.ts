import { expect, test, type Page } from "@playwright/test";

import { ORG, YEAR, posted, schedule, unclaimed } from "../src/tax/cca/fixtures";
import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * I-03-T20 — the CCA schedule on a mocked API (server side: backend/tests/test_cca_api.py):
 * editing a claim updates the impact panel live (no request per keystroke), the 0 / Optimal / Max
 * buttons, totals, Save with the version, Post with the confirmation (accounting book unchanged),
 * the tax-book label.
 */
const API = `**/api/v1/o/${ORG}/tax/cca/${YEAR}`;

async function mockSchedule(page: Page, first: unknown = unclaimed()) {
  await mockCsrf(page);
  const calls: { method: string; path: string; body: Record<string, unknown> | null }[] = [];
  let body = first;
  await page.route(API, async (route) => {
    const request = route.request();
    calls.push({
      method: request.method(),
      path: new URL(request.url()).pathname,
      body: request.method() === "GET" ? null : jsonBody(route),
    });
    if (request.method() === "PATCH") body = schedule({ version: 2 });
    await route.fulfill({ json: body });
  });
  await page.route(`${API}/post`, async (route) => {
    calls.push({ method: "POST", path: new URL(route.request().url()).pathname, body: null });
    await route.fulfill({ status: 201, json: posted() });
  });
  return calls;
}

test("editing a claim updates the impact panel live", async ({ page }) => {
  const calls = await mockSchedule(page);
  await page.goto(`/o/${ORG}/tax/cca/${YEAR}`);
  await expect(
    page.getByRole("heading", { level: 1, name: "CCA schedule — tax year ending 31 Dec 2026" }),
  ).toBeVisible();
  await expect(page.getByText("Tax book", { exact: true }).first()).toBeVisible();
  const niAfter = page.getByTestId("cca-ni-after");
  await expect(page.getByTestId("cca-ni-before")).toHaveText("$500.00");
  await expect(niAfter).toHaveText("$500.00");
  const claim = page.getByRole("textbox", { name: "Claim for Class 8" });
  await claim.fill("1,000");
  // Live: the panel follows the keystrokes, nothing is sent.
  await expect(page.getByTestId("cca-claimed")).toHaveText("($1,000.00)");
  await expect(niAfter).toHaveText("($500.00)");
  await expect(page.getByTestId("cca-carry-forward")).toHaveText("$500.00");
  await expect(page.getByTestId("cca-total-claim")).toHaveText("$1,000.00");
  await page.getByRole("button", { name: "Max claim for Class 10" }).click();
  await expect(niAfter).toHaveText("($1,300.00)");
  await expect(page.getByTestId("cca-carry-forward")).toHaveText("$1,300.00");
  await page.getByRole("button", { name: "Optimal claim for Class 8" }).click();
  await expect(claim).toHaveValue("0.00");
  await page.getByRole("button", { name: "Apply optimal to all classes" }).click();
  await expect(claim).toHaveValue("500.00");
  await expect(niAfter).toHaveText("$0.00");
  expect(calls.filter((c) => c.method !== "GET")).toEqual([]);
  await expectAccessible(page);
  // Save sends the claims with the version the screen opened.
  await page.getByRole("button", { name: "Save claims" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Claims saved" })).toContainText(
    "version 2",
  );
  const patch = calls.find((c) => c.method === "PATCH");
  expect(patch?.body).toEqual({ version: 1, claims: { "8": "500.00", "10": "0.00" } });
});

test("post: the confirmation says the accounting book is unchanged; posted is read-only", async ({
  page,
}) => {
  await mockSchedule(page, schedule());
  await page.goto(`/o/${ORG}/tax/cca/${YEAR}`);
  await page.getByRole("button", { name: "Post claim… $1,800.00" }).click();
  const dialog = page.getByRole("dialog", { name: "Post the CCA claim to the tax book" });
  await expect(dialog.getByTestId("cca-accounting-unchanged")).toContainText(
    "Accounting book unchanged",
  );
  await dialog.getByRole("button", { name: "Post claim $1,800.00" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Posted" })).toContainText(
    "Posted JNL-0507",
  );
  await expect(page.getByTestId("cca-status")).toHaveText("Posted");
  await expect(page.getByRole("textbox", { name: "Claim for Class 8" })).toHaveAttribute(
    "readonly",
    "",
  );
  await expect(page.getByRole("button", { name: "Reopen…" })).toBeVisible();
});

test("I-03-T21: the loss toggle shows the consequence sentence on the fixture", async ({
  page,
}) => {
  await mockSchedule(page);
  await page.goto(`/o/${ORG}/tax/cca/${YEAR}`);
  const sentence = page.getByTestId("cca-consequence");
  await expect(sentence).toHaveText("No loss: 1,800.00 of CCA stays in the pools for next year.");
  const toggle = page.getByRole("switch", {
    name: "Claim maximum even if it creates or increases a loss",
  });
  await toggle.click();
  await expect(toggle).toBeChecked();
  await expect(sentence).toHaveText("Creates a non-capital loss of 1,300.00 carried forward.");
  await expect(page.getByTestId("cca-loss-created")).toHaveText("$1,300.00");
  await expect(page.getByTestId("cca-ni-after")).toHaveText("($1,300.00)");
  await expect(page.getByTestId("cca-carry-forward")).toHaveText("$1,300.00");
  await expectAccessible(page);
  await toggle.click();
  await expect(sentence).toHaveText("No loss: 1,800.00 of CCA stays in the pools for next year.");
});
