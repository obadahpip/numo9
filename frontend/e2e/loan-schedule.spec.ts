import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { CAR, ORG, carSchedule, carWhatIf } from "./schedule-fixtures";

/**
 * FN-02-T15 — the loan's Schedule tab on a mocked API: the summary tiles and every table value
 * are the API's (the car loan's schedule from the Python engine), the header stays put while the
 * virtualised table scrolls to the last payment, chips name the status (posted links its
 * journal), and the export links download this schedule.
 */
async function mockSchedule(page: Page, body: unknown = carSchedule) {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/finance/loans/${CAR}/schedule*`, (r) =>
    r.fulfill({ json: body }),
  );
  await page.route(`**/api/v1/o/${ORG}/finance/loans/${CAR}/what-if*`, (r) =>
    r.fulfill({ json: carWhatIf }),
  );
}

test("schedule tab: tiles and table show the API's numbers", async ({ page }) => {
  await mockSchedule(page);
  await page.goto(`/o/${ORG}/finance/loans/${CAR}?tab=schedule`);
  await expect(page.getByRole("tab", { name: "Schedule" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page.getByTestId("tile-payment")).toContainText("$692.88");
  await expect(page.getByTestId("tile-payment")).toContainText("60 payments · last $692.64");
  await expect(page.getByTestId("tile-interest")).toContainText("$6,572.56");
  await expect(page.getByTestId("tile-interest")).toContainText("Total cost $41,572.56");
  await expect(page.getByTestId("tile-ytd")).toContainText("$201.03");
  await expect(page.getByTestId("tile-payoff")).toContainText("Interest remaining $6,167.65");
  await expect(page.getByTestId("schedule-version")).toContainText("Version 1 · Initial schedule");
  const grid = page.getByRole("grid", { name: "Payments of the schedule" });
  const first = grid.getByRole("row").nth(1);
  for (const value of ["35,000.00", "692.88", "203.88", "489.00", "34,511.00"]) {
    await expect(first).toContainText(value);
  }
  await expect(first).toContainText("Posted");
  await expect(first.getByRole("link", { name: "Journal JE-0412" })).toHaveAttribute(
    "href",
    `/o/${ORG}/accounting/journals/66666666-0000-4000-8000-000000000001`,
  );
  await expect(grid.getByRole("row").nth(2)).toContainText("Scheduled");
  await page.getByText("Explain").first().click();
  await expect(page.getByText(/absorbs the rounding/)).toBeVisible();
  await expectAccessible(page);
});

test("schedule tab: virtualised rows scroll under a sticky header to the final payment", async ({
  page,
}) => {
  await mockSchedule(page);
  await page.goto(`/o/${ORG}/finance/loans/${CAR}?tab=schedule`);
  const grid = page.getByRole("grid", { name: "Payments of the schedule" });
  await expect(grid.getByRole("row").nth(1)).toContainText("203.88");
  // only the visible rows are in the DOM
  expect(await grid.locator("tr[data-row-index]").count()).toBeLessThan(60);
  const header = grid.getByRole("columnheader", { name: "Cumulative interest" });
  const top = (await header.boundingBox())!.y;
  await page.locator("[data-grid-scroller]").evaluate((el) => el.scrollTo(0, el.scrollHeight));
  const last = grid.locator('tr[data-row-index="59"]');
  await expect(last).toContainText("692.64");
  await expect(last).toContainText("Last payment adjusted -$0.24 for rounding");
  await expect(last).toContainText("0.00");
  expect(Math.abs((await header.boundingBox())!.y - top)).toBeLessThan(2);
});

test("schedule tab: export links and a draft's preview", async ({ page }) => {
  await mockSchedule(page, { ...carSchedule, version: null, versions: 0 });
  await page.goto(`/o/${ORG}/finance/loans/${CAR}?tab=schedule`);
  await expect(page.getByTestId("schedule-version")).toContainText("Preview");
  await expect(page.getByRole("link", { name: "Export PDF" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/finance/loans/${CAR}/schedule/export?export=pdf`,
  );
  await expect(page.getByRole("link", { name: "Export XLSX" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/finance/loans/${CAR}/schedule/export?export=xlsx`,
  );
});

test("schedule tab: the what-if slider projects in the browser (FN-02-T18)", async ({ page }) => {
  await mockSchedule(page);
  let calls = 0;
  await page.route(`**/api/v1/o/${ORG}/finance/loans/${CAR}/what-if*`, (r) => {
    calls += 1;
    return r.fulfill({ json: carWhatIf });
  });
  await page.goto(`/o/${ORG}/finance/loans/${CAR}?tab=schedule`);
  const card = page.getByTestId("what-if");
  await expect(card.getByTestId("what-if-payoff")).toHaveText("1 Nov 2031");
  await card.getByLabel("Extra amount").fill("692.88");
  await expect(card.getByTestId("what-if-payoff")).toHaveText("1 Jul 2029");
  await expect(card).toContainText("28 payments sooner");
  await expect(card.getByTestId("what-if-outflow")).toHaveText("$1,385.76");
  expect(calls).toBe(1);
  await card.getByRole("button", { name: "Make it a plan" }).click();
  const dialog = page.getByRole("dialog", { name: "Record an extra payment" });
  await expect(dialog.getByLabel("Amount")).toHaveValue("692.88");
  await expect(dialog.getByRole("radio", { name: "With every payment" })).toBeChecked();
});
