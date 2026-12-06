import { expect, test, type Page } from "@playwright/test";

import {
  GST_ID,
  obligationDetail,
  obligationList,
  PAY_ID,
  paymentDetail,
} from "../src/tax/payments/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * G-09-T28 … T31 — Tax payments on a mocked API (the rules are tested on the real API in
 * backend/tests/test_taxpayments_api.py): the list matching wireframe G-09.1 (route chip, tabs
 * with counts, filters and total, cards grouped by due date, amount-labelled buttons, refund
 * expected never payable).
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}/tax-payments`;
const PAGE = `/o/${ORG}/tax/payments`;

export async function mockList(page: Page, body: unknown = obligationList()): Promise<void> {
  await mockCsrf(page);
  await page.route(`${API}/obligations/`, (route) => route.fulfill({ json: body }));
}

test("G-09-T28: list matches wireframe G-09.1", async ({ page }) => {
  await mockList(page);
  await page.goto(PAGE);
  await expect(page.getByRole("heading", { level: 1, name: "Tax payments" })).toBeVisible();
  await expect(page.getByText("Sent through Sandbox provider (stub)")).toBeVisible();
  await expect(page.getByRole("tab", { name: /Owing/ })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByText("Total owing: $2,776.46")).toBeVisible();
  await expect(page.getByRole("heading", { level: 2 })).toHaveText([
    "Due July 31, 2026",
    "Due October 31, 2026",
    "Due November 15, 2026",
  ]);
  const card = page.locator(`[data-obligation="${GST_ID}"]`);
  await expect(card.getByRole("button", { name: "Pay $1,234.56" })).toBeVisible();
  await expect(page.getByText("Refund expected: $310.00")).toBeVisible();
  await page.getByLabel("Type").selectOption("payroll_remittance");
  await expect(page.getByText("Total owing: $1,541.90")).toBeVisible();
  await expectAccessible(page);
});

test("G-09-T29: review — pre-flight, Pay $1,234.56 to CRA, a double click creates one payment, live status", async ({
  page,
}) => {
  await mockList(page);
  await page.route(`${API}/obligations/${GST_ID}*`, (route) =>
    route.fulfill({ json: obligationDetail() }),
  );
  const posts: unknown[] = [];
  await page.route(`${API}/payments/`, async (route) => {
    posts.push(route.request().postDataJSON());
    await new Promise((resolve) => setTimeout(resolve, 300));
    await route.fulfill({
      status: posts.length === 1 ? 201 : 200,
      json: { created: posts.length === 1, send_error: null, payment: paymentDetail() },
    });
  });
  await page.route(`${API}/payments/${PAY_ID}/status`, (route) =>
    route.fulfill({
      json: {
        id: PAY_ID,
        status: "confirmed",
        status_label: "Confirmed",
        confirmation_no: "CRA-77881",
        failure_reason: "",
        final: true,
        receipt: false,
        updated_at: "2026-10-20T15:06:00Z",
      },
    }),
  );
  await page.goto(PAGE);
  await page
    .locator(`[data-obligation="${GST_ID}"]`)
    .getByRole("button", { name: "Pay $1,234.56" })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading", { name: "Before you pay" })).toBeVisible();
  await dialog.getByRole("button", { name: "Pay $1,234.56 to CRA" }).dblclick();
  await expect(dialog.getByRole("status").last()).toHaveText(
    "Payment confirmed. Confirmation number CRA-77881.",
    { timeout: 10_000 },
  );
  expect(posts).toHaveLength(1);
  await expectAccessible(page);
});

test("G-09-T30: assisted route (F2) — copy, deep link in a new tab, record it, under 90 s", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const started = Date.now();
  await mockList(page);
  await page.route(`${API}/obligations/${GST_ID}*`, (route) =>
    route.fulfill({ json: obligationDetail() }),
  );
  const records: unknown[] = [];
  await page.route(`${API}/obligations/${GST_ID}/record`, (route) => {
    records.push(route.request().postDataJSON());
    return route.fulfill({
      status: 201,
      json: paymentDetail({ status: "confirmed", route: "assisted", confirmation_no: "CRA-5521" }),
    });
  });
  await page.goto(PAGE);
  await page
    .locator(`[data-obligation="${GST_ID}"]`)
    .getByRole("button", { name: "Pay $1,234.56" })
    .click();
  const panel = page.locator("[data-assisted]");
  await panel.getByRole("button", { name: "Copy Program account" }).click();
  await expect(panel.getByText("Program account copied.")).toBeVisible();
  await expect(panel.getByRole("link", { name: /Pay on CRA My Payment/ })).toHaveAttribute(
    "target",
    "_blank",
  );
  await panel.getByLabel("Confirmation number").fill("CRA-5521");
  await panel.getByRole("button", { name: "Record payment" }).click();
  await expect(panel.getByText(/recorded, confirmation CRA-5521/)).toBeVisible();
  expect(records).toHaveLength(1);
  expect(Date.now() - started).toBeLessThan(90_000);
});

test("G-09-T31: payment detail — the timeline equals the events", async ({ page }) => {
  await mockCsrf(page);
  const detail = paymentDetail();
  await page.route(`${API}/payments/${PAY_ID}`, (route) => route.fulfill({ json: detail }));
  await page.goto(`${PAGE}/${PAY_ID}`);
  await expect(page.locator("[data-timeline] li")).toHaveCount(detail.timeline.length);
  await expect(page.locator("[data-timeline] li").nth(1)).toContainText("Initiated → Submitted");
  await expect(page.getByRole("button", { name: "Cancel payment" })).toBeVisible();
  await expectAccessible(page);
});
