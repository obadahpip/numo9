import { expect, test } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * T-05H-T06 — Report a problem (< 60 s, draft preserved) and My requests with the status synced
 * from GitHub. Fixtures in the API's shape (backend/numo9/support/api.py; the webhook sync is
 * tested in backend/tests/test_support_webhook.py).
 */
const request = (status: string) => ({
  id: "r-1",
  number: 1234,
  kind: "defect",
  impact: "wrong",
  severity: "sev-3",
  module: "",
  title: "Invoice total is wrong",
  description: "",
  status,
  has_screenshot: false,
  on_github: true,
  reported_at: "2026-11-09T15:00:00Z",
  acknowledge_by: "2026-11-10T17:00:00Z",
  acknowledged_at: null,
  resolved_at: null,
  closed_at: null,
  updated_at: "2026-11-09T15:00:00Z",
});

test("report a problem in under a minute, then follow its status", async ({ page }) => {
  await mockCsrf(page);
  let mine: unknown[] = [];
  let posted: Record<string, unknown> | null = null;
  await page.route("**/api/v1/support/requests", (r) => {
    if (r.request().method() === "POST") {
      posted = jsonBody(r);
      mine = [request("received")];
      return r.fulfill({ status: 201, json: request("received") });
    }
    return r.fulfill({ json: { requests: mine } });
  });

  await page.goto("/help/requests");
  await expect(page.getByText("You haven't sent any request yet.")).toBeVisible();

  const started = Date.now();
  await page.getByRole("button", { name: "Help" }).click();
  await page.getByRole("button", { name: "Report a problem" }).click();
  const dialog = page.getByRole("dialog", { name: "Report a problem" });
  await dialog.getByRole("radio", { name: /Something is wrong/ }).click();
  await dialog.getByLabel("Summary").fill("Invoice total is wrong");
  // Closing by mistake keeps the draft.
  await page.keyboard.press("Escape");
  await page.keyboard.press("Control+Shift+H");
  await expect(dialog.getByLabel("Summary")).toHaveValue("Invoice total is wrong");
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("We've received your request #1234.")).toBeVisible();
  await expect(page.getByText(/respond by Tuesday, November 10 at 12:00 ET/)).toBeVisible();
  expect(Date.now() - started).toBeLessThan(60_000);
  expect(posted).toMatchObject({ impact: "wrong", context: { route: "/help/requests" } });
  await page.getByRole("button", { name: "Done" }).click();

  // GitHub moves the issue on; the webhook updates the request; My requests shows it.
  mine = [request("acknowledged")];
  await page.getByRole("button", { name: "Refresh" }).click();
  const timeline = page.getByRole("list", { name: "Progress of request #1234" });
  await expect(timeline.locator('[aria-current="step"]')).toHaveText(/Acknowledged/);
  mine = [request("fix_released")];
  await page.getByRole("button", { name: "Refresh" }).click();
  await expect(timeline.locator('[aria-current="step"]')).toHaveText(/Fix released/);
  await expectAccessible(page);
});

test("French: Signaler un problème", async ({ page, context, baseURL }) => {
  await context.addCookies([{ name: "numo9_locale", value: "fr-CA", url: baseURL! }]);
  await mockCsrf(page);
  await page.route("**/api/v1/support/requests", (r) =>
    r.fulfill({ json: { requests: [request("in_progress")] } }),
  );
  await page.goto("/help/requests");
  await expect(page.getByRole("heading", { name: "Mes demandes" })).toBeVisible();
  await expect(
    page
      .getByRole("list", { name: "Progression de la demande no 1234" })
      .locator('[aria-current="step"]'),
  ).toHaveText(/En cours/);
  await page.keyboard.press("Control+Shift+H");
  await expect(page.getByRole("dialog", { name: "Signaler un problème" })).toBeVisible();
});
