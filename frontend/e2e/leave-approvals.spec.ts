import { expect, test } from "@playwright/test";

import { inbox, inboxRows, ORG } from "../src/leave/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockLeave } from "./leave-helpers";

/**
 * M-03-T13 acceptance (mocked leave API): 10 pending requests approved in one action — one bulk
 * POST carrying the 10 ids — from the approval inbox; then the inbox is empty.
 */
test("approval inbox: 10 requests approved in one action", async ({ page }) => {
  await mockLeave(page);
  const posts: { ids: string[]; decision: string }[] = [];
  await page.route(`**/api/v1/o/${ORG}/leave/inbox*`, (route) =>
    route.fulfill({ json: posts.length ? inbox({ results: [] }) : inbox() }),
  );
  await page.route(`**/api/v1/o/${ORG}/leave/requests/decisions`, (route) => {
    const body = route.request().postDataJSON() as { ids: string[]; decision: string };
    posts.push(body);
    return route.fulfill({ json: { decision: body.decision, decided: body.ids, failed: [] } });
  });
  await page.goto(`/o/${ORG}/people/leave/approvals`);
  await expect(page.getByRole("tab", { name: "Waiting for me (10)" })).toBeVisible();
  await expect(page.locator("tbody tr")).toHaveCount(10);
  await expectAccessible(page);
  await page.getByRole("checkbox", { name: "Select every request" }).check();
  await expect(page.getByText("10 selected")).toBeVisible();
  await page.getByRole("button", { name: "Approve (10)" }).click();
  await expect(page.getByText("10 requests approved.")).toBeVisible();
  expect(posts).toHaveLength(1);
  expect(posts[0]!.ids).toEqual(inboxRows(10).map((r) => r.id));
  expect(posts[0]!.decision).toBe("approve");
  await expect(page.getByText(/Nothing waiting/)).toBeVisible();
});
