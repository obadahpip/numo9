// Y-02-T36 — Subscription screen (RNTL + MSW through the real routes): package, products, renewal
// date, trial days left, grace and read-only states, founding badge; and the store rules
// (docs/mobile/store-checklist.md A8 / G7): no purchase, no "buy / upgrade" call to action, no
// link to the web billing page — only the plain "managed by your owner on the website" line.
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import * as WebBrowser from "expo-web-browser";
import * as fs from "node:fs";
import * as path from "node:path";
import { Linking } from "react-native";

import { entitlementsBody, entitlementsEndpoint, openMore, resetMoreState } from "@/test/more";
import { apiUrl, http, HttpResponse } from "@/test/msw";

jest.mock("expo-web-browser", () => ({
  openBrowserAsync: jest.fn(() => Promise.resolve({ type: "opened" })),
}));
jest.setTimeout(30_000);

const FEATURES = ["accounting.core.read", "payroll.core.read"];

function billing(subscription: Record<string, unknown> | null, pending: unknown = null) {
  return http.get(apiUrl("/api/v1/o/:org/billing"), () =>
    HttpResponse.json({
      billing_available: true,
      subscription,
      pending_change: pending,
      packages: [{ code: "grow", name: "Grow", prices: { month: 4900, year: 49000 } }],
      invoices: [],
    }),
  );
}

const forbiddenBilling = http.get(apiUrl("/api/v1/o/:org/billing"), () =>
  HttpResponse.json(
    { detail: "Your role can't see the subscription.", code: "permission_denied" },
    { status: 403 },
  ),
);

const ACTIVE = {
  status: "active",
  package: { code: "grow", name: "Grow" },
  interval: "month",
  amount_cents: 4900,
  current_period_end: "2027-01-31T05:00:00Z",
  cancel_at_period_end: false,
  payment_method_type: "card",
  grace_until: null,
  paying: true,
};

beforeEach(() => {
  resetMoreState();
  jest.mocked(WebBrowser.openBrowserAsync).mockClear();
});

/** Store rules: nothing on the screen invites to buy, and nothing opens the web. */
async function expectNoPurchaseCallToAction() {
  const page = screen.getByTestId("subscription");
  expect(within(page).queryAllByText(/buy|upgrade|purchase|pricing|plans|see packages/i)).toEqual(
    [],
  );
  expect(within(page).queryAllByLabelText(/on the web|website|browser/i)).toEqual([]);
  expect(within(page).queryAllByRole("link")).toEqual([]);
  const openURL = jest.spyOn(Linking, "openURL");
  // every button but the in-app matrix row (it opens /subscription/features, not the web)
  const buttons = within(page)
    .queryAllByRole("button")
    .filter((b) => b.props.testID !== "subscription-matrix");
  for (const button of buttons) await fireEvent.press(button);
  expect(openURL).not.toHaveBeenCalled();
  expect(WebBrowser.openBrowserAsync).not.toHaveBeenCalled();
  openURL.mockRestore();
}

test("a trial organisation shows its days left and the plain 'managed on the website' line", async () => {
  const app = await openMore("/more", [
    entitlementsEndpoint(
      entitlementsBody(FEATURES, {
        status: "trialing",
        reason: "trialing",
        package: null,
        package_name: null,
        trial_days_left: 12,
        trial_ends_at: "2026-12-28T04:59:59Z",
        products: ["accounting", "payroll"],
      }),
    ),
    billing(null),
  ]);
  await fireEvent.press(await screen.findByTestId("more-row-subscription"));
  await waitFor(() => expect(app.getPathname()).toBe("/subscription"));

  const card = await screen.findByTestId("subscription-package");
  expect(within(card).getByText("No package yet")).toBeTruthy();
  expect(within(card).getByText("Trial")).toBeTruthy();
  expect(within(card).getByText("12 days left in your free trial")).toBeTruthy();
  expect(within(card).getByText("Trial ends 27 Dec 2026")).toBeTruthy();
  expect(within(card).queryByTestId("subscription-founding")).toBeNull();
  expect(screen.getByTestId("subscription-product-payroll")).toBeTruthy();
  expect(screen.getByTestId("subscription-managed-on-web").props.children).toBe(
    "Your subscription is managed by your organisation's owner on the Numo9 website.",
  );
  await expectNoPurchaseCallToAction();
});

