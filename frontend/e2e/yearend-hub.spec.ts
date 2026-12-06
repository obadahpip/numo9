import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { entitlements, mockEntitlements } from "./entitlements-fixtures";

/**
 * N-08-T21 — year-end hub on a mocked API, 50 employees: readiness → mark as reviewed → generate
 * → validation results → download the XML; the whole flow must take well under 10 minutes (the
 * acceptance), measured from the first paint to the download.
 */
const ORG = "acme";
const BASE = `**/api/v1/o/${ORG}/payroll/year-end/2026`;
const WITH_YEAREND = entitlements({
  products: ["accounting", "payroll", "practice", "portal"],
  features: [
    ...(entitlements().features as string[]),
    "payroll.yearend.read",
    "payroll.yearend.write",
  ],
});

const TYPE = {
  label: "T4",
  slip_count: 50,
  amended: 0,
  cancelled: 0,
  totals: { "14": "3400000.00" },
  latest_filing: null,
  unfiled_changes: 0,
  can_build: false,
};

function overview(status: string) {
  return {
    tax_year: 2026,
    exists: true,
    status,
    due_date: "2027-03-01",
    rz_account: "",
    reviewed_at: null,
    generated_at: null,
    schema_installed: true,
    readiness: [{ key: "t4", status: "ready", count: 50, message: "50 T4 slips ready.", fix: "" }],
    types: {
      t4: TYPE,
      t4a: { ...TYPE, label: "T4A", slip_count: 0, totals: {} },
      t5: { ...TYPE, label: "T5", slip_count: 0, totals: {} },
    },
  };
}

const slips = Array.from({ length: 50 }, (_, i) => ({
  id: `s-${i}`,
  slip_type: "t4",
  report_type: "original",
  report_type_code: "O",
  is_current: true,
  holder: {
    kind: "worker",
    name: `Employee ${String(i + 1).padStart(2, "0")}`,
    identifier: "*** *** 286",
  },
  province: "ON",
  boxes: { "14": "68000.00", "16": "4034.10", "18": "1077.48", "22": "11250.40" },
  box_labels: {},
  details: { dental_benefit_code: "1" },
  reason: "",
  replaces: null,
  created_at: null,
  problems: [],
}));

const filing = {
  id: "f-1",
  slip_type: "t4",
  report_type: "original",
  reference: "N9000001",
  file_name: "T4-2026-O-N9000001.xml",
  slip_count: 50,
  created_at: "2027-01-10T10:00:00Z",
  valid: true,
  validated_at: "2027-01-10T10:00:00Z",
  schema_version: "1-27-1",
  issues: [],
  warnings: [],
};

test("50 employees: review, generate, see the validation and download the XML", async ({
  page,
}) => {
  const started = Date.now();
  let status = "open";
  // Year-end season of tax year 2026: the hub opens on the previous calendar year.
  await page.clock.setFixedTime(new Date("2027-01-20T10:00:00-05:00"));
  await mockCsrf(page);
  await mockEntitlements(page, ORG, WITH_YEAREND);
  await page.route(BASE, (route) => route.fulfill({ json: overview(status) }));
  await page.route(`${BASE}/slips?type=*`, (route) =>
    route.fulfill({
      json: {
        slip_type: "t4",
        results: slips,
        summary: {
          slip_count: 50,
          totals: { "14": "3400000.00" },
          lines: {},
          remittances: null,
          difference: null,
        },
      },
    }),
  );
  await page.route(`${BASE}/filings`, (route) =>
    route.fulfill({ json: { results: status === "generated" ? [filing] : [] } }),
  );
  await page.route(`${BASE}/review`, (route) => {
    status = "reviewed";
    return route.fulfill({ json: overview(status) });
  });
  await page.route(`${BASE}/generate`, (route) => {
    status = "generated";
    return route.fulfill({ json: { ...overview(status), filings: [filing] } });
  });
  await page.route(`${BASE}/filings/f-1/xml`, (route) =>
    route.fulfill({
      body: "<Submission/>",
      headers: {
        "Content-Type": "application/xml",
        "Content-Disposition": 'attachment; filename="T4-2026-O-N9000001.xml"',
      },
    }),
  );
  await page.goto(`/o/${ORG}/payroll/year-end`);
  await expect(page.getByRole("heading", { name: /Year-end/ })).toBeVisible();
  await expect(page.getByRole("row")).toHaveCount(52); // header + 50 slips + Summary
  await page.getByRole("button", { name: "Mark as reviewed" }).click();
  await page.getByRole("button", { name: "Generate XML returns" }).click();
  await expect(page.getByRole("cell", { name: "Valid", exact: true })).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download T4-2026-O-N9000001.xml" }).click();
  // An <a download> is fetched by the browser's download manager, outside page.route: check the
  // file it asked for (the API's file name header is tested in backend/tests/test_yearend_api.py).
  expect((await download).url()).toMatch(/\/payroll\/year-end\/2026\/filings\/f-1\/xml$/);
  expect(Date.now() - started).toBeLessThan(10 * 60 * 1000);
  await expectAccessible(page);
});
