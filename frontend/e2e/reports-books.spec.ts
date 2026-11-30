import { expect, test, type Page } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";
import { CATALOGUE, profitAndLoss } from "./reports-fixtures";

/**
 * K-07 — two books in the report runner. T15: the book switch in the title bar runs the other
 * book at once and is remembered for the person on the report (the catalogue returns it and the
 * runner opens on it).
 */
test.use({ viewport: { width: 1440, height: 900 } });

const SIDE_BY_SIDE_CHOICES = ["accounting", "tax", "side_by_side"];

/** The catalogue with side-by-side on the P&L and the person's remembered book. */
function catalogue(book: string | null) {
  const copy = structuredClone(CATALOGUE);
  for (const group of copy.categories) {
    for (const report of group.reports as Record<string, unknown>[]) {
      if (report.id !== "profit_and_loss") continue;
      report.book = book;
      for (const param of report.params as { name: string; choices: string[] }[]) {
        if (param.name === "book") param.choices = SIDE_BY_SIDE_CHOICES;
      }
    }
  }
  return copy;
}

async function serve(page: Page, remembered: { book: string | null }) {
  await mockCsrf(page);
  const runs: URL[] = [];
  await page.route("**/api/v1/o/acme/reports", (r) =>
    r.fulfill({ json: catalogue(remembered.book) }),
  );
  await page.route("**/api/v1/o/acme/reports/profit-and-loss/book", (r) => {
    remembered.book = (r.request().postDataJSON() as { book: string }).book;
    return r.fulfill({ status: 204, body: "" });
  });
  await page.route("**/api/v1/o/acme/reports/*/run*", (r) => {
    const url = new URL(r.request().url());
    runs.push(url);
    const body = profitAndLoss(1);
    body.params.book = url.searchParams.get("book") ?? "accounting";
    return r.fulfill({ json: body });
  });
  return runs;
}

