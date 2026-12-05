import { expect, test } from "@playwright/test";

import { ORG } from "../src/people/fixtures";
import { expectAccessible } from "./auth-helpers";
import { manyWorkers, mockWorkers } from "./people-helpers";

/**
 * M-01-T11 acceptance (on a mocked workers API; the API's rules are tested in
 * backend/tests/test_people_api.py and test_people_list_export.py): the employee list shows 1,000
 * workers in under a second (virtualised grid), and the export has no SIN column.
 */
test("employee list: 1,000 workers in < 1 s; export without SIN", async ({ page }) => {
  const answered: number[] = [];
  await mockWorkers(page, manyWorkers(1000), answered);
  await page.goto(`/o/${ORG}/people/employees`);
  await expect(page.getByRole("link", { name: "Last0001, First1" })).toBeVisible();
  // From the list answer to the painted grid (the API's own time: test_people_list_export.py).
  expect(Date.now() - (answered.at(-1) ?? 0)).toBeLessThan(1000);
  await expect(page.getByText("1,000 of 1,000 workers")).toBeVisible();
  const href = await page.getByRole("link", { name: "Export CSV" }).getAttribute("href");
  const columns = new URL(href ?? "", "http://x").searchParams.get("columns") ?? "";
  expect(columns.split(",")).not.toContain("sin");
  expect(columns).toContain("employee_number");
  await expectAccessible(page);
});

test("employee list: filters go to the server", async ({ page }) => {
  const requests = await mockWorkers(page);
  await page.goto(`/o/${ORG}/people/employees`);
  await page.getByRole("tab", { name: /Contractors/ }).click();
  await expect.poll(() => requests.at(-1) ?? "").toContain("type=contractor");
  await page.getByLabel("Province").selectOption("QC");
  await expect.poll(() => requests.at(-1) ?? "").toContain("province=QC");
});
