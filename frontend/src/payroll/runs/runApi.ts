/**
 * Client for the pay-run endpoints: steps 4–5 (N-02-T18) — `GET /api/v1/o/<org>/payroll/runs/<id>`,
 * `POST …/approve`, `POST …/post` — and the full run API (N-02-T13): list and create, discard,
 * the pre-flight checklist, the hours & earnings grid, calculate, submit. Money arrives as plain
 * text ("24850.12"); every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type RunStatus =
  "draft" | "calculated" | "submitted" | "approved" | "posted" | "paid" | "voided";

export interface Approver {
  id: string;
  name: string;
  limit: string;
}

export interface ApprovalStep {
  action: "submitted" | "approved" | "routed" | "sent_back";
  label: string;
  by: string | null;
  at: string;
  amount: string;
  limit: string | null;
  approvers: Approver[];
  reason: string;
}

export interface ResultLink {
  key: "journal" | "register" | "eft" | "stubs";
  available: boolean;
  /** The deliverable that makes it available ("N-05"), when not available yet. */
  available_after: string | null;
  href: string | null;
}

export interface PayRunSummary {
  id: string;
  number: string;
  run_type: "regular" | "bonus" | "termination" | "correction" | "reversal";
  status: RunStatus;
  status_label: string;
  tax_method: "periodic" | "bonus";
  off_cycle: boolean;
  stale: boolean;
  schedule: { id: string; name: string } | null;
  period_start: string;
  period_end: string;
  pay_date: string;
  /** A regular run's period: its rank among the year's pay dates (N-02-T13). */
  period?: {
    number: number;
    pay_dates_in_year: number;
    periods_per_year: number;
    extra: boolean;
    scheduled_pay_date: string;
  } | null;
  note?: string;
  employees: number;
  totals: {
    gross: string;
    benefits: string;
    employee_deductions: string;
    employer_contributions: string;
    net: string;
    approval_amount: string;
    cash_needed: string;
  };
  /** What the person types to confirm the posting (the run number). */
  confirmation: string;
  approval: {
    amount: string;
    limit: string | null;
    within_limit: boolean;
    is_preparer: boolean;
    next_approvers: Approver[];
  };
  history: ApprovalStep[];
  approved_by: string | null;
  posted_by: string | null;
  posted_at: string | null;
  journal: { id: string; number: number; date: string } | null;
  links: ResultLink[];
  reverses: { id: string; number: string } | null;
  reversal: { id: string; number: string } | null;
  allowed_actions: string[];
  /** `eft`: may create / download the direct-deposit file (N-06). */
  can: { approve: boolean; post: boolean; prepare?: boolean; eft?: boolean };
  /** Post answers only: false when the run was already posted (a repeated request). */
  created?: boolean;
  /** The editions the last calculation used, per province (N-01-T04); null before one. */
  computed_with?: ComputedWith | null;
}

export interface ComputedWith {
  calculated_at: string | null;
  editions: {
    province: string;
    id: string;
    name: string;
    effective_from: string;
    employees: number;
  }[];
  missing: string[];
}

/** A refusal: `code` + `detail`, or field messages (`confirmation`), or the routing answer. */
export interface RunRefusal {
  code?: string;
  detail?: string;
  limit?: string | null;
  amount?: string;
  approvers?: Approver[];
  routed?: boolean;
  [field: string]: unknown;
}

export function runUrl(org: string, id: string, action = ""): string {
  const base = `/api/v1/o/${encodeURIComponent(org)}/payroll/runs/${encodeURIComponent(id)}`;
  return action ? `${base}/${action}` : base;
}

export const payRunApi = {
  get: (org: string, id: string): Promise<ApiResult<PayRunSummary>> =>
    apiRequest<PayRunSummary>(runUrl(org, id)),
  approve: (org: string, id: string): Promise<ApiResult<PayRunSummary | RunRefusal>> =>
    apiRequest<PayRunSummary | RunRefusal>(runUrl(org, id, "approve"), { method: "POST" }),
  post: (
    org: string,
    id: string,
    confirmation: string,
    idempotencyKey: string,
  ): Promise<ApiResult<PayRunSummary | RunRefusal>> =>
    apiRequest<PayRunSummary | RunRefusal>(runUrl(org, id, "post"), {
      method: "POST",
      body: { confirmation, idempotency_key: idempotencyKey },
    }),
};

export type RunType = PayRunSummary["run_type"];
export type Severity = "fix" | "check" | "passed";

/** One pre-flight check (N-02-T06): stable code, severity, message, the screen that fixes it. */
export interface PreflightCheck {
  code: string;
  severity: Severity;
  message: string;
  fix_url: string | null;
  worker: { id: string; name: string } | null;
  params: Record<string, unknown>;
}

export interface Preflight {
  ok: boolean;
  blocking: number;
  warnings: number;
  checks: PreflightCheck[];
}

export interface NewRun {
  run_type: Exclude<RunType, "reversal">;
  schedule?: string | null;
  period_start?: string | null;
  pay_date?: string | null;
  workers?: string[];
  note?: string;
}

