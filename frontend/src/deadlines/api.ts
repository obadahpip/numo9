/**
 * Client for the deadline calendar API (O-04-T12, T13): `/api/v1/practice/deadlines…`. Every call
 * resolves (never throws on an HTTP error): screens branch on `status`; refusals carry
 * `{detail, code}` (409 `deadlines.derived_read_only` for a derived deadline).
 */
import { apiRequest } from "@/auth/client";

export const DEADLINES_URL = "/api/v1/practice/deadlines";

export type DeadlineType =
  | "gst_hst_return"
  | "gst_hst_payment"
  | "qst_return"
  | "qst_payment"
  | "payroll_remittance"
  | "corp_instalment"
  | "corp_balance_due"
  | "t2"
  | "t4"
  | "t4a"
  | "t5"
  | "rl1"
  | "engagement"
  | "custom";

export const DEADLINE_TYPES: DeadlineType[] = [
  "gst_hst_return",
  "gst_hst_payment",
  "qst_return",
  "qst_payment",
  "payroll_remittance",
  "corp_instalment",
  "corp_balance_due",
  "t2",
  "t4",
  "t4a",
  "t5",
  "rl1",
  "engagement",
  "custom",
];

export type DeadlineStatus = "upcoming" | "due_soon" | "overdue" | "filed" | "paid";

export const DEADLINE_STATUSES: DeadlineStatus[] = [
  "overdue",
  "due_soon",
  "upcoming",
  "filed",
  "paid",
];

export interface Risk {
  level: "none" | "medium" | "high";
  reasons: ("overdue" | "due_within_7_days" | "not_started")[];
}

export interface Deadline {
  id: string;
  type: DeadlineType;
  type_label: string;
  label: string;
  organisation: { id: string; name: string; time_zone: string };
  registration: string;
  period_start: string | null;
  period_end: string | null;
  due_date: string;
  due_at: string;
  nominal_due_date: string | null;
  rolled: boolean;
  skipped: { day: string; reason: string }[];
  holidays_checked: boolean;
  status: DeadlineStatus;
  amount: string | null;
  currency: string;
  derived: boolean;
  editable: boolean;
  note: string;
  source_type: string;
  risk: Risk;
  actions: {
    open_return: string | null;
    pay: string | null;
    open_engagement: string | null;
    source: string | null;
  };
  filed_at: string | null;
  paid_at: string | null;
}

export interface DeadlineList {
  as_of: string;
  range: { from: string; to: string };
  count: number;
  counts: Record<DeadlineStatus, number>;
  deadlines: Deadline[];
}

export interface Filters {
  organisation?: string;
  group?: string;
  staff?: string;
  type?: string[];
  status?: string[];
  q?: string;
}

export interface Feed {
  live: boolean;
  created_at: string | null;
  hint: string;
  last_used_at: string | null;
  url: string | null;
}

export function listQuery(
  practice: string,
  range: { from: string; to: string },
  filters: Filters = {},
): string {
  const params = new URLSearchParams({ practice, from: range.from, to: range.to });
  for (const [key, value] of Object.entries(filters)) {
    if (Array.isArray(value)) value.forEach((v) => params.append(key, v));
    else if (value) params.set(key, value);
  }
  return params.toString();
}

export function refusal(result: { status: number; body: unknown }): string | null {
  const detail = (result.body as { detail?: unknown } | null)?.detail;
  return result.status >= 400 && typeof detail === "string" ? detail : null;
}

const withPractice = (path: string, practice: string) =>
  `${path}?practice=${encodeURIComponent(practice)}`;

export const deadlinesApi = {
  list: (practice: string, range: { from: string; to: string }, filters: Filters = {}) =>
    apiRequest<DeadlineList>(`${DEADLINES_URL}?${listQuery(practice, range, filters)}`),
  get: (practice: string, id: string) =>
    apiRequest<Deadline>(withPractice(`${DEADLINES_URL}/${id}`, practice)),
  create: (
    practice: string,
    body: { organisation: string; title: string; due_date: string; note?: string },
  ) => apiRequest<Deadline>(DEADLINES_URL, { method: "POST", body: { practice, ...body } }),
  update: (
    practice: string,
    id: string,
    body: { title?: string; due_date?: string; note?: string },
  ) =>
    apiRequest<Deadline>(withPractice(`${DEADLINES_URL}/${id}`, practice), {
      method: "PATCH",
      body,
    }),
  remove: (practice: string, id: string) =>
    apiRequest<unknown>(withPractice(`${DEADLINES_URL}/${id}`, practice), { method: "DELETE" }),
  feed: (practice: string) => apiRequest<Feed>(withPractice(`${DEADLINES_URL}/ical`, practice)),
  createFeed: (practice: string) =>
    apiRequest<Feed>(withPractice(`${DEADLINES_URL}/ical`, practice), { method: "POST" }),
  revokeFeed: (practice: string) =>
    apiRequest<unknown>(withPractice(`${DEADLINES_URL}/ical`, practice), { method: "DELETE" }),
};

/** The K-05 widget's answer (`dashboard/widgets/deadline_calendar`, O-04-T16). */
export interface MiniCalendarData {
  month: string;
  range: { from: string; to: string };
  items: Deadline[];
  next: Deadline[];
}

/** The organisation's own deadlines (`/api/v1/o/<org>/deadlines`, O-04-T16; the O-05 portal). */
export const orgDeadlinesApi = {
  list: (org: string, range: { from: string; to: string }) =>
    apiRequest<{ range: { from: string; to: string }; count: number; deadlines: Deadline[] }>(
      `/api/v1/o/${encodeURIComponent(org)}/deadlines?${new URLSearchParams(range).toString()}`,
    ),
};
