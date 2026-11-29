import { expect, test } from "@playwright/test";

import { mockAging } from "./aging-fixtures";
import { expectAccessible } from "./auth-helpers";

/**
 * K-03-T06 — aging settings per organisation: the aged receivables report opens with the
 * organisation's buckets; changing them in "Aging settings" saves them and the report re-runs
 * with the new bucket columns (the run itself names no buckets: the server uses the setting).
 */
test("changing the aging buckets updates the report", async ({ page }) => {
  const state = await mockAging(page);
  await page.goto("/o/acme/reports/aged-receivables-summary");
  const table = page.getByRole("table", { name: "Aged receivables summary" });
  await expect(table.getByRole("columnheader", { name: "61–90 days" })).toBeVisible();

  await page.getByText("Aging settings").click();
  const form = page.getByRole("form", { name: "Aging settings" });
  await expect(form.getByRole("textbox", { name: "Buckets (days)" })).toHaveValue("30, 60, 90");
  await form.getByRole("textbox", { name: "Buckets (days)" }).fill("15, 45");
  await form.getByRole("combobox", { name: "Age by" }).click();
  await page.getByRole("option", { name: "Invoice date" }).click();
  await form.getByRole("button", { name: "Save settings" }).click();

  await expect(form.getByRole("status")).toHaveText("Aging settings saved.");
  await expect(table.getByRole("columnheader", { name: "16–45 days" })).toBeVisible();
  await expect(table.getByRole("columnheader", { name: "Over 45 days" })).toBeVisible();
  await expect(table.getByRole("columnheader", { name: "61–90 days" })).toHaveCount(0);
  expect(state.edges).toEqual([15, 45]);
  expect(state.basis).toBe("invoice_date");
  expect(state.runs.at(-1)?.searchParams.get("buckets")).toBeNull();
  await expectAccessible(page);
});

test("a run's own buckets still win", async ({ page }) => {
  const state = await mockAging(page);
  await page.goto("/o/acme/reports/aged-receivables-summary");
  await page.getByRole("textbox", { name: "Buckets (days)" }).first().fill("30");
  await page.getByRole("button", { name: "Update" }).click();
  await expect.poll(() => state.runs.at(-1)?.searchParams.get("buckets")).toBe("30");
  await expect(page.getByRole("columnheader", { name: "Over 30 days" })).toBeVisible();
});
