/**
 * Client for the billable items API (J-03-T07): `/api/v1/o/<org>/invoices/<id>/billable-items`
 * (list, dry run, add) and `/api/v1/o/<org>/projects/<id>/unbilled`. Every call resolves (never
 * throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { Invoice } from "@/sales/invoices/api";

export type BillableKind = "time" | "bill_line" | "claim_line";
export type Grouping = "entry" | "task" | "day" | "summary";
export const GROUPINGS: readonly Grouping[] = ["entry", "task", "day", "summary"];

export interface ProjectRef {
  id: string;
  code: string;
  name: string;
}

export interface BillableItem {
  key: string;
  kind: BillableKind;
  date: string;
  project: ProjectRef;
  task: { id: string; name: string } | null;
  who: string;
  description: string;
  minutes: number;
  quantity: string;
  rate: string | null;
  cost: string;
  currency: string;
  source: string;
  addable: boolean;
  problems: { code: string; message: string }[];
}

export interface BilledLine {
  line: string | null;
  key: string;
  kind: BillableKind;
  entry: string;
  amount: string;
}

export interface BillableList {
  invoice: {
    id: string;
    number: string;
    status: string;
    editable: boolean;
    currency: string;
    customer: { id: string; name: string };
  };
  items: BillableItem[];
  totals: { count: number; minutes: number; amount: string };
  billed: BilledLine[];
}

export interface PlannedLine {
  description: string;
  quantity: string;
  unit_price: string;
  amount: string;
  project: ProjectRef | null;
  kind: "time" | "expenses";
  items: string[];
}

export interface PullInput {
  items: string[];
  grouping: Grouping;
  markup_pct: string;
  account?: string | null;
  dry_run?: boolean;
}

export interface PullResult {
  lines: PlannedLine[];
  total: string;
  invoice?: Invoice;
}

/** A refusal: `{code, detail, params}` (409 `billable.already_billed`) or `{field: [messages]}`. */
export type Refusal = { code?: string; detail?: string; params?: { items?: string[] } } & Record<
  string,
  unknown
>;

export interface ProjectUnbilled {
  project: ProjectRef;
  customer: { id: string; name: string } | null;
  currency: string;
  time: { count: number; minutes: number; amount: string };
  expenses: { count: number; amounts: { currency: string; amount: string }[] };
}

export interface ListFilters {
  project?: string;
  until?: string;
  kinds?: string;
}

const enc = encodeURIComponent;
const org$ = (org: string) => `/api/v1/o/${enc(org)}`;

function query(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value) search.set(key, value);
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const billableApi = {
  list: (
    org: string,
    invoice: string,
    filters: ListFilters = {},
  ): Promise<ApiResult<BillableList>> =>
    apiRequest(`${org$(org)}/invoices/${enc(invoice)}/billable-items${query({ ...filters })}`),
  pull: (org: string, invoice: string, body: PullInput): Promise<ApiResult<PullResult & Refusal>> =>
    apiRequest(`${org$(org)}/invoices/${enc(invoice)}/billable-items`, { method: "POST", body }),
  projectUnbilled: (org: string, project: string): Promise<ApiResult<ProjectUnbilled>> =>
    apiRequest(`${org$(org)}/projects/${enc(project)}/unbilled`),
};

/** "7:30" from minutes. */
export function hoursText(minutes: number): string {
  return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`;
}
