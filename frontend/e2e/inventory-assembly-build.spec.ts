import { expect, test, type Page } from "@playwright/test";

import {
  ACCOUNT,
  API,
  ITEM,
  ORG,
  V1,
  V1_BODY,
  buildBody,
  mockBoms,
  mockItemBasics,
} from "./assembly-fixtures";
import { expectAccessible } from "./auth-helpers";

/**
 * H-08-T09 build dialog on a mocked API (wireframes H-08.2, H-08.3): "can build up to N" with
 * the limiting component highlighted, needed / on hand / status per component (HW-12 back-ordered,
 * not blocking), the batch picker of the batch-tracked PT-500 (H-06-T11, FEFO suggestion), the
 * labour / overhead line defaulting to the bill's 25.00 × quantity with its absorption account, the
 * preview (2,251.56 + 125.00 = 2,376.56 for five sets), the draft saved and posted; a short
 * component's 409 listed and the retry updating the same draft; unbuild with its reason and a
 * refusal shown as returned. axe on the dialogs. Rules on the real API:
 * backend/tests/test_inventory_assembly_build.py, test_inventory_assembly_unbuild.py.
 */
type Sent = { method: string; url: string; body: Record<string, unknown> | null };

async function mockBuilds(page: Page) {
  const sent: Sent[] = [];
  const builds: Record<string, unknown>[] = [];
  await mockItemBasics(page);
  await mockBoms(page, () => [V1_BODY]);
  await page.route(`${API}/boms/${V1}`, (r) => r.fulfill({ json: V1_BODY }));
  await page.route(`${API}/builds?*`, (r) =>
    r.fulfill({ json: { results: builds, counts: { draft: 0, posted: 0, reversed: 0 } } }),
  );
  await page.route(`${API}/batches/suggest?*`, (r) =>
    r.fulfill({
      json: {
        item: "c-stain",
        location: { id: "main", code: "MAIN", name: "Main Warehouse" },
        qty: "1.275",
        date: "2026-12-02",
        rows: [
          {
            batch: { id: "b1", number: "L-2311", mfg_date: null, expiry_date: "2027-06-20" },
            available: "96",
            take: "1.275",
            expiry_state: "ok",
          },
        ],
        expired: [],
        shortfall: "0",
        expired_policy: "warn",
      },
    }),
  );
  const record = (r: Parameters<Parameters<Page["route"]>[1]>[0]) => {
    const request = r.request();
    sent.push({
      method: request.method(),
      url: new URL(request.url()).pathname,
      body: request.postData() ? (request.postDataJSON() as Record<string, unknown>) : null,
    });
  };
  return { sent, builds, record };
}

