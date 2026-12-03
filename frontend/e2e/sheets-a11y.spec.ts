import { expect, test } from "@playwright/test";

import { FakeSheetsServer, LEAD_TAB, ORG, WORKBOOK_ID, listAnswer } from "../src/sheets/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";
import { mockSheets } from "./sheets-helpers";

/**
 * L-01-T15 acceptance: axe-core 0 serious / critical issues (and the hidden-label audit) on the
 * Sheets screens in every state — the grid at rest (desktop and phone width), editing a cell,
 * the formula bar's function list, the comment dialog, the tab menu and delete dialog, the
 * conflict panel, the list — and the grid's ARIA: roles, counts and indexes, the active cell as
 * aria-activedescendant, and the polite announcement of the active cell.
 */
const SHEET = `/o/${ORG}/accounting/sheets/${WORKBOOK_ID}`;

for (const width of [1280, 360]) {
  test(`grid roles and announcements; axe clean at rest (${width} px)`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await mockSheets(page);
    await page.goto(SHEET);
    const grid = page.getByRole("grid", { name: "Lead schedule" });
    await expect(grid).toHaveAttribute("aria-rowcount", /\d+/);
    await expect(grid).toHaveAttribute("aria-multiselectable", "true");
    await expect(grid.getByRole("columnheader", { name: "D", exact: true })).toHaveAttribute(
      "aria-colindex",
      "5",
    );
    await expect(grid.getByRole("rowheader", { name: "4", exact: true })).toBeVisible();
    await grid.focus();
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("ArrowRight");
    const announcement = page.locator("[data-cell-announcement]");
    await expect(announcement).toHaveText("D4, 59,950.00, formula =SUM(D2:D3)");
    const active = await grid.getAttribute("aria-activedescendant");
    await expect(page.locator(`[id="${active}"]`)).toHaveAttribute("aria-colindex", "5");
    await expect(page.locator(`[id="${active}"]`)).toHaveAttribute("aria-selected", "true");
    await expectAccessible(page);
  });
}

test("axe clean while editing, with the function list, dialogs and the tab menu", async ({
  page,
}) => {
  await mockSheets(page);
  await page.goto(SHEET);
  const grid = page.getByRole("grid", { name: "Lead schedule" });
  await grid.locator('[data-cell="5:0"]').click();
  await page.keyboard.type("=SU");
  await expect(page.getByRole("textbox", { name: "Edit A6" })).toBeFocused();
  await expectAccessible(page);
  await page.keyboard.press("Escape");

  await page.getByRole("combobox", { name: "Formula" }).click();
  await page.keyboard.type("=SU");
  await expect(page.getByRole("listbox", { name: "Functions" })).toBeVisible();
  await expectAccessible(page);
  await page.keyboard.press("Enter");
  await expect(page.locator("[data-argument-hint]")).toBeVisible();
  await expectAccessible(page);
  await page.keyboard.press("Escape");

  await grid.locator('[data-cell="1:3"]').click();
  await page.keyboard.press("Shift+F2");
  await expect(page.getByRole("dialog", { name: "Comment on D2" })).toBeVisible();
  await expectAccessible(page);
  await page.keyboard.press("Escape");

  await page.getByRole("button", { name: "Actions for tab Lead schedule" }).click();
  await expect(page.getByRole("menu")).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("menuitem", { name: "Delete tab…" }).click();
  await expect(page.getByRole("dialog", { name: "Delete “Lead schedule”?" })).toBeVisible();
  await expectAccessible(page);
});

test("axe clean with a conflict panel", async ({ page }) => {
  const server = await mockSheets(page, new FakeSheetsServer());
  await page.goto(SHEET);
  const grid = page.getByRole("grid", { name: "Lead schedule" });
  await expect(grid.locator('[data-cell="1:2"]')).toHaveText("18420");
  server.saveAs(LEAD_TAB, "C2", 18500, "Ana Nguyen");
  await grid.locator('[data-cell="1:2"]').click();
  await page.keyboard.type("19000");
  await page.keyboard.press("Enter");
  await expect(page.getByText("1 conflict — review the outlined cells")).toBeVisible();
  await grid.locator('[data-cell="1:2"]').click();
  await expect(page.getByRole("region", { name: "Ana Nguyen changed C2 first" })).toBeVisible();
  await expect(grid.locator('[data-cell="1:2"]')).toHaveAccessibleDescription(
    "Conflict: Ana Nguyen saved this cell first",
  );
  await expectAccessible(page);
});

test("axe clean on the sheets list and its New sheet dialog", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/sheets*`, (route) =>
    route.fulfill({ json: listAnswer(route.request().url()) }),
  );
  await page.goto(`/o/${ORG}/accounting/sheets`);
  await expect(page.getByText("3 sheets")).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "New sheet" }).click();
  await expect(page.getByRole("dialog", { name: "New sheet" })).toBeVisible();
  await expectAccessible(page);
});
