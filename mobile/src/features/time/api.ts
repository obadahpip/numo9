// Y-03-T19…T21: your timesheet (J-02 through the M-06 self-service, organisation in the
// X-Numo9-Org header) — GET /api/v1/me/employee/timesheets?from=&to= (the week's entries, minutes
// per day, counts per status), POST …/timesheets, GET/PATCH/DELETE …/timesheets/{id},
// POST …/timesheets/submit ({date_from, date_to}). Projects and tasks: GET
// /api/v1/o/{org}/time-entries/options (useProjects, shared with the claims). The OpenAPI document
// types the bodies as plain objects (numo9.timesheets.api entry_body), so they are declared here.
import { useQuery } from "@tanstack/react-query";

import { unwrap, type ApiClient } from "@/api";
import { useEmployeeOrg } from "@/features/pay/api";
import { addDays, daysBetween, type IsoDate } from "@/format";
import { orgKey, staleTimeFor, userKey } from "@/query";
import { useApi } from "@/shell/api";

export type EntryStatus = "draft" | "submitted" | "approved" | "rejected" | "billed";

export interface TimeEntry {
  id: string;
  project: { id: string; code: string; name: string };
  task: { id: string; name: string } | null;
  date: string;
  minutes: number;
  duration: string;
  billable: boolean;
  notes: string;
  status: EntryStatus;
  status_label: string;
  running: boolean;
  rejection_reason: string;
  can_edit: boolean;
}

export interface TimesheetWeek {
  from: string;
  to: string;
  minutes: number;
  days: Record<string, number>;
  counts: Partial<Record<EntryStatus, number>>;
  results: TimeEntry[];
}

/** POST / PATCH body (EntrySerializer): `duration` as typed ("7.5", "7:30") or `minutes`. */
export interface EntryInput {
  project: string;
  task: string | null;
  date: string;
  duration?: string;
  minutes?: number;
  notes: string;
}

const header = (org: string) => ({ "X-Numo9-Org": org });

export const timeKeys = {
  all: (org: string) => orgKey(org, "me", "employee", "timesheets"),
  week: (org: string, from: string) => orgKey(org, "me", "employee", "timesheets", "week", from),
  entry: (org: string, id: string) => orgKey(org, "me", "employee", "timesheets", "entry", id),
};

/** Monday of the week of `day`. */
export function weekStart(day: IsoDate): IsoDate {
  const weekday = new Date(`${day}T12:00:00Z`).getUTCDay(); // 0 = Sunday
  return addDays(day, -((weekday + 6) % 7));
}

export function weekDays(from: IsoDate): IsoDate[] {
  return Array.from({ length: 7 }, (_, i) => addDays(from, i));
}

export function isWeekStart(value: unknown): value is IsoDate {
  return (
    typeof value === "string" &&
    /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    daysBetween(weekStart(value), value) === 0
  );
}

export type WeekStatus = "empty" | "draft" | "submitted" | "approved";

/** The week's state: approved (every entry approved or billed: read-only), submitted (nothing
 * left to submit), draft (something to submit or fix). */
export function weekStatus(week: Pick<TimesheetWeek, "results"> | undefined): WeekStatus {
  const rows = week?.results ?? [];
  if (rows.length === 0) return "empty";
  if (rows.every((r) => r.status === "approved" || r.status === "billed")) return "approved";
  if (rows.some((r) => r.status === "draft" || r.status === "rejected")) return "draft";
  return "submitted";
}

/** 450 → "7:30". */
export function hoursText(minutes: number): string {
  const sign = minutes < 0 ? "-" : "";
  const abs = Math.abs(Math.round(minutes));
  return `${sign}${Math.floor(abs / 60)}:${String(abs % 60).padStart(2, "0")}`;
}

export async function fetchWeek(
  api: ApiClient,
  org: string,
  from: IsoDate,
): Promise<TimesheetWeek> {
  const body = await unwrap(
    api.GET("/api/v1/me/employee/timesheets", {
      params: { header: header(org), query: { from, to: addDays(from, 6) } },
    }),
  );
  return body as unknown as TimesheetWeek;
}

export async function fetchEntry(api: ApiClient, org: string, id: string): Promise<TimeEntry> {
  const body = await unwrap(
    api.GET("/api/v1/me/employee/timesheets/{public_id}", {
      params: { header: header(org), path: { public_id: id } },
    }),
  );
  return body as unknown as TimeEntry;
}

export async function createEntry(
  api: ApiClient,
  org: string,
  input: EntryInput,
  headers?: Record<string, string>,
): Promise<TimeEntry> {
  const body = await unwrap(
    api.POST("/api/v1/me/employee/timesheets", {
      params: { header: header(org) },
      body: input as never,
      headers,
    }),
  );
  return body as unknown as TimeEntry;
}

export async function updateEntry(
  api: ApiClient,
  org: string,
  id: string,
  input: Partial<EntryInput>,
  headers?: Record<string, string>,
): Promise<TimeEntry> {
  const body = await unwrap(
    api.PATCH("/api/v1/me/employee/timesheets/{public_id}", {
      params: { header: header(org), path: { public_id: id } },
      body: input as never,
      headers,
    }),
  );
  return body as unknown as TimeEntry;
}

export async function deleteEntry(
  api: ApiClient,
  org: string,
  id: string,
  headers?: Record<string, string>,
): Promise<void> {
  await unwrap(
    api.DELETE("/api/v1/me/employee/timesheets/{public_id}", {
      params: { header: header(org), path: { public_id: id } },
      headers,
    }),
  );
}

export interface SubmitOutcome {
  submitted?: number;
  skipped?: unknown[];
}

export async function submitWeek(
  api: ApiClient,
  org: string,
  from: IsoDate,
): Promise<SubmitOutcome> {
  const body = await unwrap(
    api.POST("/api/v1/me/employee/timesheets/submit", {
      params: { header: header(org) },
      body: { date_from: from, date_to: addDays(from, 6) },
    }),
  );
  return body as unknown as SubmitOutcome;
}

const none = (what: string) => userKey("me", "employee", "timesheets", what, "none");

export function useWeek(from: IsoDate) {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId ? timeKeys.week(orgId, from) : none("week"),
    queryFn: () => fetchWeek(api, orgId as string, from),
    enabled: !!orgId,
    staleTime: staleTimeFor("list"),
  });
}

export function useEntry(id: string | null | undefined) {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId && id ? timeKeys.entry(orgId, id) : none("entry"),
    queryFn: () => fetchEntry(api, orgId as string, id as string),
    enabled: !!orgId && !!id,
    staleTime: staleTimeFor("detail"),
  });
}