test("build 5 sets: limiting component, back-order, batch picker, labour, preview, posted; unbuild", async ({
  page,
}) => {
  const { sent, builds, record } = await mockBuilds(page);
  await page.route(`${API}/builds`, (r) => {
    record(r);
    return r.fulfill({ status: 201, json: buildBody("5", "draft") });
  });
  await page.route(`${API}/builds/build-1/post`, (r) => {
    record(r);
    const posted = buildBody("5", "posted");
    builds.splice(0, builds.length, posted);
    return r.fulfill({ json: posted });
  });
  let unbuildCalls = 0;
  await page.route(`${API}/builds/build-1/unbuild`, (r) => {
    record(r);
    unbuildCalls += 1;
    if (unbuildCalls === 1)
      return r.fulfill({
        status: 409,
        json: {
          code: "inventory.insufficient",
          detail: "Not enough SET-5 Oak dining set at Main Warehouse: 3 on hand, 5 needed.",
        },
      });
    const reversed = buildBody("5", "reversed", {
      reversal_reason: "Built with the wrong table finish",
      reversal_date: "2026-12-02",
    });
    builds.splice(0, builds.length, reversed);
    return r.fulfill({ json: reversed });
  });

  await page.goto(`/o/${ORG}/inventory/items/${ITEM}/bom`);
  await expect(page.locator("[data-builds]")).toContainText("No builds yet.");
  await page.getByRole("button", { name: "Build…" }).click();
  const dialog = page.getByRole("dialog", { name: "Build SET-5 Oak dining set" });
  await expect(dialog.locator("[data-build-assembly]")).toHaveText("SET-5 Oak dining set · BOM v1");
  await dialog.getByLabel("Quantity").fill("5");
  await expect(dialog.locator("[data-max-buildable]")).toHaveAttribute(
    "data-max-buildable",
    "enough",
  );
  await expect(dialog.locator("[data-max-title]")).toHaveText(
    "Can build up to 6 at Main Warehouse",
  );
  const table = dialog.getByRole("table", { name: "Components needed" });
  await expect(table.locator("tbody tr")).toHaveCount(4);
  const chair = table.locator("[data-build-line='CH-100']");
  await expect(chair).toHaveAttribute("data-limiting", "");
  await expect(chair).toContainText("Limiting");
  await expect(chair.locator("[data-needed]")).toHaveText("20");
  await expect(chair.locator("[data-on-hand]")).toHaveText("26");
  await expect(chair.locator("[data-status]")).toHaveText("OK");
  const kit = table.locator("[data-build-line='HW-12']");
  await expect(kit.locator("[data-needed]")).toHaveText("5.25");
  await expect(kit.locator("[data-status]")).toHaveAttribute("data-status", "backorder");
  await expect(kit.locator("[data-status]")).toHaveText("Back-order 2.25");

  // The batch-tracked stain: picker (H-06-T11), first-expiry-first-out suggestion.
  const stain = table.locator("[data-build-line='PT-500']");
  await expect(stain.locator("[data-tracking-cell]")).toHaveText("Pick batches (0 of 1.275)");
  await stain.locator("[data-tracking-cell]").click();
  const picker = page.getByRole("dialog", { name: "Batches — PT-500 Wood stain" });
  await picker.getByRole("button", { name: "Suggest (first expiry first)" }).click();
  await expect(picker.locator("[data-batch-count]")).toHaveText("1.275 of 1.275");
  await picker.getByRole("button", { name: "Done" }).click();
  await expect(stain.locator("[data-tracking-cell]")).toHaveText("1 batch");
  // Untracked components have no picker.
  await expect(chair.locator("[data-tracking-cell]")).toHaveCount(0);

  // Labour: the bill's 25.00 per set × 5, credited to 5160; the preview.
  await expect(dialog.getByLabel("Labour / overhead (optional)")).toHaveValue("125.00");
  const preview = dialog.locator("[data-build-preview]");
  await expect(preview.locator("[data-preview=components]")).toHaveText("2251.56");
  await expect(preview.locator("[data-preview=labour]")).toHaveText("125.00");
  await expect(preview.locator("[data-preview=total]")).toHaveText("2376.56");
  await expect(preview).toContainText("Finished goods (5 × 475.312)");
  await expectAccessible(page);

  await dialog.getByRole("button", { name: "Build 5" }).click();
  await expect(page.locator("[data-bom-notice]")).toHaveText(
    "Built BLD-0001: 5 × SET-5 Oak dining set at 475.312 each.",
  );
  await expect(dialog).toBeHidden();
  const created = sent.find((s) => s.url.endsWith("/builds"))!;
  expect(created.body).toMatchObject({
    item: ITEM,
    quantity: "5",
    location: "main",
    labour_amount: "125.00",
    absorption_account: ACCOUNT.id,
    tracking: null,
    lines: [{ component: "c-stain", tracking: { batches: [{ number: "L-2311", qty: "1.275" }] } }],
  });
  expect(sent.map((s) => `${s.method} ${s.url.split("/inventory/")[1]}`)).toEqual([
    "POST builds",
    "POST builds/build-1/post",
  ]);

  // Unbuild: reason required; a refusal (the sets were sold) is shown; then it goes through.
  const row = page.locator("[data-build='BLD-0001']");
  await expect(row.locator("[data-build-status]")).toHaveText("Posted");
  await row.getByRole("button", { name: "Unbuild…" }).click();
  const unbuild = page.getByRole("dialog", { name: "Unbuild BLD-0001" });
  await expect(unbuild.getByLabel("Date")).toHaveValue("2026-12-02");
  await unbuild.getByRole("button", { name: "Unbuild", exact: true }).click();
  await expect(unbuild.locator("[data-unbuild-error]")).toHaveText(
    "Give the reason for the unbuild.",
  );
  await unbuild.getByLabel("Reason").fill("Built with the wrong table finish");
  await unbuild.getByRole("button", { name: "Unbuild", exact: true }).click();
  await expect(unbuild.locator("[data-unbuild-error]")).toHaveText(
    "Not enough SET-5 Oak dining set at Main Warehouse: 3 on hand, 5 needed.",
  );
  await expectAccessible(page);
  await unbuild.getByRole("button", { name: "Unbuild", exact: true }).click();
  await expect(page.locator("[data-bom-notice]")).toHaveText(
    "BLD-0001 unbuilt: the components are back at Main Warehouse.",
  );
  await expect(row.locator("[data-build-status]")).toHaveText("Unbuilt");
  await expect(row).toContainText("Unbuilt on 2026-12-02: Built with the wrong table finish");
  expect(sent.at(-1)!.body).toEqual({
    reason: "Built with the wrong table finish",
    date: "2026-12-02",
  });
});

