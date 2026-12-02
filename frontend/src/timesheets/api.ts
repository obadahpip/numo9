/**
 * Client for the timesheets API (J-02-T07), under `/api/v1/o/<org>/time-entries…`, `/timer…`
 * and `/time-rates…`. Every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type EntryStatus = "draft" | "submitted" | "approved" | "rejected" | "billed";
export const ENTRY_STATUSES: readonly EntryStatus[] = [
  "draft",
  "submitted",
  "approved",
  "rejected",
  "billed",
];
export const EDITABLE: readonly EntryStatus[] = ["draft", "rejected"];

export interface Person {
  id: string;
  name: string;
}

export interface TimeEntry {
  id: string;
  user: Person;
  project: { id: string; code: string; name: string };
  task: { id: string; name: string } | null;
  date: string;
  minutes: number | null;
  duration: string;
  billable: boolean;
  notes: string;
  rate: string | null;
  cost_rate: string | null;
  rate_source: "task" | "project" | "person" | "none";
  amount: string | null;
  cost: string | null;
  status: EntryStatus;
  status_label: string;
  running: boolean;
  timer_started_at: string | null;
  rejection_reason: string;
  submitted_at: string | null;
  decided_by: Person | null;
  decided_at: string | null;
  can_edit: boolean;
  can_approve: boolean;
  blocked: "status" | "self" | "permission" | null;
  /** J-03-T08: the invoice a billed entry is on; absent from older payloads. */
  billed_on?: { id: string; number: string; url: string } | null;
}

export interface EntryPage {
  count: number;
  page: number;
  pages: number;
  page_size: number;
  counts: Record<EntryStatus, number>;
  totals: { minutes: number; billable_minutes: number; amount: string; cost: string };
  can_view_all: boolean;
  can_approve: boolean;
  can_manage: boolean;
  results: TimeEntry[];
}

export interface ProjectOption {
  id: string;
  code: string;
  name: string;
  status: string;
  customer: string | null;
  tasks: { id: string; name: string }[];
}

export interface Options {
  projects: ProjectOption[];
  people: Person[];
  me: Person;
}

export interface TimerState {
  id: string;
  started_at: string;
  elapsed_seconds: number;
  date: string;
  time_zone: string;
  project: { id: string; code: string; name: string };
  task: { id: string; name: string } | null;
  billable: boolean;
  notes: string;
  days: { date: string; minutes: number }[];
  overnight: boolean;
}

export interface Outcome {
  entries: TimeEntry[];
  minutes: number;
  skipped: { id: string; code: string; detail: string }[];
  code?: string;
  detail?: string;
  submitted?: number;
  approved?: number;
  rejected?: number;
  unapproved?: number;
}

/** A refusal: `{field: [messages]}` or `{code, detail}` (a lock: `code: "lock.violation"`). */
export type Refusal = Record<string, unknown>;

export interface ListFilters {
  from?: string;
  to?: string;
  user?: string;
  project?: string;
  status?: string;
  q?: string;
  page?: number;
  page_size?: number;
}

export interface CellInput {
  project: string;
  task: string | null;
  date: string;
  billable: boolean;
  minutes: number;
  user?: string;
}

const enc = encodeURIComponent;
const org$ = (org: string) => `/api/v1/o/${enc(org)}`;

function query(params: Record<string, string | number | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const timeApi = {
  list: (org: string, filters: ListFilters = {}): Promise<ApiResult<EntryPage>> =>
    apiRequest(`${org$(org)}/time-entries${query({ ...filters })}`),
  options: (org: string): Promise<ApiResult<Options>> =>
    apiRequest(`${org$(org)}/time-entries/options`),
  setCell: (
    org: string,
    body: CellInput,
  ): Promise<ApiResult<{ minutes: number; entries: TimeEntry[] } & Refusal>> =>
    apiRequest(`${org$(org)}/time-entries/cell`, { method: "PUT", body }),
  update: (
    org: string,
    id: string,
    body: Record<string, unknown>,
  ): Promise<ApiResult<TimeEntry & Refusal>> =>
    apiRequest(`${org$(org)}/time-entries/${enc(id)}`, { method: "PATCH", body }),
  submit: (
    org: string,
    body: { ids?: string[]; date_from?: string; date_to?: string },
  ): Promise<ApiResult<Outcome>> =>
    apiRequest(`${org$(org)}/time-entries/submit`, { method: "POST", body }),
  approve: (org: string, ids: string[]): Promise<ApiResult<Outcome>> =>
    apiRequest(`${org$(org)}/time-entries/approve`, { method: "POST", body: { ids } }),
  reject: (
    org: string,
    body: { ids: string[]; reason?: string; reasons?: Record<string, string> },
  ): Promise<ApiResult<Outcome>> =>
    apiRequest(`${org$(org)}/time-entries/reject`, { method: "POST", body }),
  unapprove: (org: string, ids: string[]): Promise<ApiResult<Outcome>> =>
    apiRequest(`${org$(org)}/time-entries/unapprove`, { method: "POST", body: { ids } }),
  timer: (org: string): Promise<ApiResult<{ timer: TimerState | null }>> =>
    apiRequest(`${org$(org)}/timer`),
  startTimer: (
    org: string,
    body: {
      project: string;
      task?: string | null;
      billable?: boolean;
      notes?: string;
      time_zone?: string;
    },
  ): Promise<ApiResult<{ timer: TimerState; stopped: TimeEntry[] } & Refusal>> =>
    apiRequest(`${org$(org)}/timer/start`, { method: "POST", body }),
  stopTimer: (
    org: string,
    body: { minutes?: number; split?: boolean } = {},
  ): Promise<ApiResult<{ entries: TimeEntry[] } & Refusal>> =>
    apiRequest(`${org$(org)}/timer/stop`, { method: "POST", body }),
  discardTimer: (org: string): Promise<ApiResult<Refusal>> =>
    apiRequest(`${org$(org)}/timer`, { method: "DELETE" }),
};

/** The first message of a refusal, for a banner or a cell. */
export function refusalMessage(body: unknown): string | null {
  if (!body || typeof body !== "object") return null;
  const record = body as Record<string, unknown>;
  if (typeof record.detail === "string") return record.detail;
  for (const value of Object.values(record)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return null;
}

/** The browser's time zone (a timer's date is the person's day). */
export function browserTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "";
  } catch {
    return "";
  }
}
