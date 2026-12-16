// Y-02-T16…T18: what the invoice editor (create, edit a draft, revise a posted invoice) and the
// approve & send sheet read and write — the web editor's own endpoints; the server computes every
// figure (tax per line from the G-02 place-of-supply rules, totals, revision numbers, AR and tax
// re-posting); the app shows its answers.
//
//   GET  /o/{org}/contacts?role=customer&q=        customer picker
//   POST /o/{org}/contacts                         "New customer" (name, email, province)
//   GET  /o/{org}/inventory/items?sold=true&q=     line editor item search
//   GET  /o/{org}/inventory/prices/resolve         the picked item's description, account, price
//   GET  /o/{org}/accounts?type=revenue            a free line's default account (the web's first)
//   GET  /o/{org}/payment-terms                    due-date chips
//   POST /o/{org}/tax/resolve                      each line's tax code (G-02, the web's resolver)
//   POST /o/{org}/documents/sales/calculate        the totals and tax per component (preview)
//   POST /o/{org}/invoices                         create a draft (send queue "invoice-draft")
//   PATCH /o/{org}/invoices/{id}                   save a draft (version; 409 → reload)
//   POST /o/{org}/invoices/{id}/revisions/preview  what saving a revision posts (confirm sheet)
//   POST /o/{org}/invoices/{id}/revisions          save revision n + 1 (If-Match; 409 → reload)
//   GET  /o/{org}/invoices/{id}/email              the send sheet's recipient and language
//   POST /o/{org}/invoices/{id}/approve            approve and post (balanced JE, server)
//   POST /o/{org}/invoices/{id}/email              send it
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { unwrap, type ApiClient } from "@/api";
import type { components } from "@/api/schema";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";

export type InvoiceBody = components["schemas"]["InvoiceRequest"];
export type InvoiceLineBody = components["schemas"]["InvoiceLineRequest"];
export type RevisionBody = components["schemas"]["RevisionRequest"];
export type DiscountType = "none" | "amount" | "percent";

const none = (...parts: string[]) => userKey("invoice-editor", "none", ...parts);

function cast<T>(value: unknown): T {
  return value as T;
}

function results<T>(body: unknown): T[] {
  const list = (body as { results?: unknown } | null)?.results;
  return Array.isArray(list) ? (list as T[]) : [];
}

export const editorKeys = {
  customers: (org: string, q: string) => orgKey(org, "invoice-editor", "customers", q),
  items: (org: string, q: string) => orgKey(org, "invoice-editor", "items", q),
  revenue: (org: string) => orgKey(org, "invoice-editor", "revenue-accounts"),
  terms: (org: string) => orgKey(org, "invoice-editor", "payment-terms"),
  preview: (org: string, input: string) => orgKey(org, "invoice-editor", "preview", input),
  email: (org: string, id: string) => orgKey(org, "invoices", "email", id),
};

// ---- the form's model ------------------------------------------------------------------------

export interface CustomerChoice {
  id: string;
  name: string;
  email: string;
  province: string;
}

export interface DraftLine {
  /** Local key (a new line) or the server line id. */
  key: string;
  item: { id: string; name: string } | null;
  description: string;
  /** Decimal strings as typed ("2", "1.5"); the server parses them. */
  quantity: string;
  unitPrice: string;
  discountType: DiscountType;
  discountValue: string;
  account: string | null;
  /** The code version the server resolved (G-02) — or the line's own when it was overridden. */
  taxCode: string | null;
  taxOverridden: boolean;
}

export interface InvoiceDraftForm {
  customer: CustomerChoice | null;
  date: string;
  dueDate: string | null;
  terms: string | null;
  reference: string;
  lines: DraftLine[];
}

let lineCounter = 0;
export function newLineKey(): string {
  lineCounter += 1;
  return `new-${Date.now().toString(36)}-${lineCounter}`;
}

