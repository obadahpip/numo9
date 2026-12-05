import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * H-11-T06 — Formula Registry admin on a mocked API: create a draft of the client's EOQ formula
 * (inputs schema editor, Check on the samples), test it in the console, and approve a draft
 * written by someone else; axe on the page and the editor.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}/formulas`;
const INPUTS = [
  { name: "D", label: "Annual demand", unit: "units/year", min: "0", max: null, exclusive_min: false, sample: "1200" },
  { name: "S", label: "Ordering cost", unit: "CAD/order", min: "0", max: null, exclusive_min: false, sample: "50" },
  { name: "H", label: "Holding cost", unit: "CAD/unit/year", min: "0", max: null, exclusive_min: true, sample: "2" },
]; // prettier-ignore
const BASE = {
  key: "inventory.eoq", name: "Client EOQ", description: "", expression: "sqrt(2*D*S/H)",
  inputs: INPUTS, output_unit: "units/order", scope: "organisation", owner: "Acme",
  effective_from: "2026-12-05", source_note: "Client EOQ memo", is_default: false,
  approved_by: null, approved_at: null, retired_at: null, created_at: "2026-12-05T10:00:00Z",
  in_use: false, can_edit: true,
}; // prettier-ignore
const DEFAULT = {
  ...BASE, id: "f1", version: 1, name: "Economic order quantity (Wilson)", status: "approved",
  scope: "platform", owner: null, effective_from: "2000-01-01", is_default: true,
  source_note: "Numo9 default — replace with client formula", author: null,
  approved_at: "2026-11-12T10:00:00Z", in_use: true, can_edit: false, can_approve: true,
}; // prettier-ignore

async function mockPage(page: Page) {
  await mockCsrf(page);
  let draft: Record<string, unknown> | null = null;
  const sent: { url: string; body: Record<string, unknown> }[] = [];
  await page.route(`${API}**`, (route) => {
    const url = route.request().url();
    const method = route.request().method();
    const body = method === "GET" ? {} : jsonBody(route);
    if (method !== "GET") sent.push({ url, body });
    if (url.endsWith("/formulas/check"))
      return route.fulfill({
        json: { variables: ["D", "S", "H"], unused: [], sample_result: "244.9489742783178" },
      });
    if (url.endsWith("/test"))
      return route.fulfill({
        json: { value: "244.9489742783178", output_unit: "units/order", inputs: body.inputs },
      });
    if (url.endsWith("/formulas") && method === "POST") {
      // Written by Sam (another person): Dana may approve it.
      draft = { ...BASE, ...body, id: "f2", version: 1, status: "draft", author: "Sam Roy",
        can_approve: true }; // prettier-ignore
      return route.fulfill({ status: 201, json: draft });
    }
    if (url.endsWith("/f2/approve")) {
      draft = { ...draft, status: "approved", approved_by: "Dana Lee",
        approved_at: "2026-12-05T11:00:00Z", in_use: true, can_approve: false }; // prettier-ignore
      return route.fulfill({ json: draft });
    }
    if (url.endsWith("/f2"))
      return route.fulfill({ json: { ...draft, history: [draft, DEFAULT] } });
    if (url.endsWith("/f1")) return route.fulfill({ json: { ...DEFAULT, history: [DEFAULT] } });
    return route.fulfill({ json: { results: draft ? [DEFAULT, draft] : [DEFAULT] } });
  });
  return sent;
}

test("formula registry: create, test, approve", async ({ page }) => {
  const sent = await mockPage(page);
  await page.goto(`/o/${ORG}/settings/formulas`);
  await expect(page.getByRole("heading", { name: "Formula Registry", level: 1 })).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("button", { name: "New formula" }).click();
  const editor = page.getByRole("dialog", { name: "New formula" });
  await editor.getByLabel("Key").fill("inventory.eoq");
  await editor.getByLabel("Name", { exact: true }).fill("Client EOQ");
  await editor.getByRole("textbox", { name: /^Formula/ }).fill("sqrt(2*D*S/H)");
  await expect(editor.getByText("Not declared as inputs: D, S, H")).toBeVisible();
  for (const [n, row] of INPUTS.entries()) {
    if (n > 0) await editor.getByRole("button", { name: "Add input" }).click();
    await editor.getByLabel(`Name of input ${n + 1}`).fill(row.name);
    await editor.getByLabel(`Unit of input ${n + 1}`).fill(row.unit);
    await editor.getByLabel(`Sample of input ${n + 1}`).fill(row.sample);
  }
  await editor.getByLabel("Above min of input 3").click();
  await editor.getByRole("button", { name: "Verify" }).click();
  await expect(editor.getByRole("status")).toContainText("244.9489742783178");
  await expectAccessible(page);
  await editor.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByText("Draft saved.")).toBeVisible();

  const detail = page.getByRole("article", { name: "inventory.eoq v1" });
  const console = detail.getByRole("region", { name: "Test console" });
  await console.getByRole("button", { name: "Run test" }).click();
  await expect(console.getByRole("status")).toHaveText("Result: 244.9489742783178 units/order");

  await detail.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("inventory.eoq v1 approved.")).toBeVisible();
  await expect(detail.getByText(/Approved by Dana Lee/)).toBeVisible();
  expect(sent.map((s) => s.url.split("/formulas")[1])).toEqual([
    "/check",
    "",
    "/f2/test",
    "/f2/approve",
  ]);
});