export const payRunsApi = {
  create: (org: string, body: NewRun): Promise<ApiResult<PayRunSummary | RunRefusal>> =>
    apiRequest<PayRunSummary | RunRefusal>(`/api/v1/o/${encodeURIComponent(org)}/payroll/runs`, {
      method: "POST",
      body,
    }),
  preflight: (org: string, id: string): Promise<ApiResult<Preflight>> =>
    apiRequest<Preflight>(runUrl(org, id, "preflight")),
  action: (
    org: string,
    id: string,
    action: "calculate" | "submit",
  ): Promise<ApiResult<PayRunSummary | RunRefusal>> =>
    apiRequest<PayRunSummary | RunRefusal>(runUrl(org, id, action), { method: "POST" }),
  discard: (org: string, id: string): Promise<ApiResult<unknown>> =>
    apiRequest(runUrl(org, id), { method: "DELETE" }),
};

export interface GridItem {
  id: string;
  kind: "earning" | "deduction" | "benefit" | "statutory" | "employer";
  code: string;
  description: string;
  quantity: string | null;
  rate: string | null;
  amount: string;
  manual: boolean;
}

export interface GridLine {
  id: string;
  worker: { id: string; name: string; employee_number: string };
  province: string;
  department: string | null;
  pay_basis: "salary" | "hourly" | "none";
  rate: string | null;
  hours: string;
  days_paid: number;
  days_in_period: number;
  gross: string;
  benefits: string;
  employee_deductions: string;
  employer_contributions: string;
  net: string;
  items: GridItem[];
  /** The statutory calculation of the line (N-04-T26): status, maxima reached, warnings. */
  statutory?: LineStatutory;
}

export interface LineStatutory {
  status: "calculated" | "not_calculated" | "never_calculated";
  maxima: {
    code: "cpp" | "cpp2" | "qpp" | "qpp2" | "ei" | "qpip";
    label: string;
    year: number | null;
    maximum: string | null;
    deducted: string;
  }[];
  warnings: string[];
}

export interface RunGrid {
  run: { id: string; number: string; status: RunStatus; stale: boolean; editable: boolean };
  lines: GridLine[];
  totals: {
    gross: string;
    employee_deductions: string;
    employer_contributions: string;
    net: string;
  };
  /** `?review=1` only: the variance panel vs the last run (N-02-T17). */
  review?: RunReview;
}

export type VarianceFlag = "variance" | "new" | "leaving";

/** The variance panel (N-02-T17): net pay vs the last run, ±threshold %, new / leaving. */
export interface RunReview {
  /** Per cent, as text ("15"). */
  threshold: string;
  previous: {
    id: string;
    number: string;
    pay_date: string;
    status: RunStatus;
    totals: RunGrid["totals"];
    /** Per cent with one decimal, signed ("-21.0"); null when the last run's amount was 0. */
    net_change: string | null;
    gross_change: string | null;
  } | null;
  /** By line id. */
  lines: Record<
    string,
    {
      previous: { gross: string; net: string } | null;
      net_change: string | null;
      gross_change: string | null;
      flags: VarianceFlag[];
    }
  >;
  /** Employees of the last run who aren't on this one. */
  departed: {
    worker: { id: string; name: string };
    previous_net: string;
    terminated: string | null;
  }[];
  flagged: number;
}

export type GridChange =
  | { op: "set_hours"; line: string; hours: string }
  | {
      op: "add_item";
      line: string;
      kind: "earning" | "deduction";
      code: string;
      amount: string;
      description?: string;
    }
  | { op: "remove_item"; item: string };

export interface ImportedHours {
  line: string;
  worker: string;
  action: "imported" | "salaried" | "no_time" | "no_user";
  hours: string;
  entries: number;
}

export const runGridApi = {
  get: (org: string, id: string): Promise<ApiResult<RunGrid>> =>
    apiRequest<RunGrid>(runUrl(org, id, "lines")),
  /** The grid with the variance panel (wizard step 3, N-02-T17). */
  review: (org: string, id: string): Promise<ApiResult<RunGrid>> =>
    apiRequest<RunGrid>(`${runUrl(org, id, "lines")}?review=1`),
  change: (
    org: string,
    id: string,
    changes: GridChange[],
  ): Promise<ApiResult<RunGrid | RunRefusal>> =>
    apiRequest<RunGrid | RunRefusal>(runUrl(org, id, "lines"), {
      method: "PATCH",
      body: { changes },
    }),
  importTimesheets: (
    org: string,
    id: string,
  ): Promise<ApiResult<(RunGrid & { imported: ImportedHours[] }) | RunRefusal>> =>
    apiRequest<(RunGrid & { imported: ImportedHours[] }) | RunRefusal>(
      runUrl(org, id, "import-timesheets"),
      { method: "POST" },
    ),
};

export function isGrid(body: unknown): body is RunGrid {
  return typeof body === "object" && body !== null && "lines" in body && "run" in body;
}

export function isSummary(body: unknown): body is PayRunSummary {
  return typeof body === "object" && body !== null && "totals" in body && "number" in body;
}

/** The person-readable message of a refusal: `detail`, else the first field message. */
export function refusalMessage(body: unknown): string {
  const refusal = (body ?? {}) as RunRefusal;
  if (typeof refusal.detail === "string" && refusal.detail) return refusal.detail;
  for (const [key, value] of Object.entries(refusal)) {
    if (key !== "code" && Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return "";
}

/** Which wizard step a run's status belongs to (1–5). */
export function stepOf(status: RunStatus): number {
  if (status === "draft") return 1;
  if (status === "calculated") return 3;
  if (status === "submitted") return 4;
  return 5;
}
