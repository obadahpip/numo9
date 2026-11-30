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
