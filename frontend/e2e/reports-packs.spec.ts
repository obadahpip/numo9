import { expect, test, type Page } from "@playwright/test";

import { PACK, PACK_ID, PALETTE, RUN } from "../src/reports/packs/fixtures";
import { mockCsrf } from "./auth-helpers";

/**
 * K-06-T09 — the pack builder (`/o/acme/reports/packs/:pack`): the order set in the builder (↑ /
 * ↓ and Alt+arrows) is the order saved, i.e. the order of the PDF (the generator renders the
 * sections in the saved order — backend/tests/test_packs_generator.py); thumbnails follow it.
 * Server answers are mocked. Not executed locally; CI runs Playwright.
 */
test.use({ viewport: { width: 1440, height: 900 } });

async function serve(page: Page) {
  await mockCsrf(page);
  const saved: { sections: { id: string }[] }[] = [];
  await page.route("**/api/v1/o/acme/reports/packs/sections", (r) => r.fulfill({ json: PALETTE }));
  await page.route(`**/api/v1/o/acme/reports/packs/${PACK_ID}/runs`, (r) =>
    r.fulfill({ json: { results: [RUN] } }),
  );
  await page.route(`**/api/v1/o/acme/reports/packs/${PACK_ID}`, (r) => {
    if (r.request().method() === "PUT") {
      const body = r.request().postDataJSON() as { sections: { id: string }[] };
      saved.push(body);
      return r.fulfill({ json: { ...PACK, sections: body.sections } });
    }
    return r.fulfill({ json: PACK });
  });
  return saved;
}

test("order in the builder is the order saved (and printed)", async ({ page }) => {
  const saved = await serve(page);
  await page.goto(`/o/acme/reports/packs/${PACK_ID}`);
  await expect(page.getByText("1. Profit and loss")).toBeVisible();
  await page.getByRole("button", { name: "Move Results up" }).click();
  await page.locator('[data-position="1"]').focus();
  await page.keyboard.press("Alt+ArrowDown");
  await expect(page.getByText("1. Results")).toBeVisible();
  await expect(page.locator("[data-thumbnails] li").nth(2)).toHaveAttribute(
    "aria-label",
    "Page 3: Results",
  );
  await page.getByRole("button", { name: "Save pack" }).click();
  await expect.poll(() => saved.length).toBe(1);
  expect(saved[0]!.sections.map((s) => s.id)).toEqual(["s3", "s1", "s2"]);
});