export function emptyLine(account: string | null): DraftLine {
  return {
    key: newLineKey(),
    item: null,
    description: "",
    quantity: "1",
    unitPrice: "",
    discountType: "none",
    discountValue: "0",
    account,
    taxCode: null,
    taxOverridden: false,
  };
}

/** A decimal string the server accepts ("1,5" typed on a French keyboard → "1.5"). */
export function decimalText(value: string): string {
  const text = value.trim().replace(/\s/g, "").replace(",", ".");
  return /^-?\d*(\.\d*)?$/.test(text) && text !== "" && text !== "." && text !== "-" ? text : "";
}

/** The request lines (InvoiceRequest / RevisionRequest), tax codes from the preview. */
export function lineBodies(
  lines: readonly DraftLine[],
  codes: Readonly<Record<string, string | null>> = {},
): InvoiceLineBody[] {
  return lines.map((line) => ({
    item: line.item?.id ?? null,
    description: line.description,
    quantity: decimalText(line.quantity) || "0",
    unit_price: decimalText(line.unitPrice) || "0",
    discount_type: line.discountType,
    discount_value: line.discountType === "none" ? "0" : decimalText(line.discountValue) || "0",
    account: line.account,
    tax_code: line.taxOverridden ? line.taxCode : (codes[line.key] ?? line.taxCode),
    tax_overridden: line.taxOverridden,
  }));
}

export function invoiceBody(
  form: InvoiceDraftForm,
  codes: Readonly<Record<string, string | null>>,
  version?: number,
): InvoiceBody {
  return {
    customer: form.customer?.id ?? "",
    date: form.date,
    due_date: form.dueDate,
    terms: form.terms,
    reference: form.reference,
    tax_mode: "exclusive",
    ship_to_country: "",
    ship_to_province: "",
    discount_type: "none",
    discount_value: "0",
    notes: "",
    currency: "",
    lines: lineBodies(form.lines, codes),
    ...(version === undefined ? {} : { version }),
  };
}

// ---- customers -------------------------------------------------------------------------------

export interface ContactSummary {
  id: string;
  number: string;
  display_name: string;
  email: string;
  phone: string;
  province: string;
  city: string;
  currency: string;
  roles: string[];
  status: string;
}

export function toChoice(contact: ContactSummary): CustomerChoice {
  return {
    id: contact.id,
    name: contact.display_name,
    email: contact.email,
    province: contact.province,
  };
}

export function useCustomerSearch(org: string | null, q: string, enabled = true) {
  const api = useApi();
  return useQuery({
    queryKey: org ? editorKeys.customers(org, q) : none("customers"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/contacts", {
          params: {
            path: { org: org as string },
            query: { role: "customer", status: "active", limit: 50, ...(q ? { q } : {}) },
          },
        }),
      ).then((body) => results<ContactSummary>(body)),
    enabled: enabled && !!org,
    staleTime: STALE_TIMES.list,
    placeholderData: keepPreviousData,
  });
}

export interface NewCustomer {
  name: string;
  email: string;
  province: string;
}

export function createCustomer(
  api: ApiClient,
  org: string,
  input: NewCustomer,
): Promise<ContactSummary> {
  const email = input.email.trim();
  return unwrap(
    api.POST("/api/v1/o/{org}/contacts", {
      params: { path: { org } },
      body: {
        display_name: input.name.trim(),
        roles: ["customer"],
        people: email ? [{ email, is_primary: true, include_in_emails: true }] : [],
        addresses: input.province
          ? [{ kind: "billing", country: "CA", province: input.province }]
          : [],
      },
    }),
  ).then((body) => cast<ContactSummary>(body));
}

// ---- items and accounts ----------------------------------------------------------------------

export interface ItemSummary {
  id: string;
  code: string;
  name: string;
  type: string;
  sales_price: string | null;
}

