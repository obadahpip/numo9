// Y-02-T22: quotes, read-only — the web's own endpoints (D-02-T11), so the statuses and their
// counts are the web list's (the same `quotes.status_counts` behind the tabs and the overview).
//
//   GET /o/{org}/quotes?tab=&q=&page=   list (50 a page) + `tabs` counts
//   GET /o/{org}/quotes/{id}            detail (lines, totals, acceptance, invoice)
import { useInfiniteQuery, useQuery, type InfiniteData } from "@tanstack/react-query";

import { unwrap } from "@/api";
import { useT } from "@/i18n";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";
import type { StatusTone } from "@/ui";

/** The web list's tabs (sales.quotes.tab): Sent counts sent and viewed quotes. */
export const QUOTE_TABS = [
  "all",
  "draft",
  "sent",
  "accepted",
  "declined",
  "expired",
  "invoiced",
] as const;
export type QuoteTab = (typeof QUOTE_TABS)[number];

export type QuoteStatus =
  "draft" | "sent" | "viewed" | "accepted" | "declined" | "expired" | "invoiced";

export interface QuoteRow {
  id: string;
  number: string;
  status: QuoteStatus;
  status_label: string;
  title: string;
  customer: { id: string; name: string };
  reference: string;
  date: string;
  expiry_date: string;
  total: string;
}

export interface QuoteListPage {
  count: number;
  page: number;
  pages: number;
  counts: Record<string, number>;
  tabs: Record<string, number>;
  results: QuoteRow[];
}

export interface QuoteLine {
  id: string;
  position: number;
  item: { id: string; name: string } | null;
  description: string;
  quantity: string;
  unit_price: string;
  tax_code: { id: string; code: string } | null;
  net: string;
  amount: string;
  is_optional: boolean;
  alternative_group: string;
  selected: boolean | null;
  counted: boolean;
}

export interface QuoteDetail extends QuoteRow {
  summary: string;
  currency: string;
  subtotal: string;
  discount_total: string;
  tax_total: string;
  notes: string;
  sent_at: string | null;
  viewed_at: string | null;
  accepted_at: string | null;
  declined_at: string | null;
  decline_reason: string;
  expired_at: string | null;
  invoiced_at: string | null;
  invoice: { id: string; number: string } | null;
  superseded_by: { id: string; number: string } | null;
  acceptance: { typed_name: string; accepted_at: string; signed: boolean } | null;
  lines: QuoteLine[];
}

export const quoteKeys = {
  list: (org: string, tab: QuoteTab, q: string) => orgKey(org, "quotes", "list", tab, q),
  detail: (org: string, id: string) => orgKey(org, "quotes", "detail", id),
};

const none = (...parts: string[]) => userKey("quotes", "none", ...parts);

export function useQuoteList(org: string | null, tab: QuoteTab, q: string) {
  const api = useApi();
  return useInfiniteQuery<
    QuoteListPage,
    Error,
    InfiniteData<QuoteListPage, number>,
    readonly unknown[],
    number
  >({
    queryKey: org ? quoteKeys.list(org, tab, q) : none("list"),
    queryFn: ({ pageParam }) =>
      unwrap(
        api.GET("/api/v1/o/{org}/quotes", {
          params: {
            path: { org: org as string },
            query: { tab, page: pageParam, ...(q ? { q } : {}) },
          },
        }),
      ).then((body) => body as unknown as QuoteListPage),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page < last.pages ? last.page + 1 : undefined),
    enabled: !!org,
    staleTime: STALE_TIMES.list,
  });
}

export function useQuote(org: string | null, id: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: org && id ? quoteKeys.detail(org, id) : none("detail"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/quotes/{public_id}", {
          params: { path: { org: org as string, public_id: id as string } },
        }),
      ).then((body) => body as unknown as QuoteDetail),
    enabled: !!org && !!id,
    staleTime: STALE_TIMES.detail,
  });
}

const TONES: Record<QuoteStatus, StatusTone> = {
  draft: "neutral",
  sent: "info",
  viewed: "info",
  accepted: "success",
  declined: "danger",
  expired: "warning",
  invoiced: "success",
};

/** Status → the web's label (`sales.quote.status.*`, the web catalogue's own) and a tone. */
export function useQuoteStatus() {
  const t = useT("sales.quote.status");
  return (status: string): { label: string; tone: StatusTone } =>
    status in TONES
      ? { label: t(status), tone: TONES[status as QuoteStatus] }
      : { label: status, tone: "neutral" };
}
