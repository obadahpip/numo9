/** API shapes for the online-payments tests and Playwright specs (P-01). */
import type { GatewayState, HealthCard } from "./api";

export const ORG = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";

const figures = {
  currency: "CAD",
  volume_30_days: { count: 37, amount: "12480.00" },
  pending_payout: "1017.00",
  failed_30_days: 1,
  last_webhook_at: "2026-12-06T15:42:00Z",
  status_refreshed_at: "2026-12-06T15:42:00Z",
  last_checked_at: "2026-12-06T15:45:00Z",
  as_of: "2026-12-06T15:46:00Z",
};

export const cards = {
  not_connected: { state: "not_connected", figures: null, banner: null, unreachable: null },
  onboarding: {
    state: "onboarding",
    status: "onboarding",
    account: "acct_…0001",
    mode: "test",
    figures: {
      ...figures,
      volume_30_days: { count: 0, amount: "0.00" },
      pending_payout: "0.00",
      failed_30_days: 0,
    },
    banner: {
      level: "info",
      title: "Stripe needs one more detail before you can accept payments.",
      items: ["Business representative's date of birth"],
      deadline: null,
      action: "finish_setup",
    },
    unreachable: null,
  },
  active: {
    state: "active",
    status: "active",
    account: "acct_…0001",
    mode: "test",
    charges_enabled: true,
    payouts_enabled: true,
    figures,
    banner: null,
    unreachable: null,
  },
  restricted: {
    state: "restricted",
    status: "restricted",
    account: "acct_…0001",
    mode: "test",
    figures,
    banner: {
      level: "warning",
      title: "Stripe has paused payouts until it gets more information.",
      items: ["A bank account for payouts"],
      deadline: "2026-12-20T00:00:00+00:00",
      action: "finish_setup",
    },
    unreachable: null,
  },
  unreachable: {
    state: "unreachable",
    status: "active",
    account: "acct_…0001",
    mode: "test",
    figures,
    banner: null,
    unreachable: {
      since: "2026-12-06T14:58:00Z",
      reason: "Could not connect to Stripe",
      incident_id: "INC-7Q2F",
      message: "Stripe unreachable since 09:58, retrying.",
    },
  },
} satisfies Record<string, HealthCard>;

const accounts = {
  clearing: { id: "c1", code: "1090", name: "Stripe Clearing" },
  fees: { id: "f1", code: "6040", name: "Payment processing fees" },
  chequing: { id: "b1", code: "1000", name: "Operating chequing" },
};

export function gatewayState(
  status: "none" | "onboarding" | "active",
  overrides: Partial<GatewayState> = {},
): GatewayState {
  if (status === "none")
    return {
      connected: false,
      steps: { current: "connect", done: [] },
      card: cards.not_connected,
      publishable_key: "pk_test_123",
      can: { manage: true },
      gateway: null,
      ...overrides,
    };
  const active = status === "active";
  return {
    connected: true,
    steps: active
      ? { current: "methods", done: ["connect", "verify"] }
      : { current: "verify", done: ["connect"] },
    card: active ? cards.active : cards.onboarding,
    publishable_key: "pk_test_123",
    can: { manage: true },
    gateway: {
      status,
      status_label: active ? "Active" : "Onboarding",
      topology: "express",
      mode: "test",
      account: "acct_…0001",
      charges_enabled: active,
      payouts_enabled: active,
      details_submitted: active,
      status_refreshed_at: "2026-12-06T15:42:00Z",
      banner: active ? null : cards.onboarding.banner,
      methods: [
        { method: "card", label: "Cards", enabled: true, available: true, reason: "" },
        {
          method: "wallets",
          label: "Apple Pay / Google Pay",
          enabled: true,
          available: true,
          reason: "",
        },
        {
          method: "acss_debit",
          label: "Pre-authorized debit (PAD)",
          enabled: false,
          available: active,
          reason: active ? "" : "Stripe hasn't enabled this method on your account yet.",
        },
      ],
      mapping: {
        clearing_account: accounts.clearing,
        fee_account: accounts.fees,
        payout_account: accounts.chequing,
        explanation:
          "Payments land in the clearing account until Stripe pays them out; payouts post to the payouts bank account with Stripe's fees as an expense.",
      },
      choices: {
        clearing_accounts: [accounts.clearing],
        fee_accounts: [accounts.fees, { id: "f2", code: "6030", name: "Bank charges" }],
        payout_accounts: [accounts.chequing],
      },
    },
    ...overrides,
  };
}