export function useItemSearch(org: string | null, q: string, enabled: boolean) {
  const api = useApi();
  return useQuery({
    queryKey: org ? editorKeys.items(org, q) : none("items"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/inventory/items", {
          params: {
            path: { org: org as string },
            query: { sold: true, status: "active", limit: 30, ...(q ? { q } : {}) },
          },
        }),
      ).then((body) => results<ItemSummary>(body)),
    enabled: enabled && !!org,
    staleTime: STALE_TIMES.list,
    placeholderData: keepPreviousData,
    retry: false,
  });
}

export interface ResolvedItem {
  item: { id: string; code: string; name: string };
  description: string;
  account: { id: string; code: string; name: string } | null;
  tax_code: { id: string; code: string } | null;
  price: { price: string | null; currency: string; source: string; label: string };
}

/** The picked item's line defaults (H-01-T12 price resolver: customer price → lists → base). */
export function resolveItem(
  api: ApiClient,
  org: string,
  query: { item: string; contact: string | null; date: string },
): Promise<ResolvedItem> {
  return unwrap(
    api.GET("/api/v1/o/{org}/inventory/prices/resolve", {
      params: {
        path: { org },
        query: {
          item: query.item,
          side: "sales",
          date: query.date,
          ...(query.contact ? { contact: query.contact } : {}),
        },
      },
    }),
  ).then((body) => cast<ResolvedItem>(body));
}

interface AccountRow {
  id: string;
  code: string;
  name: string;
  type: string;
  has_children?: boolean;
}

/** A free line's account: the first revenue account (the web editor's default). */
export function useDefaultRevenueAccount(org: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: org ? editorKeys.revenue(org) : none("revenue"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/accounts", {
          params: { path: { org: org as string }, query: { type: "revenue", status: "active" } },
        }),
      ).then(
        (body) =>
          results<AccountRow>(body).find((a) => a.type === "revenue" && !a.has_children)?.id ??
          null,
      ),
    enabled: !!org,
    staleTime: STALE_TIMES.reference,
  });
}

// ---- payment terms (due-date chips) ----------------------------------------------------------

export interface PaymentTermRow {
  id: string;
  code: string;
  name: string;
  name_i18n: Record<string, string>;
  terms_type: string;
  days: number;
  status: string;
}

export function usePaymentTerms(org: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: org ? editorKeys.terms(org) : none("terms"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/payment-terms", { params: { path: { org: org as string } } }),
      ).then((body) => results<PaymentTermRow>(body).filter((t) => t.status !== "archived")),
    enabled: !!org,
    staleTime: STALE_TIMES.reference,
  });
}

