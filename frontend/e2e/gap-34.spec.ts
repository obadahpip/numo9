import { expect, test, type APIRequestContext } from "@playwright/test";

import { expectAccessible } from "./auth-helpers";
import { DESK, FURNITURE, ORG, mockRegister, row } from "./fixed-assets-fixtures";

/**
 * I-01-T22 — @gap-34 (xero_teardown §5.10: Xero's fixed assets are unusable until a start date
 * is set and `/FixedAssets` is a hard 404). In Numo9 a fresh organisation opens Fixed assets and
 * adds an asset without any setup step (the start date is derived from the conversion date), and
 * `/fixed-assets` and the legacy-style URLs redirect to the register — never a 404. API half:
 * backend/tests/test_assets_gap34.py; the redirect map: src/routing/gap34.test.ts.
 */

const CLASS_8 = {
  id: 3,
  class_no: "8",
  description: "furniture, fixtures, most equipment",
  rate: "20.00",
  method: "db",
  rate_label: "20 % declining balance",
  label: "Class 8 — furniture, fixtures, most equipment · 20 % declining balance",
  half_year_rule: true,
  aii_eligible: true,
  immediate_expensing_eligible: true,
  cost_cap: null,
  effective_from: "1990-01-01",
  effective_to: null,
};

test("@gap-34 a fresh organisation opens Fixed assets and adds an asset with no setup", async ({
  page,
}) => {
  await mockRegister(page, []);
  await page.route("**/api/v1/o/acme/cca-classes*", (r) =>
    r.fulfill({ json: { results: [CLASS_8] } }),
  );
  await page.route("**/api/v1/o/acme/assets/schedule-preview", (r) =>
    r.fulfill({ json: { rows: [], totals: { book_charge: "0.00", cca: "0.00" }, problems: {} } }),
  );
  const created = {
    ...row(),
    status: "registered",
    residual_value: "0.00",
    book_rate: null,
    useful_life_months: 120,
    convention: "full_month",
    cca_class: CLASS_8,
    half_year_rule: true,
    aii_flag: false,
    immediate_expensing: false,
    opening_accum_dep: "0.00",
    accounts: { cost: null, accumulated: null, expense: null },
    registered_at: "2026-12-02T10:00:00Z",
    registered_by: "Owner",
    bought_before_start: false,
    start_date: "2026-01-01",
    can_edit: true,
    can_register: false,
    can_delete: false,
    created_at: "2026-12-02T10:00:00Z",
  };
  const posts: unknown[] = [];
  await page.route("**/api/v1/o/acme/assets", (r) => {
    if (r.request().method() !== "POST") return r.fallback();
    posts.push(r.request().postDataJSON());
    return r.fulfill({ status: 201, json: created });
  });
  await page.route(`**/api/v1/o/acme/assets/${DESK}`, (r) => r.fulfill({ json: created }));

  await page.goto(`/o/${ORG}/accounting/fixed-assets`);
  await expect(page.getByRole("heading", { name: "Fixed assets", level: 1 })).toBeVisible();
  await expect(page.getByText("Your fixed-asset register")).toBeVisible();
  await expect(page.getByText(/start date/i)).toHaveCount(0); // no "set a start date" wall
  await expectAccessible(page);

  await page.getByRole("link", { name: "Add asset" }).first().click();
  await expect(page).toHaveURL(`/o/${ORG}/accounting/fixed-assets/new`);
  await page.getByLabel("Asset type").selectOption(FURNITURE);
  await page.getByLabel(/^Name/).fill("Reception desk");
  await page.getByLabel(/^Cost/).fill("10000");
  await page.getByLabel("In-service date").fill("2026-07-01");
  await page.getByRole("button", { name: "Save and register" }).click();
  await expect(page).toHaveURL(`/o/${ORG}/accounting/fixed-assets/${DESK}`);
  expect(posts).toHaveLength(1);
  expect(posts[0]).toMatchObject({ name: "Reception desk", cost: "10000", register: true });
});

async function finalPath(request: APIRequestContext, path: string, org?: string) {
  const headers: Record<string, string> = org ? { cookie: `numo9_org=${org}` } : {};
  let url = path;
  const statuses: number[] = [];
  for (let hop = 0; hop < 5; hop++) {
    const response = await request.get(url, { maxRedirects: 0, headers });
    statuses.push(response.status());
    const location = response.headers()["location"];
    if (response.status() < 300 || response.status() >= 400 || !location) break;
    const next = new URL(location, "http://placeholder");
    url = `${next.pathname}${next.search}`;
  }
  return { url, statuses };
}

for (const [path, org] of [
  ["/fixed-assets", ORG],
  ["/FixedAssets", ORG],
  ["/fixedassets/register", ORG],
  ["/o/acme/fixed-assets", undefined],
  ["/o/acme/FixedAssets/", undefined],
  ["/o/acme/assets", undefined],
] as const) {
  test(`@gap-34 ${path}${org ? " (current organisation)" : ""} → the register`, async ({
    request,
  }) => {
    const { url, statuses } = await finalPath(request, path, org);
    expect(statuses).not.toContain(404);
    expect(statuses.at(-1)).toBe(200);
    expect(url).toBe(`/o/${ORG}/accounting/fixed-assets`);
  });
}
