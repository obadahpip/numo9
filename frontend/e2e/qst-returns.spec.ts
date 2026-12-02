import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * G-04-T08 — the QST return on the shared return screens: the QST returns list (a monthly QST
 * registration of a Quebec registrant) prepares the June return on the QST route and opens the
 * shared worksheet with the FPZ-500 lines; a line click lists its documents in the drawer; the
 * ready-to-file checklist lists the blockers. G-04-T09 — the combined view shows the GST/HST
 * and QST registrations side by side, each with its own frequency. Server side:
 * backend/tests/test_tax_qst_returns_api.py, test_tax_returns_combined.py.
 */
const ORG = "acme";
const RT = "11111111-1111-4111-8111-111111111111";
const QST = "55555555-5555-4555-8555-555555555555";
const PERIOD = "66666666-6666-4666-8666-666666666666";
const ID = "77777777-7777-4777-8777-777777777777";

const LINES: [string, string, string, string][] = [
  ["101", "Total supplies", "1200.00", "d"],
  ["203", "QST collected or collectible", "99.75", "d"],
  ["204", "Adjustments to be added to the net QST", "0.00", "de"],
  ["205", "Total QST and adjustments", "99.75", "t"],
  ["206", "Input tax refunds (ITRs)", "44.89", "d"],
  ["207", "Adjustments to be deducted", "0.00", "de"],
  ["208", "Total ITRs and adjustments", "44.89", "t"],
  ["209", "Net QST", "54.86", "t"],
  ["210", "Instalments", "0.00", "e"],
  ["211", "Rebates", "0.00", "e"],
  ["212", "Total other credits", "0.00", "t"],
  ["213", "Balance (line 209 minus line 212)", "54.86", "t"],
  ["214", "Refund claimed", "0.00", ""],
  ["215", "Payment", "54.86", ""],
];

function period(status = "open") {
  return {
    id: PERIOD,
    start: "2026-06-01",
    end: "2026-06-30",
    kind: "regular",
    frequency: "monthly",
    sequence_no: 6,
    due_date: "2026-07-31",
    payment_due_date: "2026-07-31",
    status,
    note: "",
  };
}

function qstReturn() {
  return {
    id: ID,
    registration: QST,
    registration_type: "qst",
    form: { code: "FPZ-500", edition: "FPZ-500-V", authority: "RQ", title: "", confirmed: false },
    period: { ...period(), label: "2026-06-01 – 2026-06-30", locked: false },
    version: 1,
    status: "draft",
    method: "regular",
    is_current: true,
    lines: LINES.map(([line, label, amount, flags]) => ({
      line,
      label,
      amount,
      drill: flags.includes("d"),
      entry: flags.includes("e"),
      total: flags.includes("t"),
    })),
    entries: {},
    prepared_by: { id: "u1", name: "Dana Lee" },
    prepared_at: "2026-07-02T10:00:00Z",
    reviewed_by: null,
    filed_by: null,
    filed_on: null,
    confirmation_no: "",
    amend_reason: "",
    versions: [{ id: ID, version: 1, status: "draft", current: true }],
    changed: [],
  };
}

