import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { CAR, ORG, carPostings, statementResult } from "./postings-fixtures";

/**
 * FN-03-T14 — the loan's Postings tab on a mocked API: the settings and tie-out strips, overdue /
 * upcoming / posted sections with the API's numbers, journal links (drill to the JE), "Post now"
 * (posted → reload; held → the lock's message), the posting settings saved, and the lender
 * statement match (FN-03-T11) with its difference row highlighted in words.
 */
const LOAN = `**/api/v1/o/${ORG}/finance/loans/${CAR}`;

async function mockPostings(page: Page, first: unknown = carPostings()) {
  await mockCsrf(page);
  let body = first;
  await page.route(`${LOAN}/postings*`, (r) => r.fulfill({ json: body }));
  await page.route(`${LOAN}/statement-match*`, (r) =>
    r.request().method() === "GET"
      ? r.fulfill({ json: { statement: null, match: null } })
      : r.fulfill({ status: 201, json: statementResult }),
  );
  await page.route(`${LOAN}/bank-suggestions*`, (r) => r.fulfill({ json: { results: [] } }));
  return (next: unknown) => {
    body = next;
  };
}

test("postings tab: sections, tie-out and drill to the journal", async ({ page }) => {
  await mockPostings(page);
  await page.goto(`/o/${ORG}/finance/loans/${CAR}?tab=postings`);
  await expect(page.getByRole("tab", { name: "Postings" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page.getByTestId("tieout")).toContainText("Ties out");
  await expect(page.getByTestId("tieout")).toContainText("$34,511.00");
  await expect(page.getByTestId("posting-settings")).toContainText(
    "Month-end interest accrual: on (organisation setting)",
  );
  const overdue = page.getByTestId("postings-overdue");
  await expect(overdue).toContainText("Overdue (1)");
  await expect(overdue).toContainText("Overdue 11 days");
  for (const value of ["692.88", "201.03", "491.85"]) await expect(overdue).toContainText(value);
  const upcoming = page.getByTestId("postings-upcoming");
  await expect(upcoming.getByRole("row")).toHaveCount(4);
  await expect(upcoming).toContainText("494.72");
  const posted = page.getByTestId("postings-posted");
  await expect(posted.getByRole("link", { name: "Journal JE-000412" })).toHaveAttribute(
    "href",
    `/o/${ORG}/accounting/journals/66666666-0000-4000-8000-000000000001`,
  );
  await expect(posted).toContainText("posted by the daily job");
  await expect(posted).toContainText("reversed on");
  await expectAccessible(page);
});

test("post now: posts and reloads; a held payment shows the lock's message", async ({ page }) => {
  const swap = await mockPostings(page);
  let calls = 0;
  await page.route(`${LOAN}/post-line`, async (route) => {
    calls += 1;
    const n = (route.request().postDataJSON() as { n: number }).n;
    if (n === 2) {
      swap(carPostings({ overdue: [] }));
      await route.fulfill({
        status: 201,
        json: { n: 2, status: "posted", entry: { label: "JE-000440" } },
      });
    } else {
      await route.fulfill({
        status: 409,
        json: {
          code: "finance.posting.held",
          detail:
            "Payment 3 of Vehicle loan — RBC Royal Bank (2027-02-01, 692.88) is held: The General ledger lock date is 2027-02-28 (everyone): changes dated on or before it are refused.",
        },
      });
    }
  });
  await page.goto(`/o/${ORG}/finance/loans/${CAR}?tab=postings`);
  await page.getByRole("button", { name: "Post now: payment 2" }).click();
  await expect(page.getByTestId("postings-message")).toHaveText(
    "Payment 2 posted as journal JE-000440.",
  );
  await expect(page.getByTestId("postings-overdue")).toContainText("Nothing here.");
  await page.getByRole("button", { name: "Post now: payment 3" }).click();
  await expect(page.getByTestId("postings-refusal")).toContainText(
    "The General ledger lock date is 2027-02-28",
  );
  expect(calls).toBe(2);
});

test("posting settings are saved", async ({ page }) => {
  await mockPostings(page);
  let sent: Record<string, unknown> | null = null;
  await page.route(`${LOAN}/posting-settings`, async (route) => {
    sent = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({ json: sent });
  });
  await page.goto(`/o/${ORG}/finance/loans/${CAR}?tab=postings`);
  await page.getByLabel("Late fee").fill("25.00");
  await page.getByLabel("Overdue after (days)").fill("3");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect
    .poll(() => sent)
    .toEqual({
      posting_mode: "bank_match",
      overdue_grace_days: 3,
      late_fee_amount: "25.00",
    });
});

test("lender statement: upload and the difference list", async ({ page }) => {
  await mockPostings(page);
  await page.goto(`/o/${ORG}/finance/loans/${CAR}?tab=postings`);
  await page.getByLabel("Statement file (CSV or XLSX)").setInputFiles({
    name: "rbc_vl_0418.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("Payment Date,Balance\n2027-02-01,33526.68\n"),
  });
  await page.getByRole("button", { name: "Upload and match" }).click();
  await expect(page.getByTestId("statement-summary")).toContainText("1 difference.");
  await expect(page.getByTestId("statement-summary")).toContainText(
    "The lender's statement shows a balance of $33,526.68, but the schedule shows $33,524.43 after the 1 Feb 2027 payment.",
  );
  const flagged = page.locator('tr[data-differs="true"]');
  await expect(flagged).toHaveCount(1);
  await expect(flagged).toContainText("Interest +2.25 · Principal -2.25 · Balance +2.25");
  await expect(page.getByTestId("statement-result")).toContainText(
    "Payment 2 isn't on the statement.",
  );
  await expectAccessible(page);
});
