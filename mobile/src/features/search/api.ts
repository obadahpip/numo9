// Y-02-T43: global search — GET /api/v1/o/{org}/search?q= (A-09): the organisation's records
// (journals by number, narration and line descriptions — gap 52 —, accounts, contacts, invoices,
// bills…) and the settings pages, filtered by the person's permissions, gated ones locked.
import { useQuery } from "@tanstack/react-query";

import { unwrap, type Schema } from "@/api";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";

export type SearchResult = Schema<"SearchResult">;
export type RecordResult = Schema<"RecordResult">;
export type StaticResult = Schema<"StaticResult">;

export const MIN_QUERY = 2;
export const searchKey = (org: string, q: string) => orgKey(org, "search", q);

/** The result groups, in the order shown. */
export type GroupKey =
  "journals" | "accounts" | "contacts" | "invoices" | "bills" | "other" | "settings";

export const GROUP_ORDER: readonly GroupKey[] = [
  "journals",
  "accounts",
  "contacts",
  "invoices",
  "bills",
  "other",
  "settings",
];

/** Record type (the backend's model label) → group. */
const TYPE_GROUPS: Readonly<Record<string, GroupKey>> = {
  "ledger.journalentry": "journals",
  "ledger.account": "accounts",
  "contacts.contact": "contacts",
  "sales.invoice": "invoices",
  "purchases.bill": "bills",
};

export interface ResultItem {
  key: string;
  title: string;
  subtitle: string;
  code: string;
  amount: string | null;
  url: string;
  locked: boolean;
  reason: string;
}

export function groupResults(result: SearchResult): [GroupKey, ResultItem[]][] {
  const groups = new Map<GroupKey, ResultItem[]>();
  const push = (group: GroupKey, item: ResultItem) => {
    const list = groups.get(group) ?? [];
    list.push(item);
    groups.set(group, list);
  };
  for (const r of result.records) {
    push(TYPE_GROUPS[r.type] ?? "other", {
      key: `${r.type}:${r.id}`,
      title: r.title,
      subtitle: r.subtitle,
      code: r.code,
      amount: r.amount ?? null,
      url: r.url,
      locked: r.locked,
      reason: r.reason,
    });
  }
  for (const s of result.settings) {
    push("settings", {
      key: `settings:${s.key}`,
      title: s.title,
      subtitle: "",
      code: "",
      amount: null,
      url: s.url,
      locked: s.locked,
      reason: s.reason,
    });
  }
  return GROUP_ORDER.flatMap((g) => {
    const items = groups.get(g);
    return items && items.length > 0 ? [[g, items] as [GroupKey, ResultItem[]]] : [];
  });
}

export function useSearch(org: string | null, q: string, enabled: boolean) {
  const api = useApi();
  const query = q.trim();
  return useQuery({
    queryKey: org ? searchKey(org, query) : userKey("search", "none"),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/o/{org}/search", {
          params: { path: { org: org as string }, query: { q: query } },
          signal,
        }),
      ),
    enabled: enabled && !!org && query.length >= MIN_QUERY,
    staleTime: STALE_TIMES.list,
    meta: { persist: false },
  });
}
