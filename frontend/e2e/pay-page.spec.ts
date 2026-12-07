import { expect, test, type Page } from "@playwright/test";

import { payPage, paymentStatus, TOKEN } from "../src/payments/pay/fixtures";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { TEST_CARD } from "./payments-harness";

/**
 * P-02-T12 … T14, T17 — the public pay page on a mocked API with a stand-in Stripe.js
 * (`window.Stripe`, which @stripe/stripe-js uses when present; Stripe's servers aren't reachable
 * from CI): pay with the harness test card → receipt → download equals the stored PDF; an old
 * revision link (`/pay/<token>/r/0`) answers 302 to the current page; each state renders; 360 px,
 * axe and the live region. Proves Numo9's page; Stripe's test mode itself needs live test keys.
 */
const API = `**/api/v1/public/pay/${TOKEN}`;
const PDF = Buffer.from("%PDF-1.7\n% receipt R-2026-0001\n%%EOF\n");

async function fakeStripe(
  page: Page,
  outcome: "succeeded" | "processing" | "declined" = "succeeded",
) {
  await page.route("https://js.stripe.com/**", (route) => route.abort());
  await page.addInitScript((status) => {
    const element = {
      mount(selector: HTMLElement) {
        const field = document.createElement("input");
        field.setAttribute("aria-label", "Card number");
        field.dataset.stripeFake = "card";
        selector.append(field);
      },
      destroy() {},
    };
    (window as unknown as Record<string, unknown>).Stripe = () => ({
      elements: () => ({ create: () => element }),
      confirmPayment: () =>
        Promise.resolve(
          status === "declined"
            ? { error: { message: "Your card was declined." } }
            : { paymentIntent: { status } },
        ),
    });
  }, outcome);
}

async function api(page: Page, body = payPage()) {
  await mockCsrf(page);
  await page.route(API, (route) => route.fulfill({ json: body }));
  await page.route(`${API}?*`, (route) => route.fulfill({ json: body }));
  await page.route(`${API}/intent`, (route) =>
    route.fulfill({
      json: { payment: "p1", client_secret: "pi_1_secret_x", amount: "1017.00", currency: "CAD" },
    }),
  );
  await page.route(`${API}/confirm`, (route) => route.fulfill({ json: { ok: true } }));
  await page.route(`${API}/status?*`, (route) => route.fulfill({ json: paymentStatus() }));
  await page.route(`${API}/receipt?*`, (route) =>
    route.fulfill({
      body: PDF,
      headers: {
        "Content-Type": "application/pdf",
        "Content-Disposition": 'attachment; filename="receipt-R-2026-0001.pdf"',
      },
    }),
  );
}

test("pay with the test card, see the receipt and download it (360 px)", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await fakeStripe(page);
  await api(page);
  await page.goto(`/pay/${TOKEN}`);
  await expect(page.getByRole("note")).toContainText("updated to INV-0101-1");
  const button = page.getByRole("button", { name: "Pay $1,017.00" });
  await expect(button).toBeEnabled();
  await expect(page.locator("[data-pay-live]")).toHaveText("Ready to pay.");
  await page.getByLabel("Card number").fill(TEST_CARD.number);
  await expectAccessible(page);
  const box = await button.boundingBox();
  expect(box!.height).toBeGreaterThanOrEqual(44);
  await button.click();
  await expect(page.getByRole("heading", { name: "Payment received" })).toBeVisible();
  // An <a download> goes through the browser's download manager, outside page.route: fetch the
  // link's URL from the page instead and compare the bytes with the stored PDF.
  const link = page.getByRole("link", { name: "Download receipt (PDF)" });
  const href = await link.getAttribute("href");
  expect(href).toBe(`/api/v1/public/pay/${TOKEN}/receipt?payment=p1`);
  expect(await link.getAttribute("download")).not.toBeNull();
  const bytes = await page.evaluate(async (url) => {
    const response = await fetch(url);
    return Array.from(new Uint8Array(await response.arrayBuffer()));
  }, href!);
  expect(Buffer.from(bytes).equals(PDF)).toBe(true);
  await expectAccessible(page);
});

test("an old revision link redirects (302) to the current page", async ({ page, request }) => {
  const response = await request.get(`/pay/${TOKEN}/r/0`, { maxRedirects: 0 });
  expect(response.status()).toBe(302);
  expect(response.headers()["location"]).toMatch(new RegExp(`/pay/${TOKEN}$`));
  await fakeStripe(page);
  await api(page);
  await page.goto(`/pay/${TOKEN}/r/0`);
  await expect(page).toHaveURL(new RegExp(`/pay/${TOKEN}$`));
  await expect(page.getByRole("note")).toContainText("updated to INV-0101-1");
});

const STATES: [string, ReturnType<typeof payPage>, RegExp][] = [
  ["paid", payPage({ state: "paid" }), /Paid in full/],
  ["void", payPage({ state: "void" }), /This invoice was cancelled/],
  [
    "expired",
    payPage({ state: "expired", invoice: null, payment: null, superseded: null }),
    /This payment link has expired/,
  ],
  [
    "unavailable",
    payPage({ payment: { ...payPage().payment!, available: false } }),
    /Online payment isn't available right now/,
  ],
  [
    "pending",
    payPage({ payment: { ...payPage().payment!, pending: { count: 1, amount: "1017.00" } } }),
    /Your bank payment of \$1,017\.00 is processing/,
  ],
];

for (const [name, body, text] of STATES) {
  test(`state: ${name}`, async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 800 });
    await fakeStripe(page);
    await api(page, body);
    await page.goto(`/pay/${TOKEN}`);
    await expect(page.getByText(text)).toBeVisible();
    await expectAccessible(page);
  });
}

test("a declined card is announced in the live region and the page stays usable (360 px)", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await fakeStripe(page, "declined");
  await api(page);
  await page.goto(`/pay/${TOKEN}`);
  const live = page.locator("[data-pay-live]");
  await expect(live).toHaveAttribute("aria-live", "polite");
  await expect(live).toHaveText("Ready to pay.");
  await page.getByRole("button", { name: "Pay $1,017.00" }).click();
  await expect(live).toHaveText("The payment didn't go through: Your card was declined.");
  await expect(
    page.getByRole("alert").filter({ hasText: "Your card was declined." }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Pay $1,017.00" })).toBeEnabled();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  await expectAccessible(page);
});
