import { expect, test, type Page } from "@playwright/test";

import { auditEvent } from "./audit-fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";
import catalogue from "./fixtures/permission-catalogue.json" with { type: "json" };
import real from "./fixtures/roles.json" with { type: "json" };

/**
 * A-04-T10 — record history drawer, the component every detail page puts next to its heading
 * (`src/audit/RecordHistory.tsx`). Acceptance: the drawer on detail pages — the role editor
 * (custom roles), the contact page (B-01, `contacts.Contact`) and the chart of accounts' account
 * drawer (C-01, `ledger.Account`). The history API is answered with fixtures in its real shape
 * (backend/tests/test_audit_api.py).
 */
const ORG = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";
const API = `**/api/v1/o/${ORG}`;
const BUYER_ID = "0b6d3c2e-1f2a-4b3c-8d4e-5f6a7b8c9d0e";
const BUYER = {
  id: BUYER_ID,
  key: "",
  name: "Buyer",
  scope: "organisation",
  is_system: false,
  description: "Site purchases",
  editable: true,
  assignable: true,
  permissions: ["organisation.profile.view"],
  holders: 0,
};
const viewer = { locale: "en-ca", time_format: "24h", time_zone: "America/Toronto" };
const record = { type: "rbac.Role", type_label: "Role", id: BUYER_ID, label: "Buyer" };

const renamed = auditEvent({
  id: "e1",
  at: "2026-11-10T21:05:00Z",
  action: "role.updated",
  action_label: "Role edited",
  record,
  changes: [{ field: "name", label: "Name", old: "Purchaser", new: "Buyer", masked: false }],
});
const created = auditEvent({
  id: "e2",
  at: "2026-06-01T13:00:00Z",
  action: "role.created",
  action_label: "Role created",
  record,
  changes: [{ field: "name", label: "Name", old: null, new: "Purchaser", masked: false }],
});

async function mockRole(page: Page, { history = true }: { history?: boolean } = {}) {
  await mockCsrf(page);
  await page.route("**/api/v1/permissions/catalogue", (r) => r.fulfill({ json: catalogue }));
  await page.route(`${API}/my-permissions`, (r) =>
    r.fulfill({ json: { permissions: real.ownerPermissions } }),
  );
  await page.route(`${API}/roles`, (r) => r.fulfill({ json: [...real.roles, BUYER] }));
  await page.route(`${API}/roles/${BUYER_ID}`, (r) => r.fulfill({ json: BUYER }));
  const asked: string[] = [];
  await page.route(`${API}/audit/records/**`, (r) => {
    const url = new URL(r.request().url());
    if (url.pathname.endsWith("/as-of")) {
      asked.push(url.pathname + url.search);
      const before = url.searchParams.get("at")! < "2026-06-01";
      return r.fulfill({
        json: {
          record,
          at: `${url.searchParams.get("at")}T23:59:59.999999-04:00`,
          exists: !before,
          deleted: false,
          complete: !before,
          events_applied: before ? 0 : 1,
          last_event: before ? null : created,
          state: before
            ? []
            : [
                { field: "name", label: "Name", value: "Purchaser", masked: false },
                {
                  field: "bank_account",
                  label: "Bank account",
                  value: { masked: true },
                  masked: true,
                },
              ],
          viewer,
        },
      });
    }
    asked.push(url.pathname + url.search);
    if (!history)
      return r.fulfill({ status: 404, json: { detail: "Not found.", code: "not_found" } });
    if (url.searchParams.get("cursor") === "older") {
      return r.fulfill({ json: { record, results: [created], next: null, viewer } });
    }
    return r.fulfill({ json: { record, results: [renamed], next: "older", viewer } });
  });
  return asked;
}

