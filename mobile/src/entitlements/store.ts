// Y-01-T37: the 402s of this session, per organisation (memory only — a new session starts from
// the bootstrap). Fed by recordGatedError() wherever a call fails (mutations' onError,
// QueryErrorView callers); read by useEntitlement().
import { useStore } from "zustand";
import { createStore } from "zustand/vanilla";

import { GatedError } from "@/api";
import { registerSignOutHook } from "@/auth/signOutHooks";

import { productOf, type GatedRecord } from "./decide";

export interface GatedState {
  /** organisation → product → the latest refusal */
  refused: Readonly<Record<string, Readonly<Record<string, GatedRecord>>>>;
  /** organisation → the latest "organisation is read-only" refusal */
  readOnly: Readonly<Record<string, GatedRecord>>;
}

const EMPTY: GatedState = { refused: {}, readOnly: {} };

export const gatedStore = createStore<GatedState>(() => EMPTY);

/**
 * Remember a 402 for the organisation. Returns true when `error` was a GatedError (then the
 * caller should also refetch the entitlements: useReportGated() does both).
 */
export function recordGatedError(
  orgId: string | null,
  error: unknown,
  now: number = Date.now(),
): boolean {
  if (!(error instanceof GatedError) || !orgId) return false;
  const record: GatedRecord = {
    feature: error.feature,
    productName: error.productName,
    packages: error.packages,
    at: now,
  };
  if (error.kind === "read_only") {
    gatedStore.setState((s) => ({ readOnly: { ...s.readOnly, [orgId]: record } }));
    return true;
  }
  const product = error.product ?? (error.feature ? productOf(error.feature) : null);
  if (!product) return true;
  gatedStore.setState((s) => ({
    refused: { ...s.refused, [orgId]: { ...s.refused[orgId], [product]: record } },
  }));
  return true;
}

/** Forget the refusals (sign-out, or one organisation's after an upgrade the app was told of). */
export function clearGated(orgId?: string): void {
  if (orgId === undefined) {
    gatedStore.setState(EMPTY, true);
    return;
  }
  gatedStore.setState((s) => {
    const { [orgId]: _refused, ...refused } = s.refused;
    const { [orgId]: _readOnly, ...readOnly } = s.readOnly;
    return { refused, readOnly };
  });
}

export function useGatedState<T>(select: (state: GatedState) => T): T {
  return useStore(gatedStore, select);
}

// Another person may sign in next: nothing of this session's refusals is kept.
registerSignOutHook(() => clearGated());
