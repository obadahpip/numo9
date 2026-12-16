// Y-02-T12…T21: the invoice screens' data — the web app's own endpoints (the internal API), so
// the counts, statuses, revision numbers and amounts are the web's. The server computes every
// figure (totals, tax, revisions, eligibility); the app only shows them.
//
//   GET  /o/{org}/invoices                      list + tab counts (lists.SalesListQuery)
//   GET  /o/{org}/invoices/{id}                 detail at the current revision (+ ETag version)
//   GET  /o/{org}/invoices/{id}/revisions       101 · 101-1 · 101-2 (ADR-0006)
//   GET  /o/{org}/invoices/{id}/revisions/{n}/diff
//   GET  /o/{org}/invoices/{id}/pdf[?revision=n] the stamped PDF (pdf.ts)
//   GET  /o/{org}/invoices/{id}/online-payments  the chain pay link (P-02 / D-08)
//   POST /o/{org}/invoices/{id}/online-payments/links/chain
//   GET  /o/{org}/invoices/{id}/reminders        eligibility + log (D-07)
//   POST /o/{org}/invoices/{id}/reminders/send   preview (dry_run) / send a reminder now
//   GET  /o/{org}/my-permissions                 which actions to show
import { useMyPermissions as useShellPermissions } from "@/features/shell/permissions";
import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type InfiniteData,
} from "@tanstack/react-query";

import { unwrap, type ApiClient } from "@/api";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";

// ---- shapes (the endpoints answer untyped objects in the OpenAPI document) -----------------

export type InvoiceStatus =
  "draft" | "awaiting_approval" | "approved" | "sent" | "partially_paid" | "paid" | "void";

/** The list's filters: the web tabs plus Revised (current revision ≥ 1). */
export const LIST_TABS = [
  "all",
  "draft",
  "awaiting_payment",
  "overdue",
  "paid",
  "revised",
] as const;
export type ListTab = (typeof LIST_TABS)[number];

export interface InvoiceRow {
  kind: "invoice";
  id: string;
  number: string;
  number_display: string;
  revision: number | null;
  revised: boolean;
  overdue: boolean;
  status: InvoiceStatus;
  status_label: string;
  customer: { id: string; name: string };
  reference: string;
  date: string;
  due_date: string | null;
  total: string;
  amount_paid: string;
  amount_due: string;
  currency: string;
}

export interface TabCount {
  key: string;
  label: string;
  count: number | null;
  amount: string | null;
  gated: boolean;
}

export interface InvoiceListPage {
  count: number;
  page: number;
  pages: number;
  page_size: number;
  tab: string;
  as_of: string;
  tabs: TabCount[];
  results: InvoiceRow[];
}

export interface InvoiceLine {
  id: string;
  position: number;
  item: { id: string; name: string } | null;
  description: string;
  quantity: string;
  unit_price: string;
  discount_type: string;
  discount_value: string;
  tax_code: { id: string; code: string } | null;
  /** The line's revenue account (Y-02-T18: the edit form sends it back). */
  account?: { id: string; code: string; name: string } | null;
  tax_overridden?: boolean;
  net: string;
  tax_amount: string;
  amount: string;
}

export interface InvoicePayment {
  kind: "payment" | "credit" | "credit_note";
  id: string;
  date: string;
  reference: string;
  amount: string;
  discount: string;
}

export interface InvoiceDetail extends Omit<InvoiceRow, "kind" | "revised" | "overdue"> {
  version: number;
  subtotal: string;
  discount_total: string;
  tax_total: string;
  tax_mode: string;
  notes: string;
  submitted_at: string | null;
  approved_at: string | null;
  approved_by: string;
  sent_at: string | null;
  voided_at: string | null;
  pdf: string;
  lines: InvoiceLine[];
  taxes: { key: string; name: string; amount: string }[];
  payments: InvoicePayment[];
  disputed: boolean;
}

export interface RevisionRow {
  id: string;
  revision: number;
  number_display: string;
  current: boolean;
  total: string;
  tax_total: string;
  reason: string;
  created_at: string;
  created_by: string;
  issued_on: string;
  superseded_at: string | null;
}

export interface RevisionList {
  invoice: string;
  number: string;
  version: number;
  current: number | null;
  revisions: RevisionRow[];
}

