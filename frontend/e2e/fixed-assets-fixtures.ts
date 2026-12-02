/** Fixtures of the I-01 fixed-asset suites (fixed-assets.spec.ts, gap-34.spec.ts). */
import type { Page } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";

export const ORG = "acme";
export const DESK = "66666666-0000-4000-8000-000000000001";
export const LAPTOP = "66666666-0000-4000-8000-000000000002";
export const FURNITURE = "77777777-0000-4000-8000-000000000001";

export const row = (over: Record<string, unknown> = {}) => ({
  id: DESK,
  number: "FA-0001",
  name: "Reception desk",
  asset_type: { id: FURNITURE, name: "Furniture and fixtures" },
  status: "registered",
  serial_number: "RD-2026",
  location: "Front office",
  purchase_date: "2026-07-01",
  in_service_date: "2026-07-01",
  cost: "10000.00",
  book_method: "sl",
  cca_class: { class_no: "8", rate: "20.00" },
  source: { kind: "" },
  updated_at: "2026-11-30T10:00:00Z",
  ...over,
});
const laptop = row({
  id: LAPTOP,
  number: "FA-0002",
  name: "Dell Latitude laptop",
  status: "draft",
  cost: "1899.00",
  cca_class: null,
});

export const reconciliation = {
  as_of: "2026-12-31",
  balanced: true,
  register_cost: "11899.00",
  gl_cost: "11899.00",
  register_accum: "0.00",
  gl_accum: "0.00",
  register_nbv: "11899.00",
  gl_nbv: "11899.00",
  difference: "0.00",
  rows: [],
};

export async function mockRegister(page: Page, results: unknown[] = [row(), laptop]) {
  await mockCsrf(page);
  const all = results as { status: string }[];
  const counts = {
    draft: all.filter((r) => r.status === "draft").length,
    registered: all.filter((r) => r.status === "registered").length,
    disposed: all.filter((r) => r.status === "disposed").length,
  };
  await page.route("**/api/v1/o/acme/views?*", (r) => r.fulfill({ json: [] }));
  await page.route("**/api/v1/o/acme/asset-types", (r) =>
    r.fulfill({
      json: {
        results: [
          {
            id: FURNITURE,
            name: "Furniture and fixtures",
            cost_account: { id: "a1", code: "1620", name: "Furniture and fixtures" },
            accum_dep_account: { id: "a2", code: "1621", name: "Accumulated amortization" },
            dep_expense_account: { id: "a3", code: "6500", name: "Amortization" },
            default_book_method: "sl",
            default_book_rate: null,
            default_useful_life_months: 120,
            default_cca_class_no: "8",
            template_key: "furniture",
            assets: all.length,
          },
        ],
      },
    }),
  );
  await page.route("**/api/v1/o/acme/assets/overview", (r) =>
    r.fulfill({
      json: {
        start_date: "2026-01-01",
        start_source: "fiscal_year",
        setup_required: false,
        status_counts: counts,
        empty: all.length === 0,
        asset_types: 1,
      },
    }),
  );
  await page.route("**/api/v1/o/acme/assets/reconciliation*", (r) =>
    r.fulfill({ json: reconciliation }),
  );
  const list = (url: string) => {
    const status = new URL(url).searchParams.get("status");
    const shown = status ? all.filter((r) => r.status === status) : all;
    return {
      results: shown,
      count: shown.length,
      next_offset: null,
      status_counts: counts,
      total_cost: "0.00",
    };
  };
  await page.route("**/api/v1/o/acme/assets?*", (r) =>
    r.fulfill({ json: list(r.request().url()) }),
  );
  await page.route("**/api/v1/o/acme/assets", (r) =>
    r.request().method() === "GET" ? r.fulfill({ json: list(r.request().url()) }) : r.fallback(),
  );
}