test("History on a detail page: the record's changes, newest first, older on demand", async ({
  page,
}) => {
  const asked = await mockRole(page);
  await page.goto(`/o/${ORG}/settings/users-roles/roles/${BUYER_ID}`);
  await page.getByRole("button", { name: "History" }).click();
  const drawer = page.getByRole("dialog", { name: "History of Buyer" });
  await expect(drawer).toBeVisible();
  expect(asked[0]).toBe(`/api/v1/o/${ORG}/audit/records/rbac.Role/${BUYER_ID}`);
  const timeline = drawer.getByRole("list", { name: "Changes, newest first" });
  await expect(timeline.getByRole("listitem")).toHaveCount(1);
  // 21:05 UTC = 16:05 in Toronto; the viewer prefers 24-hour time.
  await expect(timeline.getByText("10 Nov 2026, 16:05")).toBeVisible();
  await expect(timeline.getByText("Purchaser")).toBeVisible();
  await expectAccessible(page);

  await drawer.getByRole("button", { name: "Show older changes" }).click();
  await expect(timeline.getByRole("listitem")).toHaveCount(2);
  await expect(timeline.getByRole("listitem").nth(1)).toContainText("Role created");
  await expect(drawer.getByRole("button", { name: "Show older changes" })).toHaveCount(0);

  const link = drawer.getByRole("link", { name: "Open in the audit log" });
  const href = new URL((await link.getAttribute("href"))!, "http://x");
  expect(href.pathname).toBe(`/o/${ORG}/settings/audit-log`);
  expect(href.searchParams.get("object_type")).toBe("rbac.Role");
  expect(href.searchParams.get("object_id")).toBe(BUYER_ID);
});

test("a record without history says so", async ({ page }) => {
  await mockRole(page, { history: false });
  await page.goto(`/o/${ORG}/settings/users-roles/roles/${BUYER_ID}`);
  await page.getByRole("button", { name: "History" }).click();
  await expect(page.getByText("No changes recorded for this record yet.")).toBeVisible();
});

test("system roles have no History button (they are not an organisation's records)", async ({
  page,
}) => {
  await mockRole(page);
  const owner = real.roles.find((r) => r.key === "owner")!;
  await page.goto(`/o/${ORG}/settings/users-roles/roles/${owner.id}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("button", { name: "History" })).toHaveCount(0);
});

test("View as of a date: the record's fields as they were then (A-04-T11)", async ({ page }) => {
  const asked = await mockRole(page);
  await page.goto(`/o/${ORG}/settings/users-roles/roles/${BUYER_ID}`);
  await page.getByRole("button", { name: "History" }).click();
  const drawer = page.getByRole("dialog", { name: "History of Buyer" });
  await drawer.getByRole("textbox", { name: "View as of" }).fill("1 Sep 2026");
  await drawer.getByRole("textbox", { name: "View as of" }).press("Tab");
  await drawer.getByRole("button", { name: "Show", exact: true }).click();
  await expect(
    drawer.getByRole("heading", { name: "Buyer at the end of 1 Sep 2026" }),
  ).toBeVisible();
  const fields = drawer.getByRole("definition");
  await expect(drawer.locator("[data-as-of-field=name] dd")).toHaveText("Purchaser");
  await expect(drawer.locator("[data-as-of-field=bank_account] dd")).toHaveText("Hidden");
  expect(asked.at(-1)).toBe(
    `/api/v1/o/${ORG}/audit/records/rbac.Role/${BUYER_ID}/as-of?at=2026-09-01`,
  );
  await expect(fields.first()).toBeVisible();
  await expectAccessible(page);

  await drawer.getByRole("textbox", { name: "View as of" }).fill("1 Jan 2026");
  await drawer.getByRole("textbox", { name: "View as of" }).press("Tab");
  await drawer.getByRole("button", { name: "Show", exact: true }).click();
  await expect(drawer.getByText("This record didn't exist yet on that date.")).toBeVisible();
});

/** Answers the history API for any record with one edit, and records what was asked. */
async function mockHistory(page: Page, org: string, rec: Record<string, string>) {
  const asked: string[] = [];
  await page.route(`**/api/v1/o/${org}/audit/records/**`, (r) => {
    asked.push(new URL(r.request().url()).pathname);
    return r.fulfill({
      json: {
        record: rec,
        results: [auditEvent({ id: "e9", at: "2026-11-10T21:05:00Z", record: rec })],
        next: null,
        viewer,
      },
    });
  });
  return asked;
}

const CONTACT_ID = "11111111-1111-4111-8111-111111111111";

test("the contact page has the History drawer (contacts.Contact)", async ({ page }) => {
  await mockCsrf(page);
  await page.route("**/api/v1/o/acme/accounts?*", (r) =>
    r.fulfill({ json: { results: [], count: 0 } }),
  );
  await page.route("**/api/v1/o/acme/contacts/duplicates?*", (r) =>
    r.fulfill({ json: { results: [] } }),
  );
  await page.route("**/api/v1/o/acme/files/attachments*", (r) =>
    r.fulfill({ json: { results: [] } }),
  );
  await page.route(`**/api/v1/o/acme/contacts/${CONTACT_ID}`, (r) =>
    r.fulfill({ json: contactDetail }),
  );
  const asked = await mockHistory(page, "acme", {
    type: "contacts.Contact",
    type_label: "Contact",
    id: CONTACT_ID,
    label: "Maple Leaf Supply Ltd.",
  });
  await page.goto(`/o/acme/contacts/${CONTACT_ID}`);
  await expect(
    page.getByRole("heading", { name: "Maple Leaf Supply Ltd.", level: 1 }),
  ).toBeVisible();
  await page.getByRole("button", { name: "History" }).click();
  const drawer = page.getByRole("dialog", { name: "History of Maple Leaf Supply Ltd." });
  await expect(drawer.getByRole("list", { name: "Changes, newest first" })).toBeVisible();
  await expect(drawer.getByText("Credit limit")).toBeVisible();
  expect(asked[0]).toBe(`/api/v1/o/acme/audit/records/contacts.Contact/${CONTACT_ID}`);
  await expectAccessible(page);
});

