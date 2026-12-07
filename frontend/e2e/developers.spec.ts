import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * W-01-T28 — flow F7 "Developer connects": Settings ▸ Developers → create an API key with the
 * scope picker (scopes shown as products; Payroll outside the package disabled) → key revealed
 * once with a curl quick start → Webhooks → add an endpoint → "Send test event" → the delivery
 * log shows 200. Also: revoke with a typed confirmation, axe clean.
 */
const ORG = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";
const API = `**/api/v1/o/${ORG}/developers`;
const KEY = {
  id: "11111111-1111-4111-8111-111111111111",
  name: "ERP sync",
  prefix: "n9_live_Ab3dE5fG…",
  scopes: ["accounting:read"],
  mode: "live",
  active: true,
  created_at: "2026-12-06T10:00:00Z",
  created_by: { id: "u1", name: "Dana Lee" },
  last_used_at: null,
  expires_at: null,
  revoked_at: null,
};
const ENDPOINT = {
  id: "22222222-2222-4222-8222-222222222222",
  url: "https://erp.example.com/hooks",
  description: "ERP",
  events: ["invoice.revised"],
  status: "active",
  failure_count: 0,
  failing_since: null,
  last_success_at: null,
  disabled_at: null,
  disabled_reason: "",
  rotating_until: null,
  created_at: "2026-12-06T10:00:00Z",
};
const DELIVERY = {
  id: "33333333-3333-4333-8333-333333333333",
  event_id: "44444444-4444-4444-8444-444444444444",
  event_type: "webhook.test",
  attempt: 1,
  status: "succeeded",
  manual: true,
  scheduled_at: "2026-12-06T10:01:00Z",
  attempted_at: "2026-12-06T10:01:00Z",
  status_code: 200,
  latency_ms: 84,
  error: "",
  request_body: '{"type":"webhook.test"}',
  response_excerpt: "ok",
};

async function setup(page: Page) {
  const state = { keys: [] as unknown[], endpoints: [] as unknown[], deliveries: [] as unknown[] };
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/notifications/unread-count`, (r) =>
    r.fulfill({ json: { unread_count: 0 } }),
  );
  await page.route(`${API}/scopes`, (r) =>
    r.fulfill({
      json: {
        results: [
          {
            product: "accounting",
            product_name: "Accounting",
            in_package: true,
            scopes: [
              {
                name: "accounting:read",
                label: "Accounting — read",
                description: "Read invoices, contacts and reports",
                access: "read",
              },
            ],
          },
          {
            product: "payroll",
            product_name: "Payroll",
            in_package: false,
            scopes: [
              {
                name: "payroll:read",
                label: "Payroll — read",
                description: "Read pay-run summaries",
                access: "read",
              },
            ],
          },
        ],
      },
    }),
  );
  await page.route(`${API}/keys`, async (r) => {
    if (r.request().method() === "POST") {
      expect(jsonBody(r)).toEqual({ name: "ERP sync", scopes: ["accounting:read"] });
      state.keys = [KEY];
      return r.fulfill({ status: 201, json: { ...KEY, key: "n9_live_Ab3dE5fG_s3cr3tValue" } });
    }
    return r.fulfill({ json: { results: state.keys } });
  });
  await page.route(`${API}/keys/${KEY.id}/revoke`, async (r) => {
    expect(jsonBody(r)).toEqual({ confirm: "ERP sync" });
    state.keys = [{ ...KEY, active: false }];
    return r.fulfill({ json: { ...KEY, active: false } });
  });
  await page.route(`${API}/oauth-apps`, (r) => r.fulfill({ json: { results: [] } }));
  await page.route(`${API}/webhook-events`, (r) =>
    r.fulfill({
      json: {
        results: [
          { type: "invoice.revised", label: "Invoice revised", description: "A new revision" },
        ],
      },
    }),
  );
  await page.route(`${API}/webhooks`, async (r) => {
    if (r.request().method() === "POST") {
      expect(jsonBody(r)).toMatchObject({
        url: "https://erp.example.com/hooks",
        events: ["invoice.revised"],
      });
      state.endpoints = [ENDPOINT];
      return r.fulfill({ status: 201, json: { ...ENDPOINT, secret: "whsec_example" } });
    }
    return r.fulfill({ json: { results: state.endpoints } });
  });
  await page.route(`${API}/webhooks/${ENDPOINT.id}/test`, (r) => {
    state.deliveries = [DELIVERY];
    return r.fulfill({ json: DELIVERY });
  });
  await page.route(`${API}/webhooks/${ENDPOINT.id}/deliveries`, (r) =>
    r.fulfill({ json: { results: state.deliveries } }),
  );
  await page.route(`${API}/request-log*`, (r) =>
    r.fulfill({ json: { results: [], has_more: false, next_before: null } }),
  );
}

test.use({ viewport: { width: 1280, height: 1000 } });

test("F7: key revealed once with a quick start, endpoint, test event, delivery log 200", async ({
  page,
}) => {
  await setup(page);
  await page.goto(`/o/${ORG}/settings/developers`);
  await expect(page.getByRole("heading", { level: 1, name: "Developers" })).toBeVisible();

  await page.getByRole("button", { name: "Create API key" }).click();
  await page.getByLabel("Name").fill("ERP sync");
  await expect(page.getByRole("checkbox", { name: /Payroll — read/ })).toBeDisabled();
  await expect(page.getByText(/Not in your package/)).toBeVisible();
  await page.getByRole("checkbox", { name: /Accounting — read/ }).click();
  await page.getByRole("button", { name: "Create key" }).click();
  await expect(page.getByText("Copy your key now")).toBeVisible();
  await expect(page.locator("[data-secret]")).toHaveText("n9_live_Ab3dE5fG_s3cr3tValue");
  await expect(page.locator("[data-quick-start]")).toContainText(
    'curl -H "Authorization: Bearer n9_live_Ab3dE5fG_s3cr3tValue"',
  );
  await expectAccessible(page);
  await page.getByRole("button", { name: "Close" }).click();
  await expect(page.locator("[data-reveal-once]")).toHaveCount(0);

  await page.getByRole("button", { name: "Revoke" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: "Revoke" })).toBeDisabled();
  await dialog.getByLabel("Type ERP sync").fill("ERP sync");
  await dialog.getByRole("button", { name: "Revoke" }).click();
  await expect(page.getByText("Revoked")).toBeVisible();

  await page.getByRole("tab", { name: "Webhooks" }).click();
  await page.getByRole("button", { name: "Add endpoint" }).click();
  await page.getByLabel("Endpoint URL (HTTPS)").fill("https://erp.example.com/hooks");
  await page.getByRole("checkbox", { name: /Invoice revised/ }).click();
  await page.getByRole("button", { name: "Add endpoint" }).last().click();
  await expect(page.getByText("whsec_example")).toBeVisible();
  await page.getByRole("button", { name: "Send test event" }).click();
  await expect(page.getByText("Test event sent: 200")).toBeVisible();
  await expect(page.locator("[data-delivery-log]")).toContainText("Delivered · 200");
  await expectAccessible(page);
});
