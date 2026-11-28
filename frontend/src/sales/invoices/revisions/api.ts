/**
 * Invoice revisions API client (D-03b-T16 → the UI of T18–T22):
 * `/api/v1/o/<org>/invoices/<id>/revisions…`. A revision is saved — and previewed — against the
 * invoice `version` the editor opened, sent as `If-Match: "v<version>"`: someone else saved first
 * → 409 `sales.revision.conflict` with the current `version`.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { Invoice, InvoiceLineInput, InvoiceStatus, Refusal, TaxMode } from "../api";

export interface JournalRef {
  id: string;
  number: string;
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
  journal_reversal: JournalRef | null;
  journal_post: JournalRef | null;
  url: string;
}

export interface RevisionList {
  invoice: string;
  number: string;
  version: number;
  current: number | null;
  /** Newest first. */
  revisions: RevisionRow[];
}

/** What the editor sends: the whole form (what is left out keeps the current revision's). */
export interface RevisionInput {
  reason: string;
  late_adjustment?: boolean;
  customer?: string;
  date?: string;
  due_date?: string | null;
  reference?: string;
  tax_mode?: TaxMode;
  notes?: string;
  lines?: InvoiceLineInput[];
}

export interface Delta {
  before: string;
  after: string;
  delta: string;
}

/** The figures saving would post (the revision run and rolled back, D-03b-T19). */
export interface RevisionPreview {
  revision: number;
  number_display: string;
  totals: { subtotal: Delta; tax_total: Delta; total: Delta };
  ar: Delta & { customer: { id: string; name: string } };
  tax: { account: string; name: string; role: string; delta: string }[];
  journals: {
    reverses: JournalRef | null;
    posts: {
      number: string;
      lines: {
        account: string;
        name: string;
        debit: string;
        credit: string;
        description: string;
      }[];
    };
  };
  credit_released: string;
  status_after: InvoiceStatus;
  late_adjustment: boolean;
  changes: Record<string, [unknown, unknown]>;
}

export interface DiffLine {
  description?: string;
  quantity?: string;
  unit?: string;
  discount_percent?: string;
  tax_code?: string;
  amount?: string;
}

export interface RevisionDiff {
  revision: number;
  number_display: string;
  against: number | null;
  against_number: string | null;
  header: Record<string, { before: unknown; after: unknown }>;
  lines: {
    line: number;
    change: "added" | "removed" | "changed";
    before: DiffLine | null;
    after: DiffLine | null;
  }[];
  /** Per tax component (never one lump), with its printed name. */
  taxes: Record<string, { before: string | null; after: string | null; name?: string }>;
  totals: { total: Delta; tax_total: Delta };
}

export interface RevisionRefusal extends Refusal {
  /** Field errors of `sales.revision.invalid`. */
  errors?: Record<string, string[]>;
  /** The invoice's current version (409). */
  version?: number;
}

const one = (org: string, id: string) =>
  `/api/v1/o/${encodeURIComponent(org)}/invoices/${encodeURIComponent(id)}`;

const ifMatch = (version: number) => ({ "If-Match": `"v${version}"` });

type Result<T> = Promise<ApiResult<T>>;

export const revisionsApi = {
  list: (org: string, id: string): Result<RevisionList> => apiRequest(`${one(org, id)}/revisions`),
  preview: (
    org: string,
    id: string,
    version: number,
    body: RevisionInput,
  ): Result<RevisionPreview & RevisionRefusal> =>
    apiRequest(`${one(org, id)}/revisions/preview`, {
      method: "POST",
      body,
      headers: ifMatch(version),
    }),
  save: (
    org: string,
    id: string,
    version: number,
    body: RevisionInput,
  ): Result<{ revision: RevisionRow; invoice: Invoice } & RevisionRefusal> =>
    apiRequest(`${one(org, id)}/revisions`, { method: "POST", body, headers: ifMatch(version) }),
  diff: (org: string, id: string, revision: number, against?: number): Result<RevisionDiff> =>
    apiRequest(
      `${one(org, id)}/revisions/${revision}/diff${against === undefined ? "" : `?against=${against}`}`,
    ),
  /** The PDF of one revision as it was issued (stamped; "Superseded" once replaced). */
  pdfUrl: (org: string, id: string, revision: number): string =>
    `${one(org, id)}/pdf?revision=${revision}`,
};

/** Posted invoices that can be revised (`revise.REVISABLE`): never a draft or a void one. */
export const REVISABLE: readonly InvoiceStatus[] = ["approved", "sent", "partially_paid", "paid"];

export function revisable(status: InvoiceStatus | undefined): boolean {
  return status !== undefined && REVISABLE.includes(status);
}

/** The number the next revision takes: 101 → 101-1, 101-1 → 101-2. */
export function nextRevisionNumber(number: string, revision: number | null | undefined): string {
  return `${number}-${(revision ?? 0) + 1}`;
}