test("the account drawer has the History drawer (ledger.Account)", async ({ page }) => {
  await mockCsrf(page);
  await page.route("**/api/v1/o/acme/accounts?*", (r) =>
    r.fulfill({ json: { results: [chequing], count: 1 } }),
  );
  const asked = await mockHistory(page, "acme", {
    type: "ledger.Account",
    type_label: "Account",
    id: "a1",
    label: "1000 Chequing",
  });
  await page.goto("/o/acme/accounting/chart-of-accounts");
  await page.getByRole("button", { name: "Chequing" }).click();
  const account = page.getByRole("dialog", { name: "1000 Chequing" });
  await account.getByRole("button", { name: "History" }).click();
  const drawer = page.getByRole("dialog", { name: "History of 1000 Chequing" });
  await expect(drawer.getByRole("list", { name: "Changes, newest first" })).toBeVisible();
  expect(asked[0]).toBe("/api/v1/o/acme/audit/records/ledger.Account/a1");
  await expectAccessible(page);
});

const contactDetail = {
  id: CONTACT_ID,
  number: "C-0001",
  display_name: "Maple Leaf Supply Ltd.",
  legal_name: "",
  roles: ["supplier"],
  email: "",
  phone: "",
  person: "",
  province: "ON",
  city: "Toronto",
  currency: "CAD",
  bn: "",
  status: "active",
  archived: false,
  tax_id: "",
  credit_limit: null,
  credit_mode: "warn",
  t4a_flag: false,
  portal_enabled: false,
  statement_pref: "email",
  language: "en-ca",
  sales_account: null,
  purchase_account: null,
  sales_amounts_are: "tax_exclusive",
  purchase_amounts_are: "tax_exclusive",
  people: [],
  addresses: [],
  merged_into: null,
};

const chequing = {
  id: "a1",
  code: "1000",
  name: "Chequing",
  description: "",
  type: "asset",
  type_label: "Asset",
  subtype: "bank",
  subtype_label: "Bank",
  parent: null,
  depth: 1,
  has_children: false,
  system_role: "",
  system_role_label: "",
  is_bank: true,
  gifi: { code: "1001", description: "Cash and deposits" },
  require_contact: false,
  require_tracking: false,
  require_attachment: false,
  default_tax_key: "",
  status: "active",
  archived_at: null,
  balance: { accounting: "2500.00", tax: "2500.00" },
};
