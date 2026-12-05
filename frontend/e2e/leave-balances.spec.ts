import { expect, test } from "@playwright/test";

import { balance, ledgerEntry, ORG, statement } from "../src/leave/fixtures";
import { WORKER_ID } from "../src/people/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockEntitlements } from "./entitlements-fixtures";
import { WITH_LEAVE } from "./leave-helpers";
import { mockWorkers } from "./people-helpers";

/**
 * M-03-T14 acceptance (mocked people, leave and audit APIs): on the employee profile's Leave tab
 * a manual adjustment with a reason is saved, appears in the ledger, and appears in the audit log
 * (its History button opens the audit record showing who and the reason).
 */
const REASON = "Correction: 1.5 h of a March request not taken";
const ADJ = "00000000-0000-4000-8000-000000000777";

test("leave tab: manual adjustment with reason appears in the audit log", async ({ page }) => {
  await mockWorkers(page);
  await mockEntitlements(page, ORG, WITH_LEAVE);
  await page.route(`**/api/v1/o/${ORG}/my-permissions`, (route) =>
    route.fulfill({ json: { permissions: ["hr.worker.view", "hr.leave.view", "hr.leave.edit"] } }),
  );
  const adjustment = ledgerEntry({
    id: ADJ,
    kind: "adjustment",
    effective_date: "2026-12-02",
    days: "0.2",
    hours: "1.5",
    reason: REASON,
    source: "",
    created_by: "Priya Singh",
    balance_days: "5.2",
  });
  let adjusted: Record<string, unknown> | null = null;
  await page.route(`**/api/v1/o/${ORG}/leave/balances?*`, (route) =>
    route.fulfill({ json: { as_of: "2026-12-06", results: [balance()] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/leave/balances/statement*`, (route) =>
    route.fulfill({
      json: adjusted
        ? { ...statement(), results: [...statement().results, adjustment] }
        : statement(),
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/leave/adjustments`, (route) => {
    adjusted = route.request().postDataJSON() as Record<string, unknown>;
    return route.fulfill({
      status: 201,
      json: { ...adjustment, balance: balance({ days: "5.2" }) },
    });
  });
  await page.route(`**/api/v1/o/${ORG}/audit/records/leave.LeaveEntry/${ADJ}*`, (route) =>
    route.fulfill({
      json: {
        record: {
          type: "leave.LeaveEntry",
          type_label: "Leave entry",
          id: ADJ,
          label: "adjustment",
        },
        viewer: { time_format: "24h", time_zone: "America/Toronto" },
        next: null,
        results: [
          {
            id: "e1",
            at: "2026-12-02T14:00:00Z",
            action: "leave.leaveentry.created",
            action_label: "Created",
            verb: "created",
            actor: {
              kind: "user",
              label: "Priya Singh",
              user: { id: "u2", name: "Priya Singh", email: "priya@mapleandpine.ca" },
              impersonator: null,
            },
            record: {
              type: "leave.LeaveEntry",
              type_label: "Leave entry",
              id: ADJ,
              label: "adjustment",
            },
            changes: [{ field: "reason", label: "Reason", old: null, new: REASON, masked: false }],
            meta: {},
            ip: null,
            device: "",
            request_id: "",
            batch_id: null,
            is_batch_summary: false,
          },
        ],
      },
    }),
  );
  await page.goto(`/o/${ORG}/people/employees/${WORKER_ID}`);
  await page.getByRole("tab", { name: "Leave" }).click();
  await expect(page.getByRole("list", { name: "Leave balances" })).toContainText("5 days");
  await page.getByRole("button", { name: "Adjust balance…" }).click();
  const drawer = page.getByRole("dialog", { name: "Adjust Vacation (Ontario) balance" });
  await drawer.getByRole("button", { name: "Hours" }).click();
  await drawer.getByLabel(/^Hours/).fill("1.5");
  await drawer.getByLabel("Effective date").fill("2026-12-02");
  await drawer.getByLabel(/^Reason/).fill(REASON);
  await drawer.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText(/Adjustment saved: \+0\.2 days/)).toBeVisible();
  expect(adjusted).toMatchObject({ hours: "1.5", reason: REASON, effective_date: "2026-12-02" });
  const row = page.locator('[data-entry-kind="adjustment"]');
  await expect(row).toContainText(REASON);
  await row.getByRole("button", { name: "History" }).click();
  const history = page.getByRole("dialog");
  await expect(history.getByText("Priya Singh")).toBeVisible();
  await expect(history.getByText(REASON)).toBeVisible();
  await expectAccessible(page);
});
