import { expect, test } from "@playwright/test";

import { DEPARTMENTS, ORG, POSITIONS } from "../src/people/fixtures";
import type { Department } from "../src/people/structureApi";
import { expectAccessible } from "./auth-helpers";
import { mockWorkers } from "./people-helpers";

/**
 * M-02-T09 acceptance (mocked structure API keeping the tree in memory): a drag-and-drop move
 * persists (PATCH parent, the tree shows it after reload) and Undo reverts it.
 */
test("department tree: drag move persists; undo reverts", async ({ page }) => {
  await mockWorkers(page);
  let rows: Department[] = DEPARTMENTS.map((d) => ({ ...d }));
  await page.route(`**/api/v1/o/${ORG}/people/positions*`, (route) =>
    route.fulfill({ json: { results: POSITIONS } }),
  );
  await page.route(`**/api/v1/o/${ORG}/people/departments**`, (route) => {
    const request = route.request();
    if (request.method() === "PATCH") {
      const id = request.url().split("/").pop() ?? "";
      const { parent } = request.postDataJSON() as { parent: string | null };
      const before = rows.find((d) => d.id === id)?.parent ?? null;
      rows = rows.map((d) => (d.id === id ? { ...d, parent } : d));
      return route.fulfill({ json: { ...rows.find((d) => d.id === id), previous_parent: before } });
    }
    return route.fulfill({ json: { results: rows } });
  });
  await page.goto(`/o/${ORG}/people/departments`);
  const finance = page.locator('[data-department="FIN"]');
  const operations = page.locator('[data-department="OPS"]');
  await finance.getByRole("button", { name: "Move Finance" }).dragTo(operations);
  await expect(page.getByText("Finance moved under Operations.")).toBeVisible();
  await expect(finance).toHaveAttribute("aria-level", "2");
  await page.reload();
  await expect(page.locator('[data-department="FIN"]')).toHaveAttribute("aria-level", "2");
  await page.getByLabel("Move Finance to…").selectOption({ label: "Top level" });
  await expect(page.getByText("Finance moved to the top level.")).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.locator('[data-department="FIN"]')).toHaveAttribute("aria-level", "2");
  await expectAccessible(page);
});
