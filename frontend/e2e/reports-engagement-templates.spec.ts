import { expect, test, type Page } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";

/**
 * K-06-T10 — engagement templates are editable per practice: Numo9's wording opens read-only
 * with its review status; "Edit as a practice version" creates the practice's draft, whose text
 * shows chips (never `{{ … }}`); Insert adds a chip and Save sends the stored text. Mocked
 * server; not executed locally (CI runs Playwright). Server side: backend/tests/test_packs_api.py.
 */
test.use({ viewport: { width: 1440, height: 900 } });

const BODY = "## Compilation engagement report\n\nTo the management of {{ legal_name }}";
const NUMO9 = {
  id: "numo9-1",
  type: "compilation",
  type_label: "Compilation engagement report (CSRS 4200)",
  scope: "numo9",
  practice: null,
  language: "en-ca",
  version: 1,
  label: "Numo9 v1",
  name: "Compilation engagement report (CSRS 4200)",
  body: BODY,
  status: "published",
  review_status: "pending_client_review",
  based_on: null,
  in_use: true,
  placeholders: { used: ["legal_name"], unknown: [] },
  published_at: null,
  updated_at: null,
};
const DRAFT = {
  ...NUMO9,
  id: "draft-1",
  scope: "practice",
  practice: { id: "p1", name: "North Star CPA" },
  status: "draft",
  review_status: "",
  in_use: false,
};

async function serve(page: Page) {
  await mockCsrf(page);
  const state = { list: [NUMO9] as object[], saved: [] as { body: string }[] };
  await page.route("**/api/v1/o/acme/reports/engagement-templates/placeholders", (r) =>
    r.fulfill({
      json: {
        placeholders: [
          { name: "legal_name", label: "Legal name", value: "Refined Interiors Inc." },
          { name: "report_date", label: "Report date", value: "5 December 2026" },
        ],
      },
    }),
  );
  await page.route("**/api/v1/o/acme/reports/engagement-templates/draft-1", (r) => {
    const body = r.request().postDataJSON() as { body: string };
    state.saved.push(body);
    return r.fulfill({ json: { ...DRAFT, body: body.body } });
  });
  await page.route("**/api/v1/o/acme/reports/engagement-templates", (r) => {
    if (r.request().method() === "POST") {
      state.list = [NUMO9, DRAFT];
      return r.fulfill({ status: 201, json: DRAFT });
    }
    return r.fulfill({ json: { results: state.list } });
  });
  return state;
}

test("a practice edits its own version with chips", async ({ page }) => {
  const state = await serve(page);
  await page.goto("/o/acme/reports/engagement-templates");
  const text = page.getByRole("textbox", { name: "Text" });
  await expect(text).toContainText("To the management of Legal name");
  await expect(text).not.toContainText("{{");
  await expect(page.getByText("Numo9 wording · pending client review")).toBeVisible();
  await page.getByRole("button", { name: "Edit as a practice version" }).click();
  await expect(page.getByRole("button", { name: "Insert Report date" })).toBeEnabled();
  await page.getByRole("button", { name: "Insert Report date" }).click();
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect.poll(() => state.saved.length).toBe(1);
  expect(state.saved[0]!.body).toBe(`${BODY} {{ report_date }}`);
});
