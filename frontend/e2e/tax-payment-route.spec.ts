import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * P-06-T15 — Settings ▸ Tax payment route: radio cards (provider / bank file / assisted only),
 * the provider and default bank account saved, and "Test connection" showing the provider's
 * health (and an outage with the assisted fallback). The rules are tested on the real API in
 * backend/tests/test_taxproviders_route_api.py.
 */
const ORG = "acme";
const URL = `**/api/v1/o/${ORG}/tax-payments/route`;
const PAGE = `/o/${ORG}/settings/tax-payment-route`;

interface Model {
  settings: Record<string, unknown>;
  saves: Record<string, unknown>[];
  tests: Record<string, unknown>[];
  healthy: boolean;
}

async function mockRoute(page: Page): Promise<Model> {
  const model: Model = {
    settings: {
      route: "assisted_only",
      provider_key: "",
      source_account: null,
      bank_file_format: "cpa005",
      bank_file_originator: null,
      saved: false,
      assisted_always: true,
      routes: [
        { value: "provider", label: "Payment provider" },
        { value: "bank_file", label: "Bank bill-payment file" },
        { value: "assisted_only", label: "Assisted only (pay on the CRA or Revenu Québec site)" },
      ],
      providers: [
        { key: "stub", label: "Sandbox provider (stub)", sandbox: true },
        { key: "stub_http", label: "Sandbox provider over HTTP (provider-stub)", sandbox: true },
      ],
      formats: [
        { value: "cpa005", label: "CPA 005 credit file" },
        { value: "csv", label: "Bank bulk bill-payment CSV" },
      ],
      bank_accounts: [{ id: "b-1", name: "RBC Chequing" }],
      originators: [{ id: "o-1", name: "RBC payroll", last4: "2345" }],
      can: { manage: true },
    },
    saves: [],
    tests: [],
    healthy: true,
  };
  await mockCsrf(page);
  await page.route(URL, (r) => {
    if (r.request().method() === "GET") return r.fulfill({ json: model.settings });
    const body = jsonBody(r);
    model.saves.push(body);
    model.settings = {
      ...model.settings,
      route: body.route,
      provider_key: body.provider_key,
      source_account: body.source_account ? { id: "b-1", name: "RBC Chequing" } : null,
      saved: true,
    };
    return r.fulfill({ json: model.settings });
  });
  await page.route(`${URL}/test`, (r) => {
    const body = jsonBody(r);
    model.tests.push(body);
    return r.fulfill({
      json: model.healthy
        ? {
            route: "provider",
            provider_key: body.provider_key,
            ok: true,
            configured: true,
            message: "Sandbox — no money moves.",
            latency_ms: 18,
          }
        : {
            route: "provider",
            provider_key: body.provider_key,
            ok: false,
            configured: true,
            message: "stub_http: HTTP 503",
            latency_ms: null,
          },
    });
  });
  return model;
}

test.use({ viewport: { width: 1280, height: 1000 } });

test("choose the provider route, save it and test the connection", async ({ page }) => {
  const model = await mockRoute(page);
  await page.goto(PAGE);
  await expect(page.getByRole("heading", { level: 1, name: "Tax payment route" })).toBeVisible();
  await expect(page.getByRole("radio", { name: /Assisted only/ })).toBeChecked();
  await expectAccessible(page);

  await page.getByRole("radio", { name: "Payment provider" }).click();
  await page.getByRole("combobox", { name: "Payment provider" }).selectOption("stub");
  await page.getByLabel("Default bank account").selectOption("b-1");
  await page.getByRole("button", { name: "Save route" }).click();
  await expect(page.getByText("Tax payment route saved.")).toBeVisible();
  expect(model.saves).toEqual([
    {
      route: "provider",
      provider_key: "stub",
      bank_file_format: "cpa005",
      bank_file_originator: null,
      source_account: "b-1",
    },
  ]);

  await page.getByRole("button", { name: "Test connection" }).click();
  const result = page.locator("[data-connection]");
  await expect(result).toHaveText("Connected in 18 ms. Sandbox — no money moves.");
  await expect(result).toHaveAttribute("data-connection", "ok");
  expect(model.tests).toEqual([{ route: "provider", provider_key: "stub" }]);
  await expectAccessible(page);
});

test("a provider outage says nothing was charged and points to the assisted route", async ({
  page,
}) => {
  const model = await mockRoute(page);
  model.healthy = false;
  await page.goto(PAGE);
  await page.getByRole("radio", { name: "Payment provider" }).click();
  await page.getByRole("combobox", { name: "Payment provider" }).selectOption("stub_http");
  await page.getByRole("button", { name: "Test connection" }).click();
  const result = page.locator("[data-connection]");
  await expect(result).toHaveAttribute("data-connection", "down");
  await expect(result).toContainText("Nothing was charged.");
  await expect(result).toContainText("record it here");
});
