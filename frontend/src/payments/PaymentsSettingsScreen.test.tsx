import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import { gatewayState, ORG } from "./fixtures";
import { PaymentsSettingsScreen } from "./PaymentsSettingsScreen";

/**
 * P-01-T14 — Settings ▸ Payments: step indicator (connect → verify → choose methods), connect
 * starts embedded onboarding with the Account Session secret (hosted link as the fallback when the
 * component can't load), plain-language requirements, refresh after returning from Stripe, method
 * toggles (wallets need cards), account mapping, read-only for viewers, explicit gate on 402, axe.
 */
const params = { value: new URLSearchParams() };
vi.mock("next/navigation", () => ({ useSearchParams: () => params.value }));
const mounted = vi.fn();
vi.mock("./onboarding", () => ({
  mountOnboarding: (el: HTMLElement, key: string, secret: string) => {
    mounted(key, secret);
    if (secret === "fail") return Promise.reject(new Error("blocked"));
    el.textContent = "Stripe onboarding form";
    return Promise.resolve({ destroy: () => undefined });
  },
}));

afterEach(() => {
  vi.unstubAllGlobals();
  mounted.mockReset();
  params.value = new URLSearchParams();
});

function serve(handler: (url: string, init?: RequestInit) => { status?: number; body: unknown }) {
  const calls: { url: string; method: string; body: string }[] = [];
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push({ url, method: init?.method ?? "GET", body: String(init?.body ?? "") });
        return handler(url, init);
      }),
    ),
  );
  return { calls, assign };
}

it("connects and starts embedded onboarding with the session secret", async () => {
  const { calls } = serve((url) => {
    if (url.endsWith("/gateway/connect"))
      return { body: { ...gatewayState("onboarding"), client_secret: "accs_secret_1" } };
    return { body: gatewayState("none") };
  });
  const { container } = renderWithIntl(<PaymentsSettingsScreen org={ORG} />);
  expect(await screen.findByRole("heading", { name: "Online payments" })).toBeInTheDocument();
  const steps = screen.getByRole("list", { name: "Setup steps" });
  expect(within(steps).getByText("Connect").closest("li")).toHaveAttribute("aria-current", "step");
  await expectNoAxeViolations(container);
  await userEvent.click(screen.getByRole("button", { name: "Connect with Stripe" }));
  await waitFor(() => expect(mounted).toHaveBeenCalledWith("pk_test_123", "accs_secret_1"));
  expect(await screen.findByText("Stripe onboarding form")).toBeInTheDocument();
  expect(calls.some((c) => c.url.endsWith("/gateway/connect") && c.method === "POST")).toBe(true);
  expect(screen.getByText("Business representative's date of birth")).toBeInTheDocument();
  expect(container.querySelector("[data-step='connect']")).toHaveAttribute("data-state", "done");
  expect(container.querySelector("[data-step='verify']")).toHaveAttribute("data-state", "current");
});

it("falls back to Stripe's hosted page when the embedded form can't load", async () => {
  const { assign } = serve((url) => {
    if (url.endsWith("/gateway/connect"))
      return { body: { ...gatewayState("onboarding"), client_secret: "fail" } };
    if (url.endsWith("/gateway/onboarding-link"))
      return { body: { url: "https://connect.stripe.com/setup/e/acct_1/x" } };
    return { body: gatewayState("onboarding") };
  });
  renderWithIntl(<PaymentsSettingsScreen org={ORG} />);
  await userEvent.click(await screen.findByRole("button", { name: "Finish setup" }));
  expect(await screen.findByText(/Stripe's form couldn't load here/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /Open Stripe's secure page instead/ }));
  await waitFor(() =>
    expect(assign).toHaveBeenCalledWith("https://connect.stripe.com/setup/e/acct_1/x"),
  );
});

it("refreshes after returning from Stripe and lets the owner choose methods and accounts", async () => {
  params.value = new URLSearchParams("onboarding=done");
  let state = gatewayState("active");
  const { calls } = serve((url, init) => {
    if (url.endsWith("/gateway/methods")) {
      const methods = JSON.parse(String(init?.body)).methods as string[];
      state = {
        ...state,
        gateway: {
          ...state.gateway!,
          methods: state.gateway!.methods.map((row) => ({
            ...row,
            enabled: methods.includes(row.method),
          })),
        },
      };
    }
    return { body: state };
  });
  const { container } = renderWithIntl(<PaymentsSettingsScreen org={ORG} />);
  expect(await screen.findByText("Active")).toBeInTheDocument();
  expect(calls[0]?.url).toMatch(/\/gateway\/refresh$/);
  expect(container.querySelector("[data-step='methods']")).toHaveAttribute("data-state", "current");
  const pad = within(
    container.querySelector("[data-method='acss_debit']") as HTMLElement,
  ).getByRole("switch");
  await userEvent.click(pad);
  await waitFor(() => {
    const sent = calls.find((c) => c.url.endsWith("/gateway/methods"));
    expect(JSON.parse(sent!.body)).toEqual({ methods: ["card", "wallets", "acss_debit"] });
  });
  expect(await screen.findByText("Saved.")).toBeInTheDocument();
  const cards = within(container.querySelector("[data-method='card']") as HTMLElement).getByRole(
    "switch",
  );
  await userEvent.click(cards);
  await waitFor(() => {
    const sent = calls.filter((c) => c.url.endsWith("/gateway/methods")).at(-1);
    expect(JSON.parse(sent!.body)).toEqual({ methods: ["acss_debit"] }); // wallets go with cards
  });
  expect(screen.getByText("1090 · Stripe Clearing")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("is read-only for viewers and shows an explicit gate on 402", async () => {
  serve(() => ({ body: gatewayState("active", { can: { manage: false } }) }));
  const view = renderWithIntl(<PaymentsSettingsScreen org={ORG} />);
  expect(await screen.findByText(/Only people who manage online payments/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Refresh status" })).toBeDisabled();
  view.unmount();
  serve(() => ({ status: 402, body: { feature: "accounting.online_payments.read" } }));
  renderWithIntl(<PaymentsSettingsScreen org={ORG} />);
  expect(await screen.findByText(/included in the Accounting product/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Compare packages" })).toHaveAttribute(
    "href",
    `/o/${ORG}/settings/package-features`,
  );
});