export type DiffValue = string | number | boolean | null;
export interface DiffLine {
  line: number;
  change: "added" | "removed" | "changed";
  before: Record<string, DiffValue> | null;
  after: Record<string, DiffValue> | null;
}
export interface Delta {
  before: string;
  after: string;
  delta: string;
}
export interface RevisionDiff {
  revision: number;
  number_display: string;
  against: number | null;
  against_number: string | null;
  header: Record<string, { before: DiffValue; after: DiffValue }>;
  lines: DiffLine[];
  taxes: Record<string, { before: DiffValue; after: DiffValue; name: string }>;
  totals: { total: Delta; tax_total: Delta };
}

export type ChainStatus = "active" | "unavailable" | "none" | "not_included" | "paid" | "revoked";
export interface OnlinePayments {
  available: boolean;
  chain: { status: ChainStatus; url: string | null; views: number; id?: string };
}

export interface ReminderLogRow {
  id: string;
  offset_days: number;
  status: string;
  reason: string;
  recipients: string[];
  at: string;
}
export interface InvoiceReminders {
  paused: boolean;
  disputed: boolean;
  eligible: boolean;
  reason: string;
  amount_due: string;
  log: ReminderLogRow[];
}

export interface ReminderPreview {
  eligible: boolean;
  reason: string;
  number: string;
  amount_due: string;
  template: string;
  offset_days: number;
  language: string;
  to: string[];
  subject: string;
  text: string;
}

// ---- keys ------------------------------------------------------------------------------------

export const invoiceKeys = {
  all: (org: string) => orgKey(org, "invoices"),
  list: (org: string, tab: ListTab, q: string) => orgKey(org, "invoices", "list", tab, q),
  detail: (org: string, id: string) => orgKey(org, "invoices", "detail", id),
  revisions: (org: string, id: string) => orgKey(org, "invoices", "revisions", id),
  diff: (org: string, id: string, revision: number) =>
    orgKey(org, "invoices", "diff", id, revision),
  online: (org: string, id: string) => orgKey(org, "invoices", "online", id),
  reminders: (org: string, id: string) => orgKey(org, "invoices", "reminders", id),
  reminderPreview: (org: string, id: string) => orgKey(org, "invoices", "reminder-preview", id),
  permissions: (org: string) => orgKey(org, "my-permissions"),
};

const PAGE_SIZE = 50;
const none = (...parts: string[]) => userKey("invoices", "none", ...parts);

function cast<T>(value: unknown): T {
  return value as T;
}

// ---- reads -----------------------------------------------------------------------------------

export function fetchInvoicePage(
  api: ApiClient,
  org: string,
  tab: ListTab,
  q: string,
  page: number,
): Promise<InvoiceListPage> {
  return unwrap(
    api.GET("/api/v1/o/{org}/invoices", {
      params: {
        path: { org },
        query: { tab, page, page_size: PAGE_SIZE, ...(q ? { q } : {}) },
      },
    }),
  ).then((body) => cast<InvoiceListPage>(body));
}

/** The list of one filter, 50 a page (infinite scroll), searched by `q` on the server. */
export function useInvoiceList(org: string | null, tab: ListTab, q: string) {
  const api = useApi();
  return useInfiniteQuery<
    InvoiceListPage,
    Error,
    InfiniteData<InvoiceListPage, number>,
    readonly unknown[],
    number
  >({
    queryKey: org ? invoiceKeys.list(org, tab, q) : none("list"),
    queryFn: ({ pageParam }) => fetchInvoicePage(api, org as string, tab, q, pageParam),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page < last.pages ? last.page + 1 : undefined),
    enabled: !!org,
    staleTime: STALE_TIMES.list,
  });
}

export function useInvoice(
  org: string | null,
  id: string | null,
  options: { alwaysRefetch?: boolean } = {},
) {
  const api = useApi();
  return useQuery({
    // A link that named a revision must never show cached data (Y-02-T15): fetch again.
    ...(options.alwaysRefetch ? { refetchOnMount: "always" as const } : {}),
    queryKey: org && id ? invoiceKeys.detail(org, id) : none("detail"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/invoices/{public_id}", {
          params: { path: { org: org as string, public_id: id as string } },
        }),
      ).then((body) => cast<InvoiceDetail>(body)),
    enabled: !!org && !!id,
    staleTime: STALE_TIMES.detail,
  });
}

export function useRevisions(org: string | null, id: string | null, enabled = true) {
  const api = useApi();
  return useQuery({
    queryKey: org && id ? invoiceKeys.revisions(org, id) : none("revisions"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/invoices/{public_id}/revisions", {
          params: { path: { org: org as string, public_id: id as string } },
        }),
      ).then((body) => cast<RevisionList>(body)),
    enabled: enabled && !!org && !!id,
    staleTime: STALE_TIMES.detail,
  });
}

