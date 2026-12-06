import { expect, test } from "@playwright/test";

import { ORG } from "../src/leave/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockLeave } from "./leave-helpers";

/**
 * M-03-T11 acceptance (mocked calendar endpoint, clock fixed on Mon 2026-12-21): the leave
 * calendar is keyboard navigable — Tab reaches the grid's single tab stop, arrows / Home / End /
 * Page Down move the focused day, Enter opens who is away, T switches to the team view whose
 * cells are navigable too; legend with icons and words; axe clean.
 */
test("leave calendar: keyboard navigation in month and team views", async ({ page }) => {
  const requests = await mockLeave(page);
  await page.goto(`/o/${ORG}/people/leave`);
  const grid = page.getByRole("grid", { name: "Leave in December 2026" });
  await expect(grid).toBeVisible();
  await expect(page.locator('[data-day="2026-12-21"]')).toHaveAttribute("tabindex", "0");
  // Tab until the grid's single tab stop has focus
  for (let n = 0; n < 15; n += 1) {
    if (
      await page.locator('[data-day="2026-12-21"]').evaluate((el) => el === document.activeElement)
    )
      break;
    await page.keyboard.press("Tab");
  }
  await expect(page.locator('[data-day="2026-12-21"]')).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(page.locator('[data-day="2026-12-22"]')).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(page.locator('[data-day="2026-12-29"]')).toBeFocused();
  await page.keyboard.press("Home");
  await expect(page.locator('[data-day="2026-12-28"]')).toBeFocused();
  await page.keyboard.press("End");
  await expect(page.locator('[data-day="2027-01-03"]')).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await page.keyboard.press("Home");
  await page.keyboard.press("Enter");
  await expect(page.locator("[data-day-details]")).toHaveAttribute(
    "data-day-details",
    "2026-12-21",
  );
  await expect(
    page.getByText(/Maya Chen — Vacation, Dec 21 to Jan 1 \(7 days\), pending approval/),
  ).toBeVisible();
  await page.keyboard.press("PageDown");
  await expect(page.getByRole("grid", { name: "Leave in January 2027" })).toBeVisible();
  await expect(page.locator('[data-day="2027-01-21"]')).toBeFocused();
  expect(requests.some((u) => u.includes("from=2026-12-28&to=2027-01-31"))).toBe(true);
  await page.keyboard.press("PageUp");
  await page.keyboard.press("t");
  const team = page.getByRole("grid", { name: "Team leave, week of Dec 21" });
  await expect(team).toBeVisible();
  await page.locator('[data-cell="0:2026-12-21"]').focus();
  await page.keyboard.press("ArrowDown");
  await expect(page.locator('[data-cell="1:2026-12-21"]')).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(page.locator('[data-cell="1:2026-12-22"]')).toBeFocused();
  await expect(page.locator("[data-legend]")).toContainText("Family responsibility leave");
  await expectAccessible(page);
});
