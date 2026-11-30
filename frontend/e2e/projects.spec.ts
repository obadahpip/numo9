import { expect, test, type Page } from "@playwright/test";

import { CUSTOMER, REVENUE, mockInvoiceEditor } from "./invoices-fixtures";

/**
 * J-01 projects on a mocked API: the optional Project column of the shared line grid (T08 —
 * hidden by default, the column chooser shows it, the picker sends the project with the line) and
 * the projects list and project page (T09 — cards or table, health colour, every figure drills).
 * Rules are tested on the real API in backend/tests/test_projects_*.
 */
const ORG = "acme";
export const RENO = "44444444-0000-4000-8000-000000000001";
export const FIT = "44444444-0000-4000-8000-000000000002";

const figures = (over: Record<string, unknown> = {}) => ({
  revenue: "3750.00",
  direct_cost: "1200.00",
  time_cost: "0.00",
  cost: "1200.00",
  margin: "2550.00",
  margin_pct: "68.0",
  health: "good",
  ...over,
});

export const project = (over: Record<string, unknown> = {}) => ({
  id: RENO,
  code: "RENO-24",
  name: "Kitchen renovation",
  description: "",
  customer: { id: CUSTOMER, name: "Maple Leaf Supply Ltd." },
  status: "active",
  status_label: "Active",
  start_date: "2026-11-02",
  end_date: null,
  budget_revenue: "18400.00",
  budget_cost: "13800.00",
  target_margin_pct: "25.00",
  url: `/o/${ORG}/projects/${RENO}`,
  updated_at: "2026-11-30T10:00:00Z",
  actual: figures(),
  ...over,
});

export const fit = project({
  id: FIT,
  code: "FIT-07",
  name: "Store fit-out",
  customer: null,
  target_margin_pct: "30.00",
  actual: figures({
    revenue: "1000.00",
    direct_cost: "800.00",
    cost: "800.00",
    margin: "200.00",
    margin_pct: "20.0",
    health: "warning",
  }),
});

export async function mockProjects(page: Page, rows = [project(), fit]) {
  await page.route(`**/api/v1/o/${ORG}/projects?*`, (r) =>
    r.fulfill({
      json: {
        results: rows,
        count: rows.length,
        counts: { active: rows.length, on_hold: 0, completed: 0, archived: 0 },
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/projects`, (r) =>
    r.fulfill({
      json: {
        results: rows,
        count: rows.length,
        counts: { active: rows.length, on_hold: 0, completed: 0, archived: 0 },
      },
    }),
  );
}

test("line grid: the Project column is hidden by default; the chooser shows it (T08)", async ({
  page,
}) => {
  const state = await mockInvoiceEditor(page);
  await mockProjects(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/o/${ORG}/sales/invoices/new`);
  const form = page.getByRole("form", { name: "New invoice" });
  await expect(form.getByRole("option", { name: "Maple Leaf Supply Ltd." })).toBeAttached();
  await form.getByRole("combobox", { name: "Customer" }).selectOption(CUSTOMER);
  await expect(page.getByRole("columnheader", { name: "Project" })).toHaveCount(0);
  await page.getByRole("button", { name: "Columns" }).click();
  const choice = page.getByRole("checkbox", { name: "Project" });
  await expect(choice).not.toBeChecked();
  await choice.click();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("columnheader", { name: "Project" })).toBeVisible();
  await page.getByRole("textbox", { name: "Description, line 1" }).fill("Cabinet install");
  await page.getByRole("textbox", { name: "Unit price, line 1" }).fill("900");
  await page.getByRole("combobox", { name: "Project, line 1" }).fill("reno");
  await page.getByRole("option", { name: /RENO-24 Kitchen renovation/ }).click();
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect.poll(() => state.posts.length).toBeGreaterThan(0);
  expect(state.posts[0]?.body).toMatchObject({ lines: [{ project: RENO, account: REVENUE }] });
});

test("projects list: cards or table with the margin health; a card opens the project (T09)", async ({
  page,
}) => {
  await mockProjects(page);
  await page.goto(`/o/${ORG}/projects`);
  const card = page.getByRole("link", { name: /RENO-24/ });
  await expect(card.getByText("68.0 % · On target")).toBeVisible();
  await expect(page.getByText("20.0 % · Below target")).toBeVisible();
  await page.getByRole("button", { name: "Table" }).click();
  await expect(page.getByRole("columnheader", { name: "Margin" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("table")).toBeVisible(); // the view is remembered
});

test("project page: every figure drills to its lines (T09)", async ({ page }) => {
  await mockProjects(page);
  await page.route(`**/api/v1/o/${ORG}/projects/${RENO}`, (r) =>
    r.fulfill({ json: { ...project(), tasks: [] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/projects/${RENO}/pnl*`, (r) =>
    r.fulfill({
      json: {
        project: { id: RENO, code: "RENO-24" },
        from: "2026-11-01",
        to: "2026-11-30",
        pnl: figures(),
        life: figures(),
        budget: {
          revenue: "18400.00",
          cost: "13800.00",
          margin: "4600.00",
          remaining_cost: "12600.00",
          remaining_revenue: "14650.00",
        },
        target_margin_pct: "25.00",
        time_cost_available: false,
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/projects/${RENO}/lines*`, (r) => {
    const kind = new URL(r.request().url()).searchParams.get("kind");
    const amount = kind === "revenue" ? "3750.00" : "1200.00";
    return r.fulfill({
      json: {
        kind,
        total: amount,
        count: 1,
        page: 1,
        pages: 1,
        page_size: 50,
        lines: [
          {
            date: "2026-11-04",
            journal: "JE-0003",
            narration: "",
            description: "",
            account: { code: "5100", name: "Job materials" },
            contact: "Northwood Timber",
            amount,
            source: {
              type: "purchases.bill",
              url: `/o/${ORG}/purchases/bills/b1`,
              journal_url: "",
            },
          },
        ],
      },
    });
  });
  await page.goto(`/o/${ORG}/projects/${RENO}`);
  for (const [name, total] of [
    [/Revenue: \$3,750.00/, "$3,750.00"],
    [/Direct costs: \$1,200.00/, "$1,200.00"],
    [/Costs: \$1,200.00/, "$1,200.00"],
  ] as const) {
    await page.getByRole("button", { name }).click();
    const panel = page.getByRole("region", { name: new RegExp(`· \\${total} ·`) });
    await expect(panel).toBeVisible();
    await expect(panel.getByRole("link")).toHaveAttribute("href", `/o/${ORG}/purchases/bills/b1`);
  }
});
