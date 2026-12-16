// Y-02-T07: the Needs-you list (GET /api/v1/mobile/needs-you — the server orders it and keeps only
// what the person may act on) and the local snooze: "Snooze 1 day" hides an item on THIS phone
// for 24 hours, per signed-in person and organisation (plain MMKV `numo9.state`, key
// `mobileHome.snooze`). Nothing is sent to the server; the item comes back by itself.
import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { create } from "zustand";
import { createJSONStorage, persist, type StateStorage } from "zustand/middleware";

import { unwrap, type Schema } from "@/api";
import { currentUserId, orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";
import { stateStorage } from "@/storage";

export type NeedsYouItem = Schema<"MobileNeedsYouItem">;
export type NeedsYouType = NeedsYouItem["type"];

/** Server priority order (tax due first). */
export const NEEDS_YOU_TYPES: readonly NeedsYouType[] = [
  "tax_due",
  "bill_approval",
  "expense_claim_approval",
  "invoice_revised",
  "capture_review",
];

/** Types whose swipe-right is "Approve" (opens the confirm sheet, never approves directly). */
export const APPROVABLE: ReadonlySet<NeedsYouType> = new Set([
  "bill_approval",
  "expense_claim_approval",
]);

export const SNOOZE_MS = 24 * 60 * 60 * 1000;

export const needsYouKey = (orgId: string) => orgKey(orgId, "mobile", "needs-you");

export function useNeedsYou(orgId: string | null, enabled = true) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? needsYouKey(orgId) : userKey("mobile", "needs-you", "none"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/mobile/needs-you", {
          params: { header: { "X-Numo9-Org": orgId as string } },
        }),
      ),
    enabled: !!orgId && enabled,
    staleTime: STALE_TIMES.live,
  });
}

export const itemKey = (item: Pick<NeedsYouItem, "type" | "id">) => `${item.type}:${item.id}`;

interface SnoozeState {
  /** `<user>:<org>` → item key → snoozed until (epoch ms). */
  snoozed: Record<string, Record<string, number>>;
  snooze: (scope: string, key: string, until: number) => void;
  unsnooze: (scope: string, key: string) => void;
  clear: () => void;
}

const storage: StateStorage = {
  getItem: (name) => stateStorage().getString(name) ?? null,
  setItem: (name, value) => stateStorage().set(name, value),
  removeItem: (name) => {
    stateStorage().remove(name);
  },
};

export const SNOOZE_STORE_KEY = "mobileHome.snooze";

export const useSnoozeStore = create<SnoozeState>()(
  persist(
    (set) => ({
      snoozed: {},
      snooze: (scope, key, until) =>
        set((state) => {
          const now = Date.now();
          // Drop expired entries while writing (the store never grows without bound).
          const kept = Object.fromEntries(
            Object.entries(state.snoozed[scope] ?? {}).filter(([, at]) => at > now),
          );
          return { snoozed: { ...state.snoozed, [scope]: { ...kept, [key]: until } } };
        }),
      unsnooze: (scope, key) =>
        set((state) => {
          const { [key]: _gone, ...rest } = state.snoozed[scope] ?? {};
          return { snoozed: { ...state.snoozed, [scope]: rest } };
        }),
      clear: () => set({ snoozed: {} }),
    }),
    {
      name: SNOOZE_STORE_KEY,
      version: 1,
      storage: createJSONStorage(() => storage),
      partialize: ({ snoozed }) => ({ snoozed }),
    },
  ),
);

export const snoozeScope = (orgId: string) => `${currentUserId()}:${orgId}`;

/** The items not snoozed right now (`now` for tests). */
export function visibleItems(
  items: readonly NeedsYouItem[],
  snoozed: Record<string, number> | undefined,
  now: number = Date.now(),
): NeedsYouItem[] {
  if (!snoozed) return [...items];
  return items.filter((item) => !((snoozed[itemKey(item)] ?? 0) > now));
}

export function useVisibleNeedsYou(
  orgId: string | null,
  items: readonly NeedsYouItem[] | undefined,
): NeedsYouItem[] {
  const scoped = useSnoozeStore((s) => (orgId ? s.snoozed[snoozeScope(orgId)] : undefined));
  return useMemo(() => visibleItems(items ?? [], scoped), [items, scoped]);
}

export function useSnooze(orgId: string | null) {
  const snooze = useSnoozeStore((s) => s.snooze);
  const unsnooze = useSnoozeStore((s) => s.unsnooze);
  return useMemo(
    () => ({
      snooze: (item: NeedsYouItem) =>
        orgId ? snooze(snoozeScope(orgId), itemKey(item), Date.now() + SNOOZE_MS) : undefined,
      undo: (item: NeedsYouItem) =>
        orgId ? unsnooze(snoozeScope(orgId), itemKey(item)) : undefined,
    }),
    [orgId, snooze, unsnooze],
  );
}

/** Group items by type, in priority order, keeping the server's order inside each group. */
export function groupNeedsYou(
  items: readonly NeedsYouItem[],
): { type: NeedsYouType; items: NeedsYouItem[] }[] {
  return NEEDS_YOU_TYPES.map((type) => ({
    type,
    items: items.filter((i) => i.type === type),
  })).filter((g) => g.items.length > 0);
}

/** The app route of an item's deep link (`/org/<org>/<kind>/<id>`). */
export function itemRoute(item: NeedsYouItem): string {
  return item.deep_link;
}
