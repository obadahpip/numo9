/** Test data of Numo9 apps (W-02 component tests and Playwright specs). */
import type { Activity, AppDetail, AppScope, AppTile, Installation } from "./api";

export const ORG = "5d2e8c1a-7b3f-4e6a-9c0d-1f2a3b4c5d6e";

export const SCOPES: AppScope[] = [
  {
    name: "accounting:read",
    label: "Accounting — read",
    description: "Read the organisation, accounts, contacts, invoices and bank transactions",
    access: "read",
  },
  {
    name: "bank_statements:write",
    label: "Bank statements — import",
    description: "Read bank accounts and import bank statement lines",
    access: "write",
  },
];

export const BANK_TILE: AppTile = {
  key: "bank",
  name: "Numo9 Bank",
  summary: "Brings your bank statement lines into Numo9 automatically.",
  icon: "bank",
  publisher: "Numo9",
  state: "included",
  price_monthly: "0.00",
  currency: "CAD",
  installable: true,
  reason: "",
  reason_text: "",
  version: "1.0.0",
  installation: null,
};

export const RECEIPTS_TILE: AppTile = {
  ...BANK_TILE,
  key: "receipts",
  name: "Numo9 Receipts",
  summary: "Snap receipts on your phone.",
  icon: "receipt",
  state: "addon",
};

export const COMMERCE_TILE: AppTile = {
  ...BANK_TILE,
  key: "commerce",
  name: "Numo9 Commerce",
  summary: "Sell online with your Numo9 items and stock.",
  icon: "storefront",
  state: "coming_soon",
  installable: false,
  price_monthly: null,
};

export const INSTALLATION: Installation = {
  id: "9a1b2c3d-4e5f-4a6b-8c7d-0e1f2a3b4c5d",
  app: "bank",
  status: "installed",
  version: "1.0.0",
  granted_scopes: SCOPES,
  billing: "included",
  sandbox: false,
  consent_by: { id: "u1", name: "Dana Lee" },
  consent_at: "2026-12-14T15:00:00Z",
  installed_at: "2026-12-14T15:00:00Z",
  suspended_at: null,
  suspended_reason: "",
  uninstalled_at: null,
  uninstalled_by: null,
  pending_upgrade: null,
};

export function bankDetail(installed = false, extra: Partial<AppDetail> = {}): AppDetail {
  return {
    ...BANK_TILE,
    state: installed ? "installed" : "included",
    installable: !installed,
    installation: installed
      ? { id: INSTALLATION.id, status: "installed", billing: "included", pending_consent: false }
      : null,
    description: "Brings your bank statement lines into Numo9 automatically, with no duplicates.",
    scopes: SCOPES,
    events: [],
    billing_summary: "Included in your package: no change to your bill.",
    stops_on_uninstall: [
      "Its access to this organisation's data, at once",
      "Syncing and background jobs",
      "Webhook notifications to the app",
    ],
    stays_on_uninstall: [
      "Everything the app already created (for example imported statement lines)",
      "The activity history and the audit log",
    ],
    current: installed ? INSTALLATION : null,
    history: [],
    ...extra,
  };
}

export const IDLE_ACTIVITY: Activity = {
  installation: INSTALLATION,
  health: {
    state: "idle",
    last_call_at: null,
    last_success_at: null,
    failure_count: 0,
    failing_since: null,
    message: "The app hasn't called Numo9 yet.",
  },
  calls: [],
  deliveries: [],
};
