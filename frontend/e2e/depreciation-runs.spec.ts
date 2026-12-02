import { expect, test, type Page } from "@playwright/test";

import {
  LOCKED,
  ORG,
  PREVIEW,
  bigPreview,
  run,
  runList,
} from "../src/assets/depreciation/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * I-02-T12 — the depreciation run wizard on a mocked API: period → preview (totals by type, the
 * per-asset grid) → Post (one journal, success links it); the GL lock refusal with the API's
 * message; rollback of the latest run with a reason; and the performance budget — a 5,000-asset
 * preview renders in under 2 s with only the visible rows in the DOM (virtualised grid).
 */
const RUNS = `**/api/v1/o/${ORG}/assets/depreciation-runs`;

async function mockRuns(page: Page, first: unknown = runList()) {
  await mockCsrf(page);
  let body = first;
  await page.route(RUNS, (r) => r.fulfill({ json: body }));
  return (next: unknown) => {
    body = next;
  };
}

test("wizard: preview, post once, link the journal", async ({ page }) => {
  const swap = await mockRuns(page);
  await page.route(`${RUNS}/preview`, (r) => r.fulfill({ json: PREVIEW }));
  let posts = 0;
  await page.route(`${RUNS}/post`, async (r) => {
    posts += 1;
    const posted = run({
      id: "r2",
      period_end: "2026-11-30",
      journal: { id: "j-419", number: "JNL-0419", date: "2026-11-30" },
      total: "1261.91",
    });
    swap(runList({ results: [posted, run({ can_roll_back: false })], last_run: posted }));
    await r.fulfill({ status: 201, json: posted });
  });
  await page.goto(`/o/${ORG}/accounting/fixed-assets/depreciation-runs`);
  await expect(page.getByRole("heading", { level: 1, name: "Depreciation runs" })).toBeVisible();
  await expect(page.getByTestId("dep-last-run")).toHaveText("Last run: 31 Oct 2026 · JNL-0412");
  await expect(page.getByLabel("Run depreciation to")).toHaveValue("2026-11-30");
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByRole("heading", { name: /Preview to 30 Nov 2026/ })).toBeVisible();
  await expect(page.getByTestId("dep-total")).toHaveText("$1,261.91");
  await expect(page.getByTestId("dep-by-type")).toContainText("6500 / 1621");
  const grid = page.getByRole("grid", { name: "Charge per asset" });
  await expect(grid).toContainText("Reception desk and shelving");
  await expect(grid).toContainText("$595.24");
  await expectAccessible(page);
  await page.getByRole("button", { name: "Post $1,261.91" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Posted" })).toContainText(
    "✓ Posted JNL-0419 — $1,261.91",
  );
  await expect(page.getByRole("link", { name: "View journal" })).toHaveAttribute(
    "href",
    `/o/${ORG}/accounting/journals/j-419`,
  );
  await expect(page.getByTestId("dep-last-run")).toContainText("30 Nov 2026 · JNL-0419");
  expect(posts).toBe(1);
});

test("the GL lock refusal names the lock and nothing posts", async ({ page }) => {
  await mockRuns(page);
  await page.route(`${RUNS}/preview`, (r) => r.fulfill({ status: 409, json: LOCKED }));
  let posts = 0;
  await page.route(`${RUNS}/post`, (r) => {
    posts += 1;
    return r.fulfill({ status: 500, json: {} });
  });
  await page.goto(`/o/${ORG}/accounting/fixed-assets/depreciation-runs`);
  await page.getByLabel("Run depreciation to").fill("2026-06-30");
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "GL locked" })).toContainText(
    "✕ GL locked to 30 Jun 2026",
  );
  expect(posts).toBe(0);
});

test("rollback: latest run only, reason required", async ({ page }) => {
  const swap = await mockRuns(
    page,
    runList({
      results: [run(), run({ id: "older", period_end: "2026-09-30", can_roll_back: false })],
    }),
  );
  let reason = "";
  await page.route(`${RUNS}/*/rollback`, async (r) => {
    reason = (r.request().postDataJSON() as { reason: string }).reason;
    const rolled = run({
      status: "rolled_back",
      can_roll_back: false,
      reversal_journal: { id: "j-420", number: "JNL-0420", date: "2026-10-31" },
    });
    swap(runList({ results: [rolled], last_run: null }));
    await r.fulfill({ json: rolled });
  });
  await page.goto(`/o/${ORG}/accounting/fixed-assets/depreciation-runs`);
  const history = page.getByTestId("dep-history");
  await expect(history.getByRole("button", { name: "Roll back…" })).toHaveCount(1);
  await history.getByRole("button", { name: "Roll back…" }).click();
  const dialog = page.getByRole("dialog", { name: "Roll back the 31 Oct 2026 run?" });
  await expect(dialog.getByRole("button", { name: "Roll back run" })).toBeDisabled();
  await dialog.getByLabel("Reason (required)").fill("Wrong life on the desk");
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Roll back run" }).click();
  await expect(page.getByRole("status").filter({ hasText: "rolled back" })).toContainText(
    "The 31 Oct 2026 run is rolled back (JNL-0420).",
  );
  expect(reason).toBe("Wrong life on the desk");
  await expect(history).toContainText("Rolled back");
});

test("perf: a 5,000-asset preview renders in under 2 s, virtualised", async ({ page }) => {
  await mockRuns(page);
  const big = bigPreview(5000);
  await page.route(`${RUNS}/preview`, (r) => r.fulfill({ json: big }));
  await page.goto(`/o/${ORG}/accounting/fixed-assets/depreciation-runs`);
  await expect(page.getByRole("button", { name: "Preview" })).toBeEnabled();
  const started = Date.now();
  await page.getByRole("button", { name: "Preview" }).click();
  const grid = page.getByRole("grid", { name: "Charge per asset" });
  await expect(grid.getByText("FA-0001", { exact: true })).toBeVisible();
  const elapsed = Date.now() - started;
  expect(elapsed).toBeLessThan(2000);
  await expect(page.getByTestId("dep-total")).toHaveText("$50,000.00");
  // Only the visible rows are in the DOM, not 5,000.
  const rendered = await grid.locator("[role=row]").count();
  expect(rendered).toBeLessThan(80);
  // The last asset is reachable (search narrows the virtual list).
  await page.getByRole("searchbox", { name: "Search number or name" }).fill("FA-5000");
  await expect(grid.getByText("FA-5000", { exact: true })).toBeVisible();
});
