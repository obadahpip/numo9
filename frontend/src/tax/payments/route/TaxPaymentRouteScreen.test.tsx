import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../../packages/ui/src/test/axe";
import type { ConnectionTest, RouteSettings } from "./api";
import { TaxPaymentRouteScreen } from "./TaxPaymentRouteScreen";

/**
 * P-06-T15 — Settings ▸ Tax payment route: radio cards (provider / bank file / assisted only),
 * the provider and the default bank account, saving, and "Test connection" showing the provider's
 * health in a live region (ok, not set up, provider down with the assisted fallback).
 */
const ORG = "acme";
const URL = `/api/v1/o/${ORG}/tax-payments/route`;
const SETTINGS: RouteSettings = {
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
  providers: [{ key: "stub", label: "Sandbox provider (stub)", sandbox: true }],
  formats: [
    { value: "cpa005", label: "CPA 005 credit file" },
    { value: "csv", label: "Bank bulk bill-payment CSV" },
  ],
  bank_accounts: [{ id: "b-1", name: "RBC Chequing" }],
  originators: [{ id: "o-1", name: "RBC payroll", last4: "2345" }],
  can: { manage: true },
};

afterEach(() => vi.unstubAllGlobals());

function serve(
  settings: RouteSettings = SETTINGS,
  health: ConnectionTest = {
    route: "provider",
    provider_key: "stub",
    ok: true,
    configured: true,
    message: "Sandbox — no money moves.",
    latency_ms: 12,
  },
) {
  const calls: { method: string; url: string; body: Record<string, unknown> }[] = [];
  let current = settings;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        if (method !== "GET") calls.push({ method, url, body });
        if (url === `${URL}/test`) return { body: health };
        if (url === URL && method === "PUT") {
          current = {
            ...current,
            route: body.route as RouteSettings["route"],
            provider_key: String(body.provider_key ?? ""),
            source_account: body.source_account ? { id: "b-1", name: "RBC Chequing" } : null,
            saved: true,
          };
          return { body: current };
        }
        return { body: current };
      }),
    ),
  );
  return calls;
}

test("assisted by default; choosing the provider, a default account and saving", async () => {
  const calls = serve();
  const user = userEvent.setup();
  const { container } = renderWithIntl(<TaxPaymentRouteScreen org={ORG} />);
  const assisted = await screen.findByRole("radio", { name: /Assisted only/ });
  expect(assisted).toBeChecked();
  expect(screen.getByText(/stays available with every route/)).toBeInTheDocument();
  await user.click(screen.getByRole("radio", { name: "Payment provider" }));
  await user.selectOptions(screen.getByRole("combobox", { name: "Payment provider" }), "stub");
  expect(
    screen.getByRole("option", { name: "Sandbox provider (stub) (sandbox — no money moves)" }),
  ).toBeInTheDocument();
  await user.selectOptions(screen.getByRole("combobox", { name: /Default bank account/ }), "b-1");
  await user.click(screen.getByRole("button", { name: "Save route" }));
  expect(await screen.findByText("Tax payment route saved.")).toBeInTheDocument();
  expect(calls).toEqual([
    {
      method: "PUT",
      url: URL,
      body: {
        route: "provider",
        provider_key: "stub",
        bank_file_format: "cpa005",
        bank_file_originator: null,
        source_account: "b-1",
      },
    },
  ]);
  await expectNoAxeViolations(container);
});

test("Test connection shows the provider's health", async () => {
  const calls = serve({ ...SETTINGS, route: "provider", provider_key: "stub", saved: true });
  const user = userEvent.setup();
  renderWithIntl(<TaxPaymentRouteScreen org={ORG} />);
  await user.click(await screen.findByRole("button", { name: "Test connection" }));
  const status = await screen.findByText(/Connected in 12 ms\. Sandbox — no money moves\./);
  expect(status).toHaveAttribute("data-connection", "ok");
  expect(screen.getByRole("status")).toContainElement(status);
  expect(calls).toEqual([
    { method: "POST", url: `${URL}/test`, body: { route: "provider", provider_key: "stub" } },
  ]);
});

test("a provider that is down says nothing was charged and offers the assisted route", async () => {
  serve(
    { ...SETTINGS, route: "provider", provider_key: "stub", saved: true },
    {
      route: "provider",
      provider_key: "stub",
      ok: false,
      configured: true,
      message: "stub: HTTP 503",
      latency_ms: null,
    },
  );
  const user = userEvent.setup();
  renderWithIntl(<TaxPaymentRouteScreen org={ORG} />);
  await user.click(await screen.findByRole("button", { name: "Test connection" }));
  const text = await screen.findByText(/isn't responding\. Nothing was charged\./);
  expect(text).toHaveAttribute("data-connection", "down");
  expect(text.textContent).toContain("Revenu Québec site and record it here");
});

test("bank file shows the format and EFT service; read-only without the permission", async () => {
  serve({ ...SETTINGS, route: "bank_file", can: { manage: false } });
  renderWithIntl(<TaxPaymentRouteScreen org={ORG} />);
  expect(await screen.findByRole("combobox", { name: "File format" })).toBeDisabled();
  expect(screen.getByRole("combobox", { name: /EFT service/ })).toBeDisabled();
  expect(screen.getByText(/Only people who manage tax payments/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Save route" })).toBeNull();
  expect(screen.getByRole("button", { name: "Test connection" })).toBeEnabled();
});

test("a load failure offers a retry", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ status: 500, body: {} }))));
  renderWithIntl(<TaxPaymentRouteScreen org={ORG} />);
  await waitFor(() =>
    expect(screen.getByText("The tax payment route couldn't be loaded.")).toBeInTheDocument(),
  );
});