async function mockQst(page: Page) {
  const state = { current: null as Record<string, unknown> | null, posts: [] as unknown[] };
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/tax/registrations`, (r) =>
    r.fulfill({
      json: {
        results: [
          { id: RT, type: "rt", number: "123456782RT0001", display_number: "123456782 RT 0001" },
          {
            id: QST,
            type: "qst",
            number: "1234567890TQ0001",
            display_number: "1234567890 TQ 0001",
          },
        ],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/tax/registrations/${QST}/periods`, (r) =>
    r.fulfill({ json: { today: "2026-07-02", results: [period()] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/tax/returns**`, (r) => {
    const url = new URL(r.request().url());
    const path = url.pathname.replace(`/api/v1/o/${ORG}/tax/returns`, "");
    if (r.request().method() === "POST") {
      state.posts.push({ path, body: jsonBody(r) });
      state.current = qstReturn();
      return r.fulfill({ status: path === "/qst" ? 201 : 200, json: state.current });
    }
    if (path === "/combined") {
      const months = Array.from({ length: 12 }, (_, i) => {
        const m = String(i + 1).padStart(2, "0");
        const end = new Date(Date.UTC(2026, i + 1, 0)).toISOString().slice(0, 10);
        return {
          ...period(),
          id: `q-${m}`,
          start: `2026-${m}-01`,
          end,
          label: "",
          locked: false,
          return: null,
        };
      });
      const quarters = ["01", "04", "07", "10"].map((m, i) => ({
        ...period(),
        id: `g-${m}`,
        start: `2026-${m}-01`,
        end: ["2026-03-31", "2026-06-30", "2026-09-30", "2026-12-31"][i],
        frequency: "quarterly",
        label: "",
        locked: false,
        return: null,
      }));
      return r.fulfill({
        json: {
          year: 2026,
          registrations: [
            {
              id: RT,
              type: "rt",
              number: "123456782RT0001",
              frequency: "quarterly",
              periods: quarters,
            },
            {
              id: QST,
              type: "qst",
              number: "1234567890TQ0001",
              frequency: "monthly",
              periods: months,
            },
          ],
        },
      });
    }
    if (path.endsWith("/checklist")) {
      return r.fulfill({
        json: {
          ready: false,
          difference: "0.00",
          items: [
            {
              code: "draft_bills",
              severity: "blocker",
              ok: false,
              count: 1,
              label: "Draft or unapproved bills dated in the period",
              url: `/o/${ORG}/purchases/bills?status=draft`,
            },
          ],
        },
      });
    }
    if (path.endsWith("/drill")) {
      return r.fulfill({
        json: {
          line: url.searchParams.get("line"),
          documents: [
            {
              entry: "e1",
              number: "INV-0001",
              contact: "Épicerie Beaubien",
              date: "2026-06-10",
              url: `/o/${ORG}/sales/invoices/i-1`,
              amount: "99.75",
            },
          ],
        },
      });
    }
    if (path === "/qst" || path === "")
      return r.fulfill({
        json: { registrations: [], returns: state.current ? [state.current] : [] },
      });
    return r.fulfill({ json: state.current });
  });
  return state;
}

test.use({ viewport: { width: 1440, height: 900 } });

test("prepare a QST return and drill a line to its documents", async ({ page }) => {
  const state = await mockQst(page);
  await page.goto(`/o/${ORG}/tax/returns/qst`);
  await expect(page.getByRole("heading", { name: "QST returns" })).toBeVisible();
  const row = page.locator('tr[data-period="2026-06-01"]');
  await expect(row).toContainText("Not started");
  await expectAccessible(page);
  await row.getByRole("button", { name: "Prepare return" }).click();
  await expect(page).toHaveURL(new RegExp(`/o/${ORG}/tax/returns/${ID}$`));
  expect(state.posts[0]).toEqual({ path: "/qst", body: { period: PERIOD } });

  const worksheet = page.getByTestId("return-worksheet");
  await expect(page.getByRole("heading", { level: 1, name: /^QST return/ })).toBeVisible();
  await expect(worksheet.locator('tr[data-line="209"]')).toContainText("Net QST");
  await expect(worksheet.locator('tr[data-line="209"]')).toContainText("$54.86");
  await expect(page.getByRole("textbox", { name: "Amount for line 210" })).toBeVisible();
  const checklist = page.getByTestId("return-checklist");
  await expect(checklist).toContainText("Draft or unapproved bills dated in the period: 1");

  await page.getByRole("button", { name: "Show the documents behind line 203" }).click();
  const drawer = page.getByRole("dialog", { name: "Line 203: QST collected or collectible" });
  await expect(drawer.getByRole("link", { name: "INV-0001" })).toHaveAttribute(
    "href",
    `/o/${ORG}/sales/invoices/i-1`,
  );
  await expectAccessible(page);
});

test("the combined view shows GST/HST and QST with their own frequencies", async ({ page }) => {
  await mockQst(page);
  await page.goto(`/o/${ORG}/tax/returns/qst`);
  await page.getByTestId("returns-combined").click();
  await expect(page).toHaveURL(new RegExp(`/o/${ORG}/tax/returns/combined$`));
  const gst = page.getByRole("region", { name: "GST/HST · quarterly" });
  const qst = page.getByRole("region", { name: "QST · monthly" });
  await expect(gst.locator("tbody tr")).toHaveCount(4);
  await expect(qst.locator("tbody tr")).toHaveCount(12);
  await expectAccessible(page);
});