test("build 10: amber indicator, short component refused with the shortages, retry updates the draft", async ({
  page,
}) => {
  const { sent, record } = await mockBuilds(page);
  await page.route(`${API}/builds`, (r) => {
    record(r);
    return r.fulfill({ status: 201, json: buildBody("10", "draft") });
  });
  await page.route(`${API}/builds/build-1`, (r) => {
    record(r);
    return r.fulfill({ json: buildBody("6", "draft", { version: 2 }) });
  });
  let posts = 0;
  await page.route(`${API}/builds/build-1/post`, (r) => {
    record(r);
    posts += 1;
    if (posts === 1)
      return r.fulfill({
        status: 409,
        json: {
          code: "inventory.build.insufficient",
          detail: "Not enough stock at Main Warehouse to build 10 × SET-5 Oak dining set.",
          shortages: [
            {
              component: { id: "c-table", code: "TB-200", name: "Oak table" },
              on_hand: "9",
              needed: "10",
            },
            {
              component: { id: "c-chair", code: "CH-100", name: "Oak dining chair" },
              on_hand: "26",
              needed: "40",
            },
          ],
        },
      });
    return r.fulfill({ json: buildBody("6", "posted") });
  });

  await page.goto(`/o/${ORG}/inventory/items/${ITEM}/bom`);
  await page.getByRole("button", { name: "Build…" }).click();
  const dialog = page.getByRole("dialog", { name: "Build SET-5 Oak dining set" });
  await dialog.getByLabel("Quantity").fill("10");
  await expect(dialog.locator("[data-max-buildable]")).toHaveAttribute(
    "data-max-buildable",
    "fewer",
  );
  const table = dialog.getByRole("table", { name: "Components needed" });
  await expect(table.locator("[data-build-line='TB-200'] [data-status]")).toHaveText("Short 1");
  await expect(table.locator("[data-build-line='CH-100'] [data-status]")).toHaveText("Short 14");
  await expect(dialog.getByLabel("Labour / overhead (optional)")).toHaveValue("250.00");

  await dialog.getByRole("button", { name: "Build 10" }).click();
  const refusal = dialog.locator("[data-build-shortages]");
  await expect(refusal).toContainText("Not enough stock to build");
  await expect(refusal.locator("li")).toHaveText([
    "TB-200 Oak table: 9 on hand, 10 needed",
    "CH-100 Oak dining chair: 26 on hand, 40 needed",
  ]);
  await expectAccessible(page);

  // Six can be built: the same draft is updated (with its version), then posted.
  await dialog.getByLabel("Quantity").fill("6");
  await expect(dialog.locator("[data-max-buildable]")).toHaveAttribute(
    "data-max-buildable",
    "enough",
  );
  await dialog.getByRole("button", { name: "Build 6" }).click();
  await expect(dialog).toBeHidden();
  expect(sent.map((s) => `${s.method} ${s.url.split("/inventory/")[1]}`)).toEqual([
    "POST builds",
    "POST builds/build-1/post",
    "PATCH builds/build-1",
    "POST builds/build-1/post",
  ]);
  expect(sent[2]!.body).toMatchObject({ quantity: "6", version: 1, labour_amount: "150.00" });
});
