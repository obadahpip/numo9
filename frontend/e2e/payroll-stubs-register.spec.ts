import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * N-05-T09 — payroll register with drill-down to the journal, and the stub viewer, on a mocked
 * API (shapes of backend/numo9/payroll/stubs_api.py; behaviour tested against the API in
 * backend/tests/test_payroll_stubs_api.py). Acceptance: drill to JE works — the register row
 * opens the employee's lines and "Open journal" reaches the payroll journal page.
 */
const ORG = "acme";
const RUN = "5d0b0c7e-2f4c-4b7f-9b1a-0c6f1d2e3a45";
const MAYA = "b1b2c3d4-0000-4000-8000-000000000002";
const JOURNAL = "c1b2c3d4-0000-4000-8000-000000000003";
const STUB = "a1b2c3d4-0000-4000-8000-000000000001";

const tieout = {
  status: "ok",
  status_label: "Ties to the journal",
  checked_at: "2026-12-11T15:00:00+00:00",
  checked_by: null,
  difference: "0.00",
  rows: [
    {
      account: 1,
      code: "2210",
      name: "2210 CPP payable",
      register: "-295.22",
      journal: "-295.22",
      difference: "0.00",
    },
  ],
};

const register = {
  report: "payroll_register",
  params: { run: "2026-25" },
  columns: [
    { key: "hours", label: "Hours" },
    { key: "gross", label: "Gross pay" },
    { key: "net", label: "Net pay" },
  ],
  rows: [
    {
      key: "department:OPS",
      label: "Operations (OPS)",
      kind: "section",
      level: 0,
      values: [],
      drill: null,
    },
    {
      key: `worker:${MAYA}`,
      label: "Maya Chen",
      kind: "row",
      level: 1,
      values: ["75.00", "2615.38", "1892.57"],
      drill: {
        kind: "payroll_lines",
        worker: MAYA,
        employee_number: "E-0007",
        lines: [
          {
            line: 11,
            run: RUN,
            run_number: "2026-25",
            pay_date: "2026-12-11",
            journal: JOURNAL,
            journal_number: 42,
          },
        ],
      },
    },
  ],
  totals: [
    {
      key: "total",
      label: "Total — 1 employees",
      kind: "total",
      level: 0,
      values: ["75.00", "2615.38", "1892.57"],
      drill: null,
    },
  ],
  alerts: [],
  header: { title: "Payroll register" },
  runs: [
    {
      id: RUN,
      number: "2026-25",
      pay_date: "2026-12-11",
      status: "posted",
      journal: { id: JOURNAL, number: 42 },
      tieout,
    },
  ],
};

test("register: drill-down from an employee to the payroll journal", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/payroll/reports/register?**`, (route) =>
    route.fulfill({ json: register }),
  );
  await page.route(`**/api/v1/o/${ORG}/accounting/journals/${JOURNAL}**`, (route) =>
    route.fulfill({ json: { id: JOURNAL, number: 42, lines: [] } }),
  );
  await page.goto(`/o/${ORG}/payroll/register?run=2026-25`);
  await expect(page.getByText("Ties to journal 42")).toBeVisible();
  await page.getByRole("button", { name: "Show Maya Chen's lines" }).click();
  const drill = page.locator("[data-drill]");
  const journal = drill.getByRole("link", { name: "Open journal 42" });
  await expect(journal).toHaveAttribute("href", `/o/${ORG}/accounting/journals/${JOURNAL}`);
  await expectAccessible(page);
  await journal.click();
  await expect(page).toHaveURL(new RegExp(`/o/${ORG}/accounting/journals/${JOURNAL}`));
});

test("stubs: open an employee's stub on a phone-sized screen", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/payroll/runs/${RUN}/stubs`, (route) =>
    route.fulfill({
      json: {
        run: {
          id: RUN,
          number: "2026-25",
          status: "posted",
          pay_date: "2026-12-11",
          posted: true,
          journal: { id: JOURNAL, number: 42 },
        },
        batch: null,
        stubs: [
          {
            id: STUB,
            worker: { id: MAYA, name: "Maya Chen", employee_number: "E-0007" },
            line: 11,
            version: 1,
            versions: 1,
            is_current: true,
            status: "ready",
            status_label: "Ready",
            error: "",
            language: "en-ca",
            net: "1892.57",
            file_name: "Pay-stub-2026-25-Maya-Chen-v1.pdf",
            generated_at: "2026-12-11T15:00:10+00:00",
            reason: "",
          },
        ],
        tieout,
        can: { generate: true },
      },
    }),
  );
  await page.goto(`/o/${ORG}/payroll/runs/${RUN}/stubs`);
  await expect(page.getByRole("heading", { name: "Pay stubs · Pay run 2026-25" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Open Maya Chen's stub" })).toBeVisible();
  await expectAccessible(page);
});
