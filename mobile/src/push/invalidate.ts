// Y-02-T51: push-triggered cache invalidation. A push about a record that changed
// (`invoice.revised`, `payment.received`, `bill.approved`, the employee's leave decisions…)
// invalidates the matching organisation-scoped queries — received in the foreground, tapped, or
// delivered while the app was in the background (checked when the app returns to the
// foreground: the notifications still in the tray) — so the screen shows the new revision without
// a manual refresh. Every push also refreshes the notifications centre and the bell's count.
//
// Query-key convention for feature screens (orgKey(org, <first part>, …)): invoices "invoices",
// customer payments "payments", the approvals inbox and bill / claim records "approvals" (bills
// opened elsewhere "bills"), sales overview "sales", customer cards "contacts", bank accounts
// "banking", the owner Home "mobile" "home", Needs-you "mobile" "needs-you", the employee's own
// records "me" "employee" …. src/push/__tests__/screenKeys.test.tsx proves it on the real screens. A prefix invalidates every query under it (TanStack partial match).
import { useQueryClient, type QueryClient, type QueryKey } from "@tanstack/react-query";
import * as Notifications from "expo-notifications";
import { useEffect, useRef } from "react";
import { AppState } from "react-native";

import { orgKey } from "@/query";
import { getActiveOrgId } from "@/state";

import { pushData, type PushData } from "./push";

type Prefix = readonly string[];

const HOME: Prefix = ["mobile", "home"];
const NEEDS_YOU: Prefix = ["mobile", "needs-you"];

/** Push event → the organisation-scoped key prefixes it makes stale. */
export const PUSH_INVALIDATIONS: Readonly<Record<string, readonly Prefix[]>> = {
  "invoice.revised": [["invoices"], ["sales"], HOME, NEEDS_YOU],
  // A payment also moves the customer's balance (contact card) and the bank register.
  "payment.received": [
    ["invoices"],
    ["payments"],
    ["sales"],
    ["contacts"],
    ["banking"],
    HOME,
    NEEDS_YOU,
  ],
  "bill.approved": [["bills"], ["approvals"], HOME, NEEDS_YOU],
  // The employee's own records (Y-03): a leave decision, a published pay stub.
  "leave.request_approved": [
    ["me", "employee", "leave"],
    ["me", "employee"],
  ],
  "leave.request_declined": [
    ["me", "employee", "leave"],
    ["me", "employee"],
  ],
  "payroll.stub_published": [
    ["me", "employee", "pay-stubs"],
    ["me", "employee"],
  ],
};

/** Refreshed on every push of the organisation (the bell, the centre). */
const ALWAYS: readonly Prefix[] = [["notifications"]];

/** The prefixes of `event` — exact, or a namespaced form ("sales.invoice.revised"). */
export function prefixesFor(event: string | undefined): readonly Prefix[] {
  if (!event) return [];
  const exact = PUSH_INVALIDATIONS[event];
  if (exact) return exact;
  const match = Object.keys(PUSH_INVALIDATIONS).find((name) => event.endsWith(`.${name}`));
  return match ? (PUSH_INVALIDATIONS[match] ?? []) : [];
}

/** The query keys a push makes stale (organisation from the payload, else the active one). */
export function pushQueryKeys(data: PushData, activeOrgId: string | null): QueryKey[] {
  const org = data.organisation ?? activeOrgId;
  if (!org) return [];
  return [...ALWAYS, ...prefixesFor(data.event)].map((prefix) => orgKey(org, ...prefix));
}

/** Invalidate (refetch the active ones of) every query the push concerns. */
export async function invalidateForPush(
  client: QueryClient,
  data: PushData,
  activeOrgId: string | null,
): Promise<void> {
  await Promise.all(
    pushQueryKeys(data, activeOrgId).map((queryKey) => client.invalidateQueries({ queryKey })),
  );
}

// ---- pushes delivered while the app was in the background ---------------------------------------

const handled = new Set<string>();
const HANDLED_MAX = 200;

/** Remember a push (by tag) so the foreground check doesn't apply it twice. True if new. */
export function markPushHandled(data: PushData): boolean {
  if (!data.tag) return true;
  if (handled.has(data.tag)) return false;
  handled.add(data.tag);
  if (handled.size > HANDLED_MAX) {
    const oldest = handled.values().next().value;
    if (oldest !== undefined) handled.delete(oldest);
  }
  return true;
}

/** Test-only. */
export function resetHandledPushes(): void {
  handled.clear();
}

/**
 * Keep the query cache in step with the pushes (mounted once by PushRuntime): a push received in
 * the foreground or tapped, and — when the app returns to the foreground — the pushes still in
 * the tray (delivered while it was in the background). Each push (by tag) is applied once.
 */
export function usePushCacheSync(enabled: boolean): void {
  const client = useQueryClient();
  const enabledRef = useRef(enabled);
  useEffect(() => {
    enabledRef.current = enabled;
  }, [enabled]);

  useEffect(() => {
    const apply = (value: unknown) => {
      if (!enabledRef.current) return;
      const data = pushData(value);
      if (markPushHandled(data)) void invalidateForPush(client, data, getActiveOrgId());
    };
    const received = Notifications.addNotificationReceivedListener((n) =>
      apply(n.request.content.data),
    );
    const tapped = Notifications.addNotificationResponseReceivedListener((r) =>
      apply(r.notification.request.content.data),
    );
    const foreground = AppState.addEventListener("change", (state) => {
      if (state !== "active" || !enabledRef.current) return;
      void (async () => {
        try {
          const presented = (await Notifications.getPresentedNotificationsAsync?.()) ?? [];
          for (const n of presented) apply(n.request.content.data);
        } catch {
          // The tray can't be read: the queries' own stale times catch up.
        }
      })();
    });
    return () => {
      received.remove();
      tapped.remove();
      foreground.remove();
    };
  }, [client]);
}
