import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import { cards } from "./fixtures";
import { PracticePaymentsScreen } from "./PracticePaymentsScreen";

/**
 * P-01-T17 — Practice ▸ Settings ▸ Payouts: the practice connects its own Stripe account (embedded
 * onboarding with the session secret), returns from Stripe and is active; axe clean.
 */
const PRACTICE = "9e8d7c6b-5a49-4382-9170-6f5e4d3c2b1a";
const params = { value: new URLSearchParams() };
vi.mock("next/navigation", () => ({ useSearchParams: () => params.value }));
const mounted = vi.fn();
vi.mock("./onboarding", () => ({
  mountOnboarding: (el: HTMLElement, key: string, secret: string) => {
    mounted(key, secret);
    el.textContent = "Stripe onboarding form";
    return Promise.resolve({ destroy: () => undefined });
  },
}));
afterEach(() => {
  vi.unstubAllGlobals();
  params.value = new URLSearchParams();
});

const base = {
  practice: { id: PRACTICE, name: "Lakeshore CPA" },
  publishable_key: "pk_test_1",
};
const none = {
  ...base,
  connected: false,
  steps: { current: "connect", done: [] },
  card: cards.not_connected,
  gateway: null,
};
const onboarding = {
  ...base,
  connected: true,
  steps: { current: "verify", done: ["connect"] },
  card: cards.onboarding,
  gateway: {
    status: "onboarding",
    status_label: "Onboarding",
    mode: "test",
    account: "acct_…0001",
    charges_enabled: false,
    payouts_enabled: false,
    banner: cards.onboarding.banner,
  },
};
const active = {
  ...onboarding,
  steps: { current: "methods", done: ["connect", "verify"] },
  card: cards.active,
  gateway: { ...onboarding.gateway, status: "active", status_label: "Active", banner: null },
};

it("connects the practice's account and onboards", async () => {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        if (url.includes("/gateway/connect"))
          return { body: { ...onboarding, client_secret: "accs_secret_p" } };
        return { body: none };
      }),
    ),
  );
  const { container } = renderWithIntl(<PracticePaymentsScreen practice={PRACTICE} />);
  expect(
    await screen.findByRole("heading", { name: "Payouts for your services" }),
  ).toBeInTheDocument();
  await expectNoAxeViolations(container);
  await userEvent.click(screen.getByRole("button", { name: "Connect with Stripe" }));
  await waitFor(() => expect(mounted).toHaveBeenCalledWith("pk_test_1", "accs_secret_p"));
  expect(
    urls.some((u) => u.includes(`/api/v1/practice/payments/gateway/connect?practice=${PRACTICE}`)),
  ).toBe(true);
  expect(screen.getByText("Business representative's date of birth")).toBeInTheDocument();
});

it("refreshes after returning from Stripe and shows the practice ready", async () => {
  params.value = new URLSearchParams("onboarding=done");
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        return { body: active };
      }),
    ),
  );
  renderWithIntl(<PracticePaymentsScreen practice={PRACTICE} />);
  expect(
    await screen.findByText(/client organisations can pay for your services online/),
  ).toBeInTheDocument();
  expect(urls[0]).toContain("/gateway/refresh?practice=");
});