test("a founding organisation shows its badge, package, renewal and products", async () => {
  await openMore("/subscription", [
    entitlementsEndpoint(
      entitlementsBody(FEATURES, {
        founding: true,
        products: ["accounting", "payroll"],
        read_products: ["finance"],
      }),
    ),
    billing(ACTIVE, {
      package: { code: "scale", name: "Scale" },
      interval: "month",
      effective_at: "2027-01-31T05:00:00Z",
    }),
  ]);
  const card = await screen.findByTestId("subscription-package");
  expect(within(card).getByText("Grow")).toBeTruthy();
  expect(within(card).getByText("Active")).toBeTruthy();
  expect(within(card).getByText("Founding member")).toBeTruthy();
  await waitFor(() =>
    expect(within(card).getByTestId("subscription-renewal")).toHaveTextContent(
      "Renews 31 Jan 2027 · Billed monthly",
    ),
  );
  expect(within(card).getByText("Changes to Scale on 31 Jan 2027")).toBeTruthy();
  const products = screen.getByTestId("subscription-products");
  expect(within(products).getByText("2 products")).toBeTruthy();
  expect(within(products).getByText("Payroll")).toBeTruthy();
  expect(
    within(screen.getByTestId("subscription-read-product-finance")).getByText("Kept for reading"),
  ).toBeTruthy();
  await expectNoPurchaseCallToAction();
});

test("payment overdue: the grace date; read-only: the reason — still no link to pay", async () => {
  await openMore("/subscription", [
    entitlementsEndpoint(
      entitlementsBody(FEATURES, {
        status: "past_due",
        reason: "past_due",
        grace_until: "2026-12-30T05:00:00Z",
      }),
    ),
    billing({ ...ACTIVE, status: "past_due" }),
  ]);
  const grace = await screen.findByTestId("subscription-grace");
  expect(within(grace).getByText("Payment overdue")).toBeTruthy();
  expect(within(grace).getByText("Everyone keeps full access until 30 Dec 2026.")).toBeTruthy();
  expect(
    within(screen.getByTestId("subscription-package")).getByText("Payment overdue"),
  ).toBeTruthy();
  await expectNoPurchaseCallToAction();
});

test("read-only organisation: the read-only card with its reason and date", async () => {
  await openMore("/subscription", [
    entitlementsEndpoint(
      entitlementsBody(FEATURES, {
        mode: "read_only",
        reason: "trial_ended",
        status: "cancelled",
        since: "2026-12-01T05:00:00Z",
      }),
    ),
    forbiddenBilling,
  ]);
  const card = await screen.findByTestId("subscription-read-only");
  expect(within(card).getByText(/^The free trial ended\./)).toBeTruthy();
  expect(within(card).getByText("Read-only since 1 Dec 2026")).toBeTruthy();
  expect(within(screen.getByTestId("subscription-package")).getByText("Read-only")).toBeTruthy();
  await expectNoPurchaseCallToAction();
});

test("a role without the billing permission: no renewal line, the rest shows", async () => {
  await openMore("/subscription", [
    entitlementsEndpoint(entitlementsBody(FEATURES)),
    forbiddenBilling,
  ]);
  const card = await screen.findByTestId("subscription-package");
  expect(within(card).getByText("Grow")).toBeTruthy();
  await waitFor(() => expect(within(card).queryByTestId("subscription-renewal")).toBeNull());
  expect(screen.queryByTestId("permission-screen")).toBeNull();
});

test("the bootstrap fails: error with retry, then the subscription", async () => {
  let calls = 0;
  await openMore("/subscription", [
    http.get(apiUrl("/api/v1/o/:org/entitlements"), () => {
      calls += 1;
      return calls === 1
        ? HttpResponse.json({ detail: "Down", code: "server_error" }, { status: 500 })
        : HttpResponse.json(entitlementsBody(FEATURES));
    }),
    billing(ACTIVE),
  ]);
  await fireEvent.press(await screen.findByText("Try again"));
  expect(await screen.findByTestId("subscription-package")).toBeTruthy();
});

test("fr-CA", async () => {
  await openMore(
    "/subscription",
    [
      entitlementsEndpoint(entitlementsBody(FEATURES, { founding: true, trial_days_left: 1 })),
      billing(ACTIVE),
    ],
    "fr-CA",
  );
  const card = await screen.findByTestId("subscription-package");
  expect(within(card).getByText("Membre fondateur")).toBeTruthy();
  expect(within(card).getByText("1 jour restant à votre essai gratuit")).toBeTruthy();
  expect(screen.getByTestId("subscription-managed-on-web").props.children).toBe(
    "Votre abonnement est géré par le propriétaire de votre organisation sur le site Web de Numo9.",
  );
});

test("the screen's source opens nothing on the web (no browser, link or billing URL)", () => {
  const source = fs.readFileSync(path.resolve(__dirname, "../SubscriptionScreen.tsx"), "utf8");
  const code = source.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
  for (const forbidden of [
    "expo-web-browser",
    "Linking",
    "openWeb",
    "packagesWebUrl",
    "billing/portal",
    "billing/checkout",
    "settings/subscription",
  ]) {
    expect(code).not.toContain(forbidden);
  }
});
