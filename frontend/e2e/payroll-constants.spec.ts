import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * N-01-T07 — Payroll settings, "Constants in use" panel on a mocked API: the July 2026 edition and
 * its CPP / EI figures for Ontario, then Quebec (QPP, QPIP); axe clean.
 */
const ORG = "acme";

const ontario = {
  pay_date: "2026-07-17",
  edition: { id: "e7", name: "T4127 July 2026", tax_year: 2026, effective_from: "2026-07-01" },
  jurisdiction: "ON",
  quebec: false,
  federal: {
    brackets: [{ lower: "0", upper: "58523", rate: "0.14", constant: "0" }],
    bpaf_max: "16452",
    bpaf_min: "14829",
    canada_employment_amount: "1501",
    quebec_abatement: "0.165",
  },
  provincial: {
    brackets: [{ lower: "0", upper: "53891", rate: "0.0505", constant: "0" }],
    bpa: "12989",
    constants: {},
  },
  pension: {
    plan: "CPP",
    rate: "0.0595",
    ympe: "74600",
    basic_exemption: "3500",
    max_contribution: "4230.45",
    second_rate: "0.04",
    yampe: "85000",
    second_max_contribution: "416",
  },
  ei: { rate: "0.0163", mie: "68900", max_premium: "1123.07", employer_multiplier: "1.4" },
  qpip: null,
};

const quebec = {
  ...ontario,
  jurisdiction: "QC",
  quebec: true,
  pension: { ...ontario.pension, plan: "QPP", rate: "0.063", max_contribution: "4479.3" },
  ei: { ...ontario.ei, rate: "0.013", max_premium: "895.7" },
  qpip: {
    employee_rate: "0.0043",
    employer_rate: "0.00602",
    max_insurable: "103000",
    max_employee: "442.9",
    max_employer: "620.06",
  },
};

test("constants in use: Ontario then Quebec for a July 2026 pay date", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/payroll/constants*`, (route) =>
    route.fulfill({ json: route.request().url().includes("province=QC") ? quebec : ontario }),
  );
  await page.goto(`/o/${ORG}/payroll/settings`);
  const panel = page.locator("[data-payroll-constants]");
  await expect(panel.getByRole("heading", { name: "Constants in use" })).toBeVisible();
  await expect(panel.locator("[data-edition]")).toContainText("T4127 July 2026");
  await expect(panel.getByText("$4,230.45")).toBeVisible();
  await panel.getByLabel("Province or territory of employment").selectOption("QC");
  await expect(panel.getByRole("heading", { name: "QPP (pension plan)" })).toBeVisible();
  await expect(
    panel.getByRole("heading", { name: "Quebec Parental Insurance Plan (QPIP)" }),
  ).toBeVisible();
  await expectAccessible(page);
});
