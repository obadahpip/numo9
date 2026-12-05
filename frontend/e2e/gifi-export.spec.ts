import { expect, test, type Page } from "@playwright/test";

import {
  ORG,
  SECTIONS,
  allMapped,
  blockedPreview,
  mappings,
  preview,
} from "../src/tax/gifi/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * G-07-T10 — the T2 export dialog on a mocked API (server side: backend/tests/test_gifi_api.py,
 * test_gifi_aggregation.py): the tie-out summary shows tax-book TB = export before download,
 * downloads only when ready, blockers listed otherwise.
 */
const API = `**/api/v1/o/${ORG}/tax/gifi`;

async function mockExport(page: Page, body: unknown, list: unknown) {
  await mockCsrf(page);
  await page.route(`${API}/codes**`, (route) => route.fulfill({ json: { sections: SECTIONS } }));
  await page.route(`${API}/mappings**`, (route) => route.fulfill({ json: list }));
  await page.route(`${API}/export?**`, (route) => route.fulfill({ json: body }));
}

test("the tie-out shows tax-book TB = export before download", async ({ page }) => {
  await mockExport(page, preview(), allMapped());
  await page.goto(`/o/${ORG}/tax/gifi`);
  await page.getByRole("button", { name: "Export for T2…" }).click();
  const dialog = page.getByRole("dialog", { name: "Export GIFI for the T2" });
  await expect(dialog.getByTestId("gifi-tie-out-verdict")).toHaveText("Tax-book TB = export");
  await expect(dialog.getByTestId("gifi-tie-assets")).toContainText("$128,300.25");
  await expect(dialog.getByTestId("gifi-balance-check")).toHaveText(
    "Total assets (2599) $128,300.25 = total liabilities and equity (3640) $128,300.25",
  );
  await expect(dialog.getByRole("link", { name: "Download GIFI file (.gfi)" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/tax/gifi/export/gfi?year_end=2026-12-31`,
  );
  await expectAccessible(page);
});

test("blocked: the accounts to map are listed and the downloads are disabled", async ({ page }) => {
  await mockExport(page, blockedPreview(), mappings());
  await page.goto(`/o/${ORG}/tax/gifi`);
  await page.getByRole("button", { name: "Export for T2…" }).click();
  const dialog = page.getByRole("dialog", { name: "Export GIFI for the T2" });
  await expect(dialog.getByTestId("gifi-blockers")).toContainText(
    "6995 Meals – team lunches — $40.00",
  );
  await expect(dialog.getByRole("button", { name: "Download CSV" })).toBeDisabled();
});
