// Y-02-T45: the organisation's commercial state for the owner screens (U-03 / U-04) — read-only,
// grace (payment failed, still writable until `grace_until`), demo — from the entitlements
// bootstrap `GET /api/v1/o/{org}/entitlements` (mode, reason, since, grace_until) plus a
// read-only 402 of this session newer than the bootstrap.
//
//   const state = useOrgState();   // { kind: "read_only", reason: "payment_failed", since, … }
//
// Reasons (backend numo9.entitlements.engine): full = trialing / active / past_due / demo /
// no_subscription; read_only = payment_failed / trial_ended / cancelled / platform / read_only.
import { useMemo } from "react";

import { useActiveOrgId } from "@/state";

import type { Entitlements, GatedRecord } from "./decide";
import { useGatedState } from "./store";
import { useEntitlements } from "./useEntitlement";

export type OrgStateKind = "normal" | "read_only" | "grace" | "demo";

export type ReadOnlyReason = "payment_failed" | "trial_ended" | "cancelled" | "platform" | "other";

export interface OrgState {
  kind: OrgStateKind;
  /** Why the organisation is read-only (kind "read_only"). */
  readOnlyReason: ReadOnlyReason | null;
  /** Since when it is read-only (ISO), when known. */
  since: string | null;
  /** End of the grace period (kind "grace", ISO). */
  graceUntil: string | null;
  /** Whole days left in the grace period (≥ 0; kind "grace"). */
  graceDaysLeft: number | null;
}

export const NORMAL_ORG_STATE: OrgState = {
  kind: "normal",
  readOnlyReason: null,
  since: null,
  graceUntil: null,
  graceDaysLeft: null,
};

const READ_ONLY_REASONS: readonly ReadOnlyReason[] = [
  "payment_failed",
  "trial_ended",
  "cancelled",
  "platform",
];

const DAY_MS = 24 * 60 * 60 * 1000;

function readOnlyReason(reason: string | undefined): ReadOnlyReason {
  return (READ_ONLY_REASONS as readonly string[]).includes(reason ?? "")
    ? (reason as ReadOnlyReason)
    : "other";
}

/** Pure: the state from the bootstrap (and a read-only 402 newer than it). */
export function orgStateOf(
  data: Entitlements | undefined,
  options: { dataUpdatedAt?: number; readOnly?: GatedRecord | null; now?: number } = {},
): OrgState {
  const now = options.now ?? Date.now();
  const fetchedAt = data ? (options.dataUpdatedAt ?? 0) : -1;
  const refused = options.readOnly && options.readOnly.at > fetchedAt ? options.readOnly : null;
  if (refused) {
    return {
      ...NORMAL_ORG_STATE,
      kind: "read_only",
      readOnlyReason: "other",
      since: new Date(refused.at).toISOString(),
    };
  }
  if (!data) return NORMAL_ORG_STATE;
  if (data.mode === "read_only") {
    return {
      ...NORMAL_ORG_STATE,
      kind: "read_only",
      readOnlyReason: readOnlyReason(data.reason),
      since: data.since ?? null,
    };
  }
  if (data.reason === "past_due" && data.grace_until) {
    const left = Math.max(0, Math.ceil((Date.parse(data.grace_until) - now) / DAY_MS));
    return {
      ...NORMAL_ORG_STATE,
      kind: "grace",
      graceUntil: data.grace_until,
      graceDaysLeft: left,
    };
  }
  if (data.reason === "demo") return { ...NORMAL_ORG_STATE, kind: "demo" };
  return NORMAL_ORG_STATE;
}

/** The active (or given) organisation's state; "normal" while the bootstrap is unknown. */
export function useOrgState(orgId?: string | null): OrgState {
  const active = useActiveOrgId();
  const org = orgId === undefined ? active : orgId;
  const query = useEntitlements(org, { passive: true });
  const readOnly = useGatedState((s) => (org ? s.readOnly[org] : undefined));
  return useMemo(
    () =>
      orgStateOf(query.data, { dataUpdatedAt: query.dataUpdatedAt, readOnly: readOnly ?? null }),
    [query.data, query.dataUpdatedAt, readOnly],
  );
}
