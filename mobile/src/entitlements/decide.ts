// Y-01-T37: may the organisation use a feature now? Pure decision from two sources:
//   1. the entitlements bootstrap `GET /api/v1/o/{org}/entitlements` (what the package includes);
//   2. the 402s the server answered in this session (src/entitlements/store.ts) — a downgrade
//      or the organisation turning read-only in the middle of a session is known from the first
//      refused call, before the bootstrap is fetched again.
// Rules (same as the web's src/entitlements/store.tsx `decide`, plus the 402s):
//   - CORE is never gated;
//   - the organisation is read-only (bootstrap mode, or a read-only 402 newer than the
//     bootstrap) → every write is gated (`reason: "read_only"`), reads stay allowed;
//   - a feature 402 for product P newer than the bootstrap → P's writes are gated, and P's reads
//     too when the refused call was a read;
//   - otherwise the bootstrap decides: the key in `features` → allowed, else gated;
//   - no bootstrap yet / it failed → allowed (the server still refuses with 402; a network hiccup
//     never hides what was paid for).
import type { GatedPackage, Schema } from "@/api";

export type Entitlements = Schema<"Entitlements">;

/** Never gated: sign-in, tenancy, users and roles… (backend numo9.catalogue.drf.CORE). */
export const CORE = "@core";

export type EntitlementState = "allowed" | "gated" | "loading";

export interface EntitlementDecision {
  feature: string;
  state: EntitlementState;
  /** `payroll` for `payroll.core.write`. */
  product: string;
  /** Display name for the GatedCard ("Payroll"), when known. */
  productName: string | null;
  /** Packages that include the product (from the 402 or the bootstrap). */
  packages: readonly GatedPackage[];
  /** Why it is gated: not in the package, or the whole organisation is read-only. */
  reason: "package" | "read_only" | null;
}

/** A refusal the server sent in this session (recorded from a GatedError). */
export interface GatedRecord {
  /** The refused feature key (`payroll.hr_leave.write`). */
  feature: string | null;
  productName: string | null;
  packages: readonly GatedPackage[];
  /** Epoch ms when it was refused. */
  at: number;
}

export interface DecideInput {
  feature: string;
  /** The bootstrap answer and when it was fetched (epoch ms), if any. */
  data?: Entitlements | undefined;
  dataUpdatedAt?: number;
  /** The bootstrap is still loading (no data yet). */
  loading?: boolean;
  /** 402s of this session for the organisation, by product. */
  refused?: Readonly<Record<string, GatedRecord>>;
  /** A read-only 402 of this session, if any. */
  readOnly?: GatedRecord | null;
}

/** Product of a feature key: `payroll.pay_runs.write` → `payroll`, `app.bank.x.read` → `app.bank`. */
export function productOf(feature: string): string {
  const parts = feature.split(".");
  return parts.length > 2 ? parts.slice(0, -2).join(".") : (parts[0] ?? feature);
}

/** A key that changes data (`….write`, `….own`, `….approve`…): everything that is not a read. */
export function isWrite(feature: string): boolean {
  return !feature.endsWith(".read");
}

function gated(
  feature: string,
  reason: "package" | "read_only",
  productName: string | null,
  packages: readonly GatedPackage[],
): EntitlementDecision {
  return { feature, state: "gated", product: productOf(feature), productName, packages, reason };
}

export function decideEntitlement(input: DecideInput): EntitlementDecision {
  const { feature, data } = input;
  const product = productOf(feature);
  const allowed: EntitlementDecision = {
    feature,
    state: "allowed",
    product,
    productName: data?.product_names[product] ?? null,
    packages: [],
    reason: null,
  };
  if (feature === CORE) return allowed;
  const fetchedAt = data ? (input.dataUpdatedAt ?? 0) : -1;
  const write = isWrite(feature);
  const nameOf = (record: GatedRecord | null | undefined) =>
    record?.productName ?? data?.product_names[product] ?? null;
  const packagesOf = (record: GatedRecord | null | undefined): readonly GatedPackage[] =>
    record?.packages.length ? record.packages : (data?.packages_by_product[product] ?? []);

  const readOnly = input.readOnly && input.readOnly.at > fetchedAt ? input.readOnly : null;
  if (write && (readOnly || data?.mode === "read_only")) {
    return gated(feature, "read_only", nameOf(null), []);
  }
  const record = input.refused?.[product];
  if (record && record.at > fetchedAt) {
    const refusedRead = record.feature !== null && !isWrite(record.feature);
    if (write || refusedRead) return gated(feature, "package", nameOf(record), packagesOf(record));
  }
  if (!data) return input.loading ? { ...allowed, state: "loading" } : allowed;
  if (data.features.includes(feature)) return allowed;
  return gated(feature, "package", nameOf(record), packagesOf(record));
}
