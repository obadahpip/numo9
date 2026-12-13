/** Console registry test data (W-02-T23 component tests and Playwright). */
import type { RegistryApp, RegistryDetail } from "./api";

export const MANIFEST = {
  schema_version: 1,
  key: "bank",
  version: "1.1.0",
  name: { en: "Numo9 Bank", fr: "Numo9 Banque" },
  description: { en: "Statement lines", fr: "Lignes de relevé" },
  publisher: "numo9",
  scopes: ["accounting:read", "bank_statements:write"],
  webhooks: [],
  product_key: "app.bank",
  feature_keys: ["app.bank.statements.write"],
  redirect_uris: [],
  icon: "bank",
  status: "available",
};

export const REGISTRY_BANK: RegistryApp = {
  key: "bank",
  name: { en: "Numo9 Bank", fr: "Numo9 Banque" },
  publisher: "Numo9",
  product: "app.bank",
  status: "available",
  icon: "bank",
  included_in_founding: true,
  price_monthly: "0.00",
  disabled: false,
  disabled_reason: "",
  latest_version: "1.0.0",
  installations: 3,
};

export function registryDetail(draft = true): RegistryDetail {
  return {
    ...REGISTRY_BANK,
    description: { en: "Statement lines", fr: "Lignes de relevé" },
    versions: [
      {
        id: "v2",
        version: "1.1.0",
        status: draft ? "draft" : "approved",
        scopes: [{ name: "accounting:read", label: "Accounting — read", access: "read" }],
        events: [],
        manifest: MANIFEST,
        approved_by: draft ? null : { id: "s1", name: "Priya Shah" },
        approved_at: draft ? null : "2026-12-14T10:00:00Z",
        retire_deadline: null,
        disabled: false,
        created_at: "2026-12-14T09:00:00Z",
      },
      {
        id: "v1",
        version: "1.0.0",
        status: draft ? "approved" : "retired",
        scopes: [{ name: "accounting:read", label: "Accounting — read", access: "read" }],
        events: [],
        manifest: { ...MANIFEST, version: "1.0.0" },
        approved_by: { id: "s1", name: "Priya Shah" },
        approved_at: "2026-12-01T10:00:00Z",
        retire_deadline: null,
        disabled: false,
        created_at: "2026-12-01T09:00:00Z",
      },
    ],
  };
}