export function useRevisionDiff(org: string | null, id: string | null, revision: number | null) {
  const api = useApi();
  return useQuery({
    queryKey: org && id && revision !== null ? invoiceKeys.diff(org, id, revision) : none("diff"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/invoices/{public_id}/revisions/{revision}/diff", {
          params: {
            path: { org: org as string, public_id: id as string, revision: revision as number },
          },
        }),
      ).then((body) => cast<RevisionDiff>(body)),
    // A revision's diff never changes (snapshots are immutable).
    enabled: !!org && !!id && revision !== null && revision > 0,
    staleTime: STALE_TIMES.document,
  });
}

export function useOnlinePayments(org: string | null, id: string | null, enabled = true) {
  const api = useApi();
  return useQuery({
    queryKey: org && id ? invoiceKeys.online(org, id) : none("online"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/invoices/{public_id}/online-payments", {
          params: { path: { org: org as string, public_id: id as string } },
        }),
      ).then((body) => cast<OnlinePayments>(body)),
    enabled: enabled && !!org && !!id,
    staleTime: STALE_TIMES.detail,
    // The pay link URL is a credential-like link: keep it off the disk cache.
    meta: { persist: false },
  });
}

export function useCreateChainLink(org: string | null, id: string | null) {
  const api = useApi();
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/o/{org}/invoices/{public_id}/online-payments/links/chain", {
          params: { path: { org: org as string, public_id: id as string } },
        }),
      ).then((body) => cast<OnlinePayments>(body)),
    onSuccess: (body) => {
      if (org && id) client.setQueryData(invoiceKeys.online(org, id), body);
    },
  });
}

export function useInvoiceReminders(org: string | null, id: string | null, enabled = true) {
  const api = useApi();
  return useQuery({
    queryKey: org && id ? invoiceKeys.reminders(org, id) : none("reminders"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/invoices/{public_id}/reminders", {
          params: { path: { org: org as string, public_id: id as string } },
        }),
      ).then((body) => cast<InvoiceReminders>(body)),
    enabled: enabled && !!org && !!id,
    staleTime: STALE_TIMES.detail,
  });
}

export function useReminderPreview(org: string | null, id: string | null, enabled: boolean) {
  const api = useApi();
  return useQuery({
    queryKey: org && id ? invoiceKeys.reminderPreview(org, id) : none("reminder-preview"),
    queryFn: () =>
      unwrap(
        api.POST("/api/v1/o/{org}/invoices/{public_id}/reminders/send", {
          params: { path: { org: org as string, public_id: id as string } },
          body: { language: "", dry_run: true },
        }),
      ).then((body) => cast<ReminderPreview>(body)),
    enabled: enabled && !!org && !!id,
    staleTime: 0,
    gcTime: 0,
    meta: { persist: false },
  });
}

export function useSendReminder(org: string | null, id: string | null) {
  const api = useApi();
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/o/{org}/invoices/{public_id}/reminders/send", {
          params: { path: { org: org as string, public_id: id as string } },
          body: { language: "", dry_run: false },
        }),
      ).then((body) => cast<{ log: ReminderLogRow; reminders: InvoiceReminders }>(body)),
    onSuccess: (body) => {
      if (org && id) client.setQueryData(invoiceKeys.reminders(org, id), body.reminders);
    },
  });
}

/**
 * The signed-in person's permissions here (A-03-T11): the action bar shows only what works.
 * One cache entry for the whole app — the shell's `useMyPermissions` (same query key).
 */
export function useMyPermissions(org: string | null): { data: ReadonlySet<string> | undefined } {
  const permissions = useShellPermissions(org);
  return { data: permissions ?? undefined };
}

export const PERMISSIONS = {
  view: "sales.invoices.view",
  write: "sales.invoices.write",
  approve: "sales.invoices.approve",
  send: "sales.invoices.send",
} as const;

/** The PDF of the invoice (the current revision, or `revision` as issued — stamped "Revision n of
 * invoice 101", a superseded one watermarked "Superseded"), as bytes for the device file. */
export function fetchInvoicePdf(
  api: ApiClient,
  org: string,
  id: string,
  revision: number | null,
): Promise<ArrayBuffer> {
  return unwrap(
    api.GET("/api/v1/o/{org}/invoices/{public_id}/pdf", {
      params: {
        path: { org, public_id: id },
        ...(revision === null ? {} : { query: { revision } }),
      },
      parseAs: "arrayBuffer",
    }),
  ).then((body) => cast<ArrayBuffer>(body));
}
