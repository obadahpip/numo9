import { expect, test } from "@playwright/test";

import { auditLabels, blocking, describeFindings, runAxe } from "../../../packages/ui/e2e/a11y";

/**
 * Q-01-T08 — website layout: header (mega-nav, locale switch), footer (legal, status link),
 * keyboard navigation, axe 0 serious/critical at desktop and phone width.
 */
for (const width of [1280, 360] as const) {
  test.describe(`${width} px`, () => {
    test.use({ viewport: { width, height: 900 } });

    for (const path of ["/en", "/fr", "/en/pricing"]) {
      test(`axe: ${path} has no serious or critical violations`, async ({ page }) => {
        await page.goto(path);
        await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
        const findings = blocking(await runAxe(page));
        expect(findings, describeFindings(findings)).toEqual([]);
        expect(await auditLabels(page)).toEqual([]);
      });
    }
  });
}

test.describe("desktop header", () => {
  test.use({ viewport: { width: 1280, height: 900 } });

  test("skip link is the first stop and moves focus to the main content", async ({ page }) => {
    await page.goto("/en");
    await page.keyboard.press("Tab");
    const skip = page.getByRole("link", { name: "Skip to main content" });
    await expect(skip).toBeFocused();
    await expect(skip).toBeVisible();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/#main$/);
  });

  test("Products mega-nav works with the keyboard alone", async ({ page }) => {
    await page.goto("/en");
    const trigger = page.getByRole("button", { name: "Products" });
    // the mega-nav is a client component: retry until hydrated
    await expect(async () => {
      await trigger.focus();
      await page.keyboard.press("Enter");
      await expect(trigger).toHaveAttribute("aria-expanded", "true", { timeout: 1000 });
    }).toPass();
    await expect(trigger).toHaveAttribute("aria-expanded", "true");
    const panel = page.locator(
      `#${await trigger.getAttribute("aria-controls")}`.replace(/:/g, "\\:"),
    );
    await expect(panel).toBeVisible();
    // axe on the open menu too
    const findings = blocking(await runAxe(page));
    expect(findings, describeFindings(findings)).toEqual([]);
    await page.keyboard.press("Tab");
    await expect(panel.getByRole("link", { name: /Accounting/ })).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(panel.getByRole("link", { name: /Tax/ })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(trigger).toHaveAttribute("aria-expanded", "false");
    await expect(trigger).toBeFocused();
    // ArrowDown opens on the first product; Enter follows the link
    await page.keyboard.press("ArrowDown");
    await expect(panel.getByRole("link", { name: /Accounting/ })).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowDown");
    await expect(panel.getByRole("link", { name: /Payroll/ })).toBeFocused();
    const href = await panel.getByRole("link", { name: /Payroll/ }).getAttribute("href");
    expect(href).toBe("/en/products/payroll");
  });

  test("the locale switch opens the same page in French", async ({ page }) => {
    await page.goto("/en/pricing");
    await page.getByRole("link", { name: "Français" }).click();
    await expect(page).toHaveURL(/\/fr\/pricing$/);
    await expect(page.locator("html")).toHaveAttribute("lang", "fr-CA");
    await expect(page.getByRole("link", { name: "English" })).toHaveAttribute(
      "href",
      "/en/pricing",
    );
  });

  test("footer: legal pages, status link, no tracking cookies", async ({ page, context }) => {
    await page.goto("/en");
    const footer = page.getByRole("contentinfo");
    for (const name of ["Terms", "Privacy", "Acceptable use", "Cookies", "Security"]) {
      await expect(footer.getByRole("link", { name, exact: true })).toBeVisible();
    }
    await expect(footer.getByRole("link", { name: "System status" })).toHaveAttribute(
      "href",
      "https://status.numo9.example",
    );
    expect(await context.cookies()).toEqual([]);
  });
});

test.describe("phone header", () => {
  test.use({ viewport: { width: 360, height: 800 } });

  test("Menu disclosure lists the products and pages, keyboard reachable", async ({ page }) => {
    await page.goto("/en");
    const menu = page.getByRole("button", { name: "Menu" });
    // the disclosure is a client component: retry until hydrated
    await expect(async () => {
      await menu.focus();
      await page.keyboard.press("Enter");
      await expect(menu).toHaveAttribute("aria-expanded", "true", { timeout: 1000 });
    }).toPass();
    await expect(page.getByRole("button", { name: "Close menu" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    await page.keyboard.press("Tab");
    await expect(page.locator("header").getByRole("link", { name: "Accounting" })).toBeFocused();
    await expect(page.locator("header").getByRole("link", { name: "Pricing" })).toBeVisible();
  });

  test("touch targets are at least 44 px tall", async ({ page }) => {
    await page.goto("/en");
    for (const name of ["Menu", "Free trial"]) {
      const box = await page
        .getByRole(name === "Menu" ? "button" : "link", { name })
        .first()
        .boundingBox();
      expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
    }
  });
});
