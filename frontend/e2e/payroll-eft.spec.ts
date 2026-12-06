import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * N-06-T10 — step 5 direct-deposit file on a mocked API: create the file for a posted run, then
 * download it (the browser saves the CPA 005 file); the decoder page shows a file's records.
 */
const ORG = "acme";
const RUN = "5d0b0c7e-2f4c-4b7f-9b1a-0c6f1d2e3a45";
const RUN_URL = `**/api/v1/o/${ORG}/payroll/runs/${RUN}`;
const FILE_NAME = "PAYROLL-2026-25-20261211-0001.txt";

const run = {
  id: RUN,
  number: "2026-25",
  run_type: "regular",
  status: "posted",
  status_label: "Posted",
  tax_method: "periodic",
  off_cycle: false,
  stale: false,
  schedule: { id: "s1", name: "Bi-weekly staff" },
  period_start: "2026-11-22",
  period_end: "2026-12-05",
  pay_date: "2026-12-11",
  employees: 2,
  totals: {
    gross: "6173.07",
    benefits: "0.00",
    employee_deductions: "1136.00",
    employer_contributions: "405.90",
    net: "5037.07",
    approval_amount: "6578.97",
    cash_needed: "6578.97",
  },
  confirmation: "2026-25",
  approval: {
    amount: "6578.97",
    limit: "30000.00",
    within_limit: true,
    is_preparer: true,
    next_approvers: [],
  },
  history: [],
  approved_by: "Omar Haddad",
  posted_by: "Dana Lee",
  posted_at: "2026-12-07T16:02:00+00:00",
  journal: { id: "j-1", number: 1482, date: "2026-12-11" },
  links: [
    {
      key: "journal",
      available: true,
      available_after: null,
      href: `/o/${ORG}/accounting/journals/j-1`,
    },
    { key: "register", available: false, available_after: "N-05", href: null },
    {
      key: "eft",
      available: true,
      available_after: null,
      href: `/o/${ORG}/payroll/runs/${RUN}#eft-file`,
    },
    { key: "stubs", available: false, available_after: "N-05", href: null },
  ],
  reverses: null,
  reversal: null,
  allowed_actions: ["mark_paid", "reverse"],
  can: { approve: true, post: true, eft: true },
};

const summary = {
  run: { id: RUN, number: "2026-25", status: "posted" },
  posted: true,
  due_date: "2026-12-11",
  count: 2,
  total: "5037.07",
  excluded: [],
  blocking: [],
  originators: [
    {
      id: "o-rbc",
      name: "RBC payroll",
      institution: "003",
      originator_id: "•••• 2345",
      is_default: true,
    },
  ],
  originator: "o-rbc",
  next_file_number: 1,
  file: null,
};

const file = {
  id: "f-1",
  file_name: FILE_NAME,
  file_creation_number: 1,
  creation_date: "2026-12-09",
  due_date: "2026-12-11",
  payment_count: 2,
  total: "5037.07",
  sha256: "a".repeat(64),
  status: "generated",
  originator: { id: "o-rbc", name: "RBC payroll" },
  created_by: "Dana Lee",
  download_count: 0,
};

test("step 5: create the direct-deposit file, then download it", async ({ page }) => {
  await mockCsrf(page);
  let created = false;
  await page.route(RUN_URL, (route) => route.fulfill({ json: run }));
  await page.route(`${RUN_URL}/eft-file`, (route) => {
    if (route.request().method() === "POST") {
      created = true;
      return route.fulfill({
        status: 201,
        json: { ...summary, file, created: true, next_file_number: 2 },
      });
    }
    return route.fulfill({ json: created ? { ...summary, file } : summary });
  });
  await page.route(`${RUN_URL}/eft-file/download`, (route) =>
    route.fulfill({
      body: `A000000001MPS0012345${" ".repeat(1444)}\r\n`,
      headers: {
        "Content-Type": "text/plain; charset=us-ascii",
        "Content-Disposition": `attachment; filename="${FILE_NAME}"`,
      },
    }),
  );
  await page.goto(`/o/${ORG}/payroll/runs/${RUN}`);
  const panel = page.locator("[data-eft-panel]");
  await expect(panel.getByRole("heading", { name: "Download direct-deposit file" })).toBeVisible();
  await expect(panel.getByText("2 deposits")).toBeVisible();
  await expect(panel.getByText("Total $5,037.07")).toBeVisible();
  await panel.getByRole("button", { name: "Create direct-deposit file" }).click();
  const link = panel.getByRole("link", { name: `Download ${FILE_NAME}` });
  await expect(link).toBeVisible();
  const [download] = await Promise.all([page.waitForEvent("download"), link.click()]);
  expect(download.suggestedFilename()).toBe(FILE_NAME);
  await expectAccessible(page);
});

test("decoder page shows a file's records", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/eft/decode`, (route) =>
    route.fulfill({
      json: {
        valid: true,
        records: [
          {
            record: 1,
            type: "A",
            creation_date: "2026-12-09",
            fields: [{ name: "originator_id", start: 11, end: 20, kind: "a", value: "MPS0012345" }],
            segments: [],
          },
          {
            record: 2,
            type: "C",
            fields: [{ name: "record_type", start: 1, end: 1, kind: "a", value: "C" }],
            segments: [
              {
                segment: 1,
                amount_cents: 204738,
                due_date: "2026-12-11",
                fields: [
                  { name: "payee_name", start: 105, end: 134, kind: "a", value: "Maya Chen" },
                ],
              },
            ],
          },
          { record: 3, type: "Z", fields: [], segments: [] },
        ],
        problems: [],
        totals: {
          credit_value: 204738,
          credit_count: 1,
          debit_value: 0,
          debit_count: 0,
          records: 3,
        },
      },
    }),
  );
  await page.goto(`/o/${ORG}/payroll/eft/decoder`);
  await page.getByLabel("Or paste its contents").fill("A000000001MPS0012345");
  await page.getByRole("button", { name: "Decode" }).click();
  await expect(page.getByText("Valid file: 3 records, 1 credit, $2,047.38.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Record 2 · C" })).toBeVisible();
  await expect(page.locator('[data-field="payee_name"]')).toContainText("Maya Chen");
  await expectAccessible(page);
});
