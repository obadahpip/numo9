// Y-02-T35…T41: test helpers of the More screens (tax payments, subscription, loans, inventory):
// the entitlements bootstrap and a signed-in app opened on a More route.
//
//   const app = await openMore("/tax-payments", taxHandlers());
import { screen, waitFor } from "@testing-library/react-native";
import type { RequestHandler } from "msw";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";

import { resetMockMMKV } from "./mmkv";
import { apiUrl, http, HttpResponse, server } from "./msw";
import { organisation, renderApp, shellEndpoints, signedInSession } from "./shell";

export const BIRCH = organisation();

export const PRODUCT_NAMES: Record<string, string> = {
  accounting: "Accounting",
  tax: "Tax",
  payroll: "Payroll",
  finance: "Finance",
  inventory: "Inventory",
};

/** A GET /o/{org}/entitlements body: the features the package includes, plus overrides. */
export function entitlementsBody(
  features: readonly string[],
  overrides: Record<string, unknown> = {},
) {
  return {
    organisation: BIRCH.id,
    mode: "full",
    reason: "active",
    since: null,
    grace_until: null,
    trial_ends_at: null,
    trial_days_left: null,
    package: "grow",
    package_name: "Grow",
    status: "active",
    founding: false,
    products: ["accounting"],
    read_products: [],
    features: [...features],
    version: "v1",
    product_names: PRODUCT_NAMES,
    packages_by_product: {},
    time_zone: "America/Toronto",
    viewer: { role: "owner" },
    ...overrides,
  };
}

export function entitlementsEndpoint(body: ReturnType<typeof entitlementsBody>) {
  return http.get(apiUrl("/api/v1/o/:org/entitlements"), () => HttpResponse.json(body));
}

/** The 402 body of a feature the package lacks (numo9.catalogue.drf.not_in_package). */
export function gated402(feature: string, product: string) {
  return HttpResponse.json(
    {
      detail: `This feature is included in ${PRODUCT_NAMES[product] ?? product}.`,
      code: "entitlement.feature_not_in_package",
      feature,
      product,
      product_name: PRODUCT_NAMES[product] ?? product,
      packages: [{ code: "grow", name: "Grow" }],
    },
    { status: 402 },
  );
}

export function resetMoreState(): void {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
}

/** Sign in (restored session), make Birch Garage active and open `url` with `handlers`. */
export async function openMore(
  url: string,
  handlers: readonly RequestHandler[],
  locale: "en-CA" | "fr-CA" = "en-CA",
) {
  useOrgStore.getState().setActiveOrg(BIRCH.id, "owner");
  server.use(...shellEndpoints({ organisations: [BIRCH] }), ...handlers);
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: url, locale });
  await waitFor(() => expect(app.getPathname()).toBe(url.split("?")[0]));
  return app;
}

export { screen };