function lastDay(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

function iso(year: number, month: number, day: number): string {
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

/**
 * The due date a chip shows and sends — the same four rules as the server's resolver
 * (documents.due_dates.due_date, D-01-T07): the date sent is the one shown, never another.
 */
export function dueDateFor(date: string, termsType: string, days: number): string | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
  if (!match || days < 0) return null;
  const [y, m, d] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const next = m === 12 ? [y + 1, 1] : [y, m + 1];
  const dayOf = (year: number, month: number, n: number) =>
    iso(year, month, Math.min(Math.max(n, 1), lastDay(year, month)));
  const plus = (base: Date, n: number) => {
    base.setUTCDate(base.getUTCDate() + n);
    return base.toISOString().slice(0, 10);
  };
  switch (termsType) {
    case "days_after_document":
      return plus(new Date(Date.UTC(y, m - 1, d)), days);
    case "days_after_month_end":
      return plus(new Date(Date.UTC(y, m - 1, lastDay(y, m))), days);
    case "day_of_following_month":
      return dayOf(next[0]!, next[1]!, days);
    case "day_of_current_month": {
      const here = dayOf(y, m, days);
      return here >= date ? here : dayOf(next[0]!, next[1]!, days);
    }
    default:
      return null;
  }
}

// ---- tax preview (G-02 resolve + calculate) --------------------------------------------------

export interface PreviewTotals {
  subtotal: string;
  discount_total: string;
  tax_total: string;
  total: string;
  tax_by_component: { key: string; name: string; amount: string }[];
  lines: { net: string; tax: string }[];
}

export interface TaxPreview extends PreviewTotals {
  /** Line key → the tax code the resolver picked (null: no tax / not resolved). */
  codes: Record<string, string | null>;
  /** Line key → the resolver's code label ("HST ON") for the line row. */
  labels: Record<string, string>;
}

interface ResolvedLine {
  tax_code: { id: string; code: string; name: string } | null;
  province: string;
}

function useDebounced<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

export const PREVIEW_DEBOUNCE_MS = 300;

export async function fetchTaxPreview(
  api: ApiClient,
  org: string,
  input: { date: string; customer: string | null; lines: readonly DraftLine[] },
): Promise<TaxPreview> {
  const codes: Record<string, string | null> = {};
  const labels: Record<string, string> = {};
  const free = input.lines.filter((line) => !line.taxOverridden);
  if (free.length) {
    try {
      const resolved = await unwrap(
        api.POST("/api/v1/o/{org}/tax/resolve", {
          params: { path: { org } },
          body: {
            side: "sales",
            date: input.date,
            contact: input.customer,
            lines: free.map((line) => ({
              account: line.account,
              quantity: "1",
              unit_price: "0",
              discount_type: "none" as const,
              discount_value: "0",
              description: "",
              ...(line.item ? { item: line.item.id } : {}),
            })),
          },
        }),
      );
      const rows = cast<{ lines: ResolvedLine[] }>(resolved).lines ?? [];
      free.forEach((line, index) => {
        const row = rows[index];
        codes[line.key] = row?.tax_code?.id ?? null;
        if (row?.tax_code) labels[line.key] = row.tax_code.code;
      });
    } catch {
      // No resolver for this person (permission): each line keeps its own code.
      for (const line of free) codes[line.key] = line.taxCode;
    }
  }
  const body = lineBodies(input.lines, codes);
  const calculated = cast<PreviewTotals>(
    await unwrap(
      api.POST("/api/v1/o/{org}/documents/sales/calculate", {
        params: { path: { org } },
        body: {
          kind: "invoice",
          date: input.date,
          tax_mode: "exclusive",
          discount_type: "none",
          discount_value: "0",
          contact: input.customer,
          lines: body.map((line) => ({
            account: line.account ?? null,
            quantity: line.quantity,
            unit_price: line.unit_price,
            discount_type: line.discount_type,
            discount_value: line.discount_value,
            tax_code: line.tax_code ?? null,
            description: line.description,
          })),
        },
      }),
    ),
  );
  return { ...calculated, codes, labels };
}

/** The editor's live totals: the server's answer to the latest input (debounced). */
export function useTaxPreview(
  org: string | null,
  input: { date: string; customer: string | null; lines: readonly DraftLine[] },
) {
  const api = useApi();
  const relevant = {
    date: input.date,
    customer: input.customer,
    lines: input.lines.map((l) => ({ ...l, description: "" })),
  };
  const key = JSON.stringify(relevant);
  const debounced = useDebounced(key, PREVIEW_DEBOUNCE_MS);
  const ready = !!org && input.lines.length > 0 && !!input.date;
  const query = useQuery({
    queryKey: org ? editorKeys.preview(org, debounced) : none("preview"),
    queryFn: () => fetchTaxPreview(api, org as string, JSON.parse(debounced) as typeof relevant),
    enabled: ready && debounced === key,
    staleTime: 60_000,
    gcTime: 5 * 60_000,
    placeholderData: keepPreviousData,
    meta: { persist: false },
    retry: false,
  });
  return { ...query, pending: ready && (debounced !== key || query.isFetching) };
}

// ---- drafts ----------------------------------------------------------------------------------

export function createInvoice(
  api: ApiClient,
  org: string,
  body: InvoiceBody,
  headers: Record<string, string>,
): Promise<{ id: string }> {
  return unwrap(
    api.POST("/api/v1/o/{org}/invoices", { params: { path: { org } }, body, headers }),
  ).then((made) => cast<{ id: string }>(made));
}

export function updateDraft(api: ApiClient, org: string, id: string, body: InvoiceBody) {
  return unwrap(
    api.PATCH("/api/v1/o/{org}/invoices/{public_id}", {
      params: { path: { org, public_id: id } },
      body,
    }),
  );
}

// ---- revisions (ADR-0006) --------------------------------------------------------------------

export interface Delta {
  before: string;
  after: string;
  delta: string;
}

export interface RevisionPreview {
  revision: number;
  number_display: string;
  totals: { subtotal: Delta; tax_total: Delta; total: Delta };
  ar: Delta & { customer: { id: string; name: string } };
  tax: { account: string; name: string; role: string; delta: string }[];
  credit_released: string;
  status_after: string;
  late_adjustment: boolean;
}

export function previewRevision(
  api: ApiClient,
  org: string,
  id: string,
  version: number,
  body: RevisionBody,
): Promise<RevisionPreview> {
  return unwrap(
    api.POST("/api/v1/o/{org}/invoices/{public_id}/revisions/preview", {
      params: { path: { org, public_id: id }, header: { "If-Match": `"v${version}"` } },
      body,
    }),
  ).then((answer) => cast<RevisionPreview>(answer));
}

export function saveRevision(
  api: ApiClient,
  org: string,
  id: string,
  version: number,
  body: RevisionBody,
): Promise<{ revision: { number_display: string; revision: number } }> {
  return unwrap(
    api.POST("/api/v1/o/{org}/invoices/{public_id}/revisions", {
      params: { path: { org, public_id: id }, header: { "If-Match": `"v${version}"` } },
      body,
    }),
  ).then((answer) => cast<{ revision: { number_display: string; revision: number } }>(answer));
}

// ---- approve & send --------------------------------------------------------------------------

export interface EmailDefaults {
  to: string[];
  subject: string;
  message: string;
  language: string;
  languages: string[];
  sendable: boolean;
}

export function fetchEmailDefaults(
  api: ApiClient,
  org: string,
  id: string,
  language: string | null,
): Promise<EmailDefaults> {
  return unwrap(
    api.GET("/api/v1/o/{org}/invoices/{public_id}/email", {
      params: {
        path: { org, public_id: id },
        ...(language ? { query: { language: language as "en-ca" | "fr-ca" } } : {}),
      },
    }),
  ).then((body) => cast<EmailDefaults>(body));
}

/** The send sheet's recipient and language (X-02: a picked language re-drafts the email). */
export function useEmailDefaults(
  org: string | null,
  id: string | null,
  language: string | null,
  enabled: boolean,
) {
  const api = useApi();
  return useQuery({
    queryKey: org && id ? [...editorKeys.email(org, id), language ?? ""] : none("email"),
    queryFn: () => fetchEmailDefaults(api, org as string, id as string, language),
    enabled: enabled && !!org && !!id,
    staleTime: 0,
    gcTime: 0,
    meta: { persist: false },
    placeholderData: keepPreviousData,
  });
}

export function approveInvoice(api: ApiClient, org: string, id: string) {
  return unwrap(
    api.POST("/api/v1/o/{org}/invoices/{public_id}/approve", {
      params: { path: { org, public_id: id } },
    }),
  ).then((body) => cast<{ status: string; number: string; number_display: string }>(body));
}

export function emailInvoice(
  api: ApiClient,
  org: string,
  id: string,
  email: Pick<EmailDefaults, "to" | "subject" | "message" | "language">,
) {
  return unwrap(
    api.POST("/api/v1/o/{org}/invoices/{public_id}/email", {
      params: { path: { org, public_id: id } },
      body: {
        to: email.to,
        subject: email.subject,
        message: email.message,
        language: email.language as components["schemas"]["InvoiceSendRequest"]["language"],
      },
    }),
  );
}
