import { expect, test } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf, mockPlatformMe } from "./auth-helpers";

/**
 * N-12-T14 — console CRA payroll tables (`/console/payroll-editions`): upload the July edition,
 * read the validation report, open the review page, check the diff and activate it from 1 July.
 * Acceptance: the flow takes < 2 minutes. Fixtures in the API's shape
 * (backend/numo9/payroll/editions_api.py; behaviour tested against the API in
 * backend/tests/test_payroll_editions_api.py).
 */
const ID = "7d4c1f0e-1111-4a2b-9c3d-0123456789ab";

const july = {
  id: ID,
  name: "T4127 July 2026",
  tax_year: 2026,
  effective_from: "2026-07-01",
  effective_until: null,
  status: "validated",
  status_label: "Validated",
  source_name: "t4127-2026-07.xlsx",
  source_format: "xlsx",
  checksum: "abc",
  confirmed: false,
  uploaded_by: { name: "Alex Platform", email: "alex@numo9.ca" },
  uploaded_at: "2026-06-20T14:00:00Z",
  validated_at: "2026-06-20T14:00:01Z",
  activated_by: null,
  activated_at: null,
  superseded_at: null,
  problems: 0,
  can_activate: true,
  uploaded_by_you: false,
  metadata: { source: "CRA T4127" },
  validation_report: [],
  figures: {},
};

const january = {
  ...july,
  id: "jan",
  name: "T4127 January 2026",
  status: "active",
  status_label: "Active",
  effective_from: "2026-01-01",
};

test("upload, review the diff and activate an edition in under 2 minutes", async ({ page }) => {
  const started = Date.now();
  await mockCsrf(page);
  await mockPlatformMe(page, ["platform.console.view", "platform.payroll_editions.manage"]);
  let edition: Record<string, unknown> = july;
  const activations: Record<string, unknown>[] = [];
  let uploaded = false;
  await page.route("**/api/v1/platform/payroll-editions", (route) => {
    if (route.request().method() === "POST") {
      uploaded = true;
      return route.fulfill({ status: 201, json: july });
    }
    return route.fulfill({ json: { editions: uploaded ? [july, january] : [january] } });
  });
  await page.route(`**/api/v1/platform/payroll-editions/${ID}`, (route) =>
    route.fulfill({ json: edition }),
  );
  await page.route(`**/api/v1/platform/payroll-editions/${ID}/diff`, (route) =>
    route.fulfill({
      json: {
        edition: july,
        previous: january,
        changes: [
          {
            section: "misc",
            key: "cea",
            field: "value",
            old: "1501",
            new: "1600",
            change: "changed",
          },
        ],
        counts: { changed: 1, added: 0, removed: 0 },
      },
    }),
  );
  await page.route(`**/api/v1/platform/payroll-editions/${ID}/activate`, (route) => {
    activations.push(jsonBody(route));
    edition = { ...july, status: "active", status_label: "Active", can_activate: false };
    return route.fulfill({ json: edition });
  });

  await page.goto("/console/payroll-editions");
  await expect(page.getByRole("heading", { name: "CRA payroll tables" })).toBeVisible();
  await page.getByLabel("Choose a file").setInputFiles({
    name: "t4127-2026-07.xlsx",
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: Buffer.from("PK"),
  });
  await expect(page.locator('[data-upload-result="validated"]')).toContainText(
    "passed every check",
  );
  await expectAccessible(page);
  await page.getByRole("link", { name: "Open T4127 July 2026" }).click();

  await expect(page.getByRole("heading", { name: "T4127 July 2026" })).toBeVisible();
  const viewer = page.locator("[data-diff-viewer]");
  await expect(viewer.locator('[data-change="changed"]')).toContainText("1600");
  await page.getByRole("button", { name: "Activate…" }).click();
  const dialog = page.getByRole("dialog", { name: "Activate T4127 July 2026" });
  await expect(dialog.getByLabel("Effective date")).toHaveValue("2026-07-01");
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Activate from July 1, 2026" }).click();
  await expect(page.getByText("T4127 July 2026 is active from July 1, 2026.")).toBeVisible();
  expect(activations).toEqual([{ effective_from: "2026-07-01" }]);
  expect(Date.now() - started).toBeLessThan(120_000);
});
