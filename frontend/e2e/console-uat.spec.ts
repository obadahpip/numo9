import { expect, test } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * T-02-T04 — UAT sign-off sheet (`/console/uat`), Flow C: one row in under a minute — open the
 * row, add evidence, Pass. Fixtures in the API's shape (backend/numo9/uat/api.py; the row rules
 * are tested in backend/tests/test_uat_api.py).
 */
const ROW = {
  id: "row-1",
  ref: "D-03b-AC1",
  component: "D",
  deliverable: "D-03b",
  kind: "criterion",
  criterion_source: "plan",
  criterion: "editing invoice 101 (CAD 1,130.00) to CAD 1,017.00 produces 101-1",
  script_ref: "uat/component-d.md#d-03b-invoice-revisions",
  steps: "1. Open invoice 101\n2. Edit the line to 900.00",
  test_data: "Invoice 101",
  expected: "Invoice 101-1 saved",
  gap_refs: "",
  deep_link: "",
  status: "not_started",
  blocked_reason: "",
  tester: null as null | { id: string; name: string },
  tested_at: null as null | string,
  defect_url: "",
  notes: "",
  evidence: [] as unknown[],
};

const run = (rows: unknown[], passed = 0) => ({
  id: "run-1",
  name: "Phase 5 UAT",
  phase: 5,
  environment: "staging",
  environment_url: "",
  status: "open",
  delivered_at: null,
  deemed_acceptance_on: null,
  signed_by: null,
  signed_name: "",
  signed_at: null,
  minor_defects: "",
  progress: { total: 1, not_started: 1 - passed, passed, failed: 0, blocked: 0 },
  components: [
    { component: "D", total: 1, not_started: 1 - passed, passed, failed: 0, blocked: 0 },
  ],
  rows,
  can_sign: false,
});

test("Flow C: open a row, paste evidence, pass it in under a minute", async ({ page }) => {
  await mockCsrf(page);
  let row = { ...ROW };
  await page.route("**/api/v1/platform/me", (r) =>
    r.fulfill({ json: { id: "u1", name: "Rana", email: "r@x.ca", permissions: ["uat.test"] } }),
  );
  await page.route("**/api/v1/platform/uat/runs", (r) => r.fulfill({ json: { runs: [run([])] } }));
  await page.route("**/api/v1/platform/uat/runs/run-1*", (r) =>
    r.fulfill({ json: run([row], row.status === "passed" ? 1 : 0) }),
  );
  await page.route("**/api/v1/platform/uat/rows/row-1/evidence", (r) => {
    const evidence = { id: "ev-1", kind: "text", text: jsonBody(r).text, filename: "", url: "" };
    row = { ...row, evidence: [evidence] };
    return r.fulfill({ status: 201, json: evidence });
  });
  await page.route("**/api/v1/platform/uat/rows/row-1", (r) => {
    row = {
      ...row,
      status: String(jsonBody(r).status),
      tester: { id: "u1", name: "Rana" },
      tested_at: "2026-12-07T15:00:00Z",
    };
    return r.fulfill({ json: row });
  });

  const started = Date.now();
  await page.goto("/console/uat");
  await page.getByRole("button", { name: "Open D-03b-AC1" }).click();
  await page.getByLabel("Paste a screenshot or text").fill("AR −113.00 on the aging");
  await page.getByRole("button", { name: "Add text" }).click();
  await page.getByRole("button", { name: "Pass" }).click();
  await expect(page.getByText(/Passed by Rana/)).toBeVisible();
  expect(Date.now() - started).toBeLessThan(60_000);
  await expect(page.getByRole("img", { name: "D: 1 of 1 passed" })).toBeVisible();
  await expectAccessible(page);
});
