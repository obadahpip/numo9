import { expect, test } from "@playwright/test";

import { expectAccessible, expectNoHorizontalScroll } from "./auth-helpers";
import { mockDashboard, OWNER_DEFAULT } from "./org-dashboard-fixtures";

/**
 * K-05-T07 — the organisation home: widgets load on their own (skeleton, then figures); one
 * failing widget shows its own error with Try again and doesn't break the others; customise —
 * drag to reorder (keyboard: Space, arrow, Space), remove, add from the library drawer — and Done
 * saves the order; reset restores the role default.
 */
test("one failing widget doesn't break the others", async ({ page }) => {
  const state = await mockDashboard(page, { failOnce: ["pnl_snapshot"] });
  await page.goto("/o/acme/home");
  const failed = page.locator("[data-widget='pnl_snapshot']");
  await expect(failed).toHaveAttribute("data-widget-state", "error");
  await expect(failed.getByText("Profit and loss couldn't be loaded")).toBeVisible();
  await expect(failed.getByText("Reference: web-5f1c9e2a7b3d4e10")).toBeVisible();
  for (const key of OWNER_DEFAULT.filter((k) => k !== "pnl_snapshot")) {
    await expect(page.locator(`[data-widget='${key}']`)).toHaveAttribute(
      "data-widget-state",
      "ready",
    );
  }
  await failed.getByRole("button", { name: "Try again" }).click();
  await expect(failed).toHaveAttribute("data-widget-state", "ready");
  await expect(failed.getByText("$6,149.60")).toBeVisible();
  expect(state.calls.pnl_snapshot).toBe(2);
  expect(state.calls.bank_cash).toBe(1); // the retry reloads that widget only
  await expectAccessible(page);
});

test("reorder by keyboard, remove, add and save", async ({ page }) => {
  const state = await mockDashboard(page);
  await page.goto("/o/acme/home");
  await expect(page.locator("[data-widget='bank_cash']")).toHaveAttribute(
    "data-widget-state",
    "ready",
  );
  await page.getByRole("button", { name: "Customise dashboard" }).click();
  await expect(page.getByRole("heading", { name: "Customising your dashboard" })).toBeVisible();

  const handle = page.getByRole("button", { name: "Move Bank & cash balances", exact: true });
  await handle.focus();
  await page.waitForTimeout(300);
  // dnd-kit measures the grid after pick-up: give each key a moment.
  for (const key of ["Space", "ArrowRight", "Space"]) {
    await page.keyboard.press(key);
    await page.waitForTimeout(300);
  }
  await expect(page.locator("[data-dashboard-announcer]")).toContainText(
    "Bank & cash balances moved to position 2 of 8.",
  );

  await page.getByRole("button", { name: "Remove Exceptions" }).click();
  await expect(page.locator("[data-widget='exceptions']")).toHaveCount(0);
  await page.getByRole("button", { name: "Add widget" }).click();
  const drawer = page.getByRole("dialog", { name: "Widget library" });
  await drawer.getByRole("button", { name: "Add Account watchlist" }).click();
  await expect(drawer.locator("[data-library-widget='account_watchlist']")).toContainText(
    "On your dashboard",
  );
  await drawer.getByRole("button", { name: "Close" }).click();
  await page.getByRole("button", { name: "Done" }).click();

  await expect(page.getByRole("heading", { name: "Home", level: 1 })).toBeVisible();
  expect(state.saved.at(-1)).toEqual([
    "cash_in_out",
    "bank_cash",
    "invoices_owed",
    "bills_to_pay",
    "deadlines",
    "pnl_snapshot",
    "approvals",
    "account_watchlist",
  ]);
  const order = await page
    .locator("[data-widget-grid] > [data-widget]")
    .evaluateAll((els) => els.map((el) => el.getAttribute("data-widget")));
  expect(order).toEqual(state.saved.at(-1));

  await page.getByRole("button", { name: "Customise dashboard" }).click();
  await page.getByRole("button", { name: "Reset to my role's default" }).click();
  await page.getByRole("button", { name: "Done" }).click();
  expect(state.saved.at(-1)).toEqual(OWNER_DEFAULT);
});

test("a gated widget shows its gate, the page still works; one column at 360 px", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await mockDashboard(page, { gated: ["deadlines"] });
  await page.goto("/o/acme/home");
  const gated = page.locator("[data-widget='deadlines']");
  await expect(gated).toHaveAttribute("data-widget-state", "gated");
  await expect(gated.getByText("Tax and filing deadlines needs the Tax product")).toBeVisible();
  await expect(gated.getByRole("link", { name: "See packages" })).toHaveAttribute(
    "href",
    "/o/acme/settings/subscription",
  );
  await expect(page.locator("[data-widget='bank_cash']")).toHaveAttribute(
    "data-widget-state",
    "ready",
  );
  await expectNoHorizontalScroll(page);
});
