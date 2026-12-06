import { expect, test } from "@playwright/test";

import { CLAIM_ID, categoriesFixture, claimFixture } from "../src/purchases/expenses/fixtures";
import { me, ORG } from "../src/selfservice/fixtures";
import { expectAccessible } from "./auth-helpers";
import { entitlements, mockEntitlements } from "./entitlements-fixtures";

/**
 * M-06-T10 acceptance (mocked APIs): on a phone an employee snaps a receipt, the photo is
 * uploaded (A-06 presigned flow), the claim is submitted with the receipt on its line and the
 * employee lands back on their claims.
 */
test("employee submits a claim with a receipt photo from self-service (360 px)", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await mockEntitlements(page, ORG, entitlements());
  let created: Record<string, unknown> | null = null;
  let submitted = false;
  await page.route(`**/api/v1/o/${ORG}/me`, (route) => route.fulfill({ json: me() }));
  await page.route(`**/api/v1/o/${ORG}/me/claims`, (route) =>
    route.fulfill({ json: { counts: {}, results: [] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/expense-claims/categories`, (route) =>
    route.fulfill({ json: categoriesFixture() }),
  );
  await page.route(`**/api/v1/o/${ORG}/expense-claims/receipts`, (route) =>
    route.fulfill({
      status: 201,
      json: {
        document: { id: "doc-1", name: "receipt.jpg" },
        upload: { url: "https://bucket.example/", fields: { key: "k" } },
      },
    }),
  );
  await page.route("https://bucket.example/**", (route) => route.fulfill({ status: 204 }));
  await page.route(`**/api/v1/o/${ORG}/expense-claims/receipts/doc-1/finalize`, (route) =>
    route.fulfill({ json: { id: "doc-1", name: "receipt.jpg" } }),
  );
  await page.route(`**/api/v1/o/${ORG}/expense-claims`, (route) => {
    created = route.request().postDataJSON() as Record<string, unknown>;
    return route.fulfill({ status: 201, json: claimFixture({ status: "draft", number: "" }) });
  });
  await page.route(`**/api/v1/o/${ORG}/expense-claims/${CLAIM_ID}/submit`, (route) => {
    submitted = true;
    return route.fulfill({ json: claimFixture() });
  });
  await page.goto(`/o/${ORG}/me/claims`);
  await page.getByRole("link", { name: /Snap a receipt/ }).click();
  await page.getByLabel("What is this claim for?").fill("Client visit");
  await page.getByLabel("Merchant").fill("Bistro 21");
  await page.getByLabel("Amount paid (tax included)").fill("56.50");
  await page.getByRole("button", { name: "Meals and entertainment" }).click();
  await page.getByLabel("Take a photo or choose a file").setInputFiles({
    name: "receipt.jpg",
    mimeType: "image/jpeg",
    buffer: Buffer.from("jpeg"),
  });
  await expect(page.getByText("receipt.jpg")).toBeVisible();
  await page.getByRole("button", { name: "Submit for approval" }).click();
  await expect(page).toHaveURL(new RegExp(`/o/${ORG}/me/claims$`));
  expect(submitted).toBe(true);
  expect(created).toMatchObject({ lines: [{ receipt: "doc-1" }] });
  await expectAccessible(page);
});