test("the book switch runs the tax book at once and is remembered (K-07-T15)", async ({ page }) => {
  const remembered = { book: null as string | null };
  const runs = await serve(page, remembered);
  await page.goto("/o/acme/reports/profit-and-loss");
  const book = page.getByRole("group", { name: "Book" });
  await expect(book.getByRole("button", { name: "Accounting" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await book.getByRole("button", { name: "Tax" }).click();
  await expect.poll(() => runs.at(-1)?.searchParams.get("book")).toBe("tax");
  await expect.poll(() => remembered.book).toBe("tax");

  await page.reload();
  await expect(
    page.getByRole("group", { name: "Book" }).getByRole("button", { name: "Tax" }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect.poll(() => runs.at(-1)?.searchParams.get("book")).toBe("tax");
});

test("side by side shows Accounting · Adjustments · Tax that reconcile per line (K-07-T16)", async ({
  page,
}) => {
  await mockCsrf(page);
  await page.route("**/api/v1/o/acme/reports", (r) =>
    r.fulfill({ json: catalogue("side_by_side") }),
  );
  await page.route("**/api/v1/o/acme/reports/*/run*", (r) => {
    const body = profitAndLoss(1);
    const three = (a: string, t: string) => [a, (Number(t) - Number(a)).toFixed(2), t];
    return r.fulfill({
      json: {
        ...body,
        params: { ...body.params, book: "side_by_side" },
        columns: ["Accounting", "Adjustments", "Tax"].map((part) => ({
          key: `p0:${part.toLowerCase()}`,
          label: `Jan–Dec 2026 · ${part}`,
        })),
        rows: body.rows.map((row) =>
          row.kind === "row"
            ? {
                ...row,
                values:
                  row.key === "account:5400"
                    ? three("2400.00", "1900.00")
                    : three("6200.00", "6200.00"),
                drill: { ...row.drill, columns: [{ book: "accounting" }, null, { book: "tax" }] },
              }
            : row,
        ),
        totals: body.totals.map((row) => ({ ...row, values: three("3800.00", "4300.00") })),
        header: { ...body.header, book_label: "Accounting and tax books, side by side" },
      },
    });
  });
  await page.goto("/o/acme/reports/profit-and-loss");
  const table = page.getByRole("table");
  await expect(table.getByRole("columnheader", { name: "Jan–Dec 2026" })).toHaveAttribute(
    "colspan",
    "3",
  );
  const rent = table.locator('[data-row="account:5400"] td');
  await expect(rent).toHaveText(["$2,400.00", "-$500.00", "$1,900.00"]);
  await expect(table.locator('[data-row="net_income"] td')).toHaveText([
    "$3,800.00",
    "$500.00",
    "$4,300.00",
  ]);
  await expect(page.getByText("Accounting and tax books, side by side")).toBeVisible();
});

test("a tax-book run carries the accent frame and the Tax book label (K-07-T17)", async ({
  page,
}) => {
  await mockCsrf(page);
  await page.route("**/api/v1/o/acme/reports", (r) => r.fulfill({ json: catalogue("tax") }));
  await page.route("**/api/v1/o/acme/reports/*/run*", (r) => {
    const body = profitAndLoss(1);
    return r.fulfill({
      json: {
        ...body,
        params: { ...body.params, book: "tax" },
        header: { ...body.header, book_label: "Tax book" },
      },
    });
  });
  await page.goto("/o/acme/reports/profit-and-loss");
  const section = page.locator("[data-report-body]");
  await expect(section).toHaveAttribute("data-book", "tax");
  await expect(section.locator("[data-tax-book-label]")).toHaveText("Tax book");
});

test.describe("@visual tax book (K-07-T17)", () => {
  test("a P&L in the tax book", async ({ page }) => {
    await mockCsrf(page);
    await page.route("**/api/v1/o/acme/reports", (r) => r.fulfill({ json: catalogue("tax") }));
    await page.route("**/api/v1/o/acme/reports/*/run*", (r) => {
      const body = profitAndLoss(1);
      return r.fulfill({
        json: {
          ...body,
          params: { ...body.params, book: "tax" },
          header: { ...body.header, book_label: "Tax book" },
        },
      });
    });
    await page.goto("/o/acme/reports/profit-and-loss");
    await expect(page.getByRole("table")).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    await expect(page.locator("[data-report-body]")).toHaveScreenshot("reports-tax-book.png");
  });
});

test("the Book Reconciliation: summary card 0.00 ✓, Schedule 1 and the journals (K-07-T19)", async ({
  page,
}) => {
  await mockCsrf(page);
  const copy = catalogue(null);
  copy.categories[0]!.reports.push({
    ...copy.categories[0]!.reports[1]!,
    id: "book_reconciliation",
    slug: "book-reconciliation",
    name: "Book reconciliation",
    description: "Accounting book to tax book by account.",
    params: [
      { name: "date_from", kind: "date", default: null, choices: [], required: true },
      { name: "date_to", kind: "date", default: null, choices: [], required: true },
    ],
  });
  await page.route("**/api/v1/o/acme/reports", (r) => r.fulfill({ json: copy }));
  await page.route("**/api/v1/o/acme/reports/book-reconciliation/run*", (r) => {
    const body = profitAndLoss(1);
    return r.fulfill({
      json: {
        ...body,
        report: "book_reconciliation",
        columns: [
          { key: "accounting", label: "Accounting book" },
          { key: "accounting_only", label: "Accounting only" },
          { key: "tax_only", label: "Tax only" },
          { key: "tax", label: "Tax book" },
        ],
        rows: [],
        totals: [],
        header: { ...body.header, title: "Book reconciliation" },
      },
    });
  });
  await page.route("**/api/v1/o/acme/reports/book-reconciliation?*", (r) =>
    r.fulfill({
      json: {
        date_from: "2026-01-01",
        date_to: "2026-12-31",
        reconciled: true,
        summary: {
          accounting_net_income: "25000.00",
          adjustments: "-1500.00",
          tax_net_income: "23500.00",
          difference: "0.00",
          reconciled: true,
        },
        accounts: [
          {
            account: { id: "a1", code: "6410", name: "Capital cost allowance", type: "expense" },
            section: "profit_and_loss",
            accounting: "0.00",
            accounting_only: "0.00",
            tax_only: "4500.00",
            tax: "4500.00",
            difference: "0.00",
            causes: [
              {
                entry: "e1",
                number: "J-0014",
                date: "2026-12-20",
                journal_type: "tax_adjustment",
                narration: "CCA claim 2026",
                book: "tax",
                amount: "4500.00",
                category: { key: "cca", name: "Capital cost allowance" },
              },
            ],
          },
        ],
        schedule1: {
          accounting_net_income: "25000.00",
          additions: [],
          total_additions: "0.00",
          deductions: [
            {
              key: "cca",
              label: "Capital cost allowance",
              schedule1_line: "403",
              amount: "4500.00",
            },
          ],
          total_deductions: "4500.00",
          tax_net_income: "23500.00",
          difference: "0.00",
          reconciled: true,
        },
      },
    }),
  );
  await page.goto("/o/acme/reports/book-reconciliation");
  const card = page.locator("[data-summary]");
  await expect(card).toHaveAttribute("data-summary", "reconciled");
  await expect(card).toContainText("$0.00 ✓");
  await expect(page.locator("[data-schedule-line=cca]")).toContainText("(line 403)");
  await page.getByText("6410 · Capital cost allowance").click();
  await expect(page.getByRole("link", { name: "J-0014" })).toHaveAttribute(
    "href",
    "/o/acme/accounting/journals/e1",
  );
});
