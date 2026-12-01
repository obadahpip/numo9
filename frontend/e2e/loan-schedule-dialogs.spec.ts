import { readFileSync } from "node:fs";

import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { CAR, ORG, carSchedule, carWhatIf } from "./schedule-fixtures";

/**
 * FN-02-T17 — rate-change, extra-payment and payment-holiday dialogs on a mocked API, one test
 * per event: the dialog previews the change with the server (nothing saved), shows which
 * payments stay unchanged, the totals before → after with the difference and the changed
 * payments, then "Save version" commits it with the reason and the schedule reloads as version 2.
 * The previews are the Python engine's real diffs (schedule-recalc-fixtures.json).
 */
type Kind = "rate_change" | "extra_payment" | "payment_holiday";
const previews = JSON.parse(
  readFileSync(new URL("./schedule-recalc-fixtures.json", import.meta.url), "utf-8"),
) as Record<Kind, Record<string, unknown>>;
const API = `**/api/v1/o/${ORG}/finance/loans/${CAR}`;

async function mock(page: Page, kind: Kind) {
  const sent: { preview: Record<string, unknown>[]; commit: Record<string, unknown>[] } = {
    preview: [],
    commit: [],
  };
  let version = 1;
  await mockCsrf(page);
  await page.route(`${API}/schedule*`, (r) =>
    r.fulfill({
      json: {
        ...carSchedule,
        version: {
          ...carSchedule.version,
          version,
          reason: version === 1 ? "Initial schedule" : "Lender notice",
        },
        versions: version,
      },
    }),
  );
  await page.route(`${API}/what-if*`, (r) => r.fulfill({ json: carWhatIf }));
  await page.route(`${API}/recalculate/preview`, (r) => {
    sent.preview.push(r.request().postDataJSON());
    return r.fulfill({ json: previews[kind] });
  });
  await page.route(`${API}/recalculate`, (r) => {
    sent.commit.push(r.request().postDataJSON());
    version = 2;
    return r.fulfill({
      status: 201,
      json: {
        ...previews[kind],
        version: {
          version: 2,
          reason: "Lender notice",
          active: true,
          created_at: "2027-01-20T10:00:00Z",
          created_by: "Dana Lee",
        },
      },
    });
  });
  return sent;
}

async function open(page: Page, button: string) {
  await page.goto(`/o/${ORG}/finance/loans/${CAR}?tab=schedule`);
  await page.getByRole("button", { name: button }).click();
  return page.getByRole("dialog");
}

async function saveWithReason(page: Page) {
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Save version" }).click();
  await expect(dialog.getByRole("alert")).toHaveText("Say why the schedule changes.");
  await dialog.getByLabel("Reason").fill("Lender notice");
  await dialog.getByRole("button", { name: "Save version" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByTestId("recalculation-saved")).toHaveText("Schedule version 2 saved.");
  await expect(page.getByTestId("schedule-version")).toContainText("Version 2 · Lender notice");
}

test("rate change: preview diff, then save version 2", async ({ page }) => {
  const sent = await mock(page, "rate_change");
  const dialog = await open(page, "Change rate");
  await expect(dialog).toContainText("Posted payments never move.");
  await dialog.getByLabel("New annual rate").fill("7.49%");
  await dialog.getByLabel("Effective date").fill("2027-03-01");
  await expect(dialog.getByTestId("diff-kept")).toHaveText(
    "Payments 1 to 3 stay unchanged; payments from 5 are recalculated.",
  );
  const totals = dialog.getByTestId("diff-totals");
  await expect(totals.getByRole("row", { name: /Total interest/ })).toContainText(
    "$6,572.56$7,007.85$435.29",
  );
  await expect(dialog.getByTestId("diff-interest")).toHaveText("Interest added $435.29");
  const changed = dialog.getByRole("table", { name: "Changed payments" });
  await expect(changed.getByRole("row").nth(1)).toContainText("Changed");
  await expect(dialog).toContainText("more payments change");
  await expectAccessible(page);
  expect(sent.preview.at(-1)).toMatchObject({
    kind: "rate_change",
    new_rate: "7.49%",
    date: "2027-03-01",
  });
  await saveWithReason(page);
  expect(sent.commit).toHaveLength(1);
  expect(sent.commit[0]).toMatchObject({ kind: "rate_change", reason: "Lender notice" });
});

test("extra payment: interest saved, payments no longer needed, save", async ({ page }) => {
  const sent = await mock(page, "extra_payment");
  const dialog = await open(page, "Extra payment");
  await dialog.getByLabel("Amount").fill("5,000");
  await dialog.getByLabel("With the payment of").fill("2027-06-01");
  await expect(dialog.getByTestId("diff-interest")).toHaveText("Interest saved $1,633.65");
  const totals = dialog.getByTestId("diff-totals");
  await expect(totals.getByRole("row", { name: /Payments/ })).toContainText("6051-9");
  await expect(totals.getByRole("row", { name: /Payoff date/ })).toContainText("273 days sooner");
  await expect(dialog.getByTestId("diff-kept")).toContainText("payments from 7 are recalculated");
  expect(sent.preview.at(-1)).toMatchObject({
    kind: "extra_payment",
    amount: "5000",
    recurring: false,
  });
  await dialog.getByRole("radio", { name: "With every payment" }).click();
  await expect.poll(() => sent.preview.at(-1)?.recurring).toBe(true);
  await saveWithReason(page);
  expect(sent.commit[0]).toMatchObject({ kind: "extra_payment", amount: "5000", recurring: true });
});

test("payment holiday: skipped payments recalculated, save", async ({ page }) => {
  const sent = await mock(page, "payment_holiday");
  const dialog = await open(page, "Payment holiday");
  await dialog.getByLabel("Payments to skip").fill("2");
  await dialog.getByLabel("First payment to skip").fill("2027-03-01");
  await expect(dialog.getByTestId("diff-interest")).toHaveText("Interest added $242.60");
  await expect(dialog.getByTestId("diff-kept")).toContainText("payments from 4 are recalculated");
  await expect(
    dialog.getByTestId("diff-totals").getByRole("row", { name: /Payoff date/ }),
  ).toContainText("same day");
  expect(sent.preview.at(-1)).toMatchObject({
    kind: "payment_holiday",
    payments: 2,
    date: "2027-03-01",
  });
  await saveWithReason(page);
  expect(sent.commit[0]).toMatchObject({ kind: "payment_holiday", payments: 2 });
});
