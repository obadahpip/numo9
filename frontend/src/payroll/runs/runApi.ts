/**
 * Client for the pay-run endpoints of wizard steps 4–5 (N-02-T18): `GET
 * /api/v1/o/<org>/payroll/runs/<id>`, `POST …/approve`, `POST …/post`. Money arrives as plain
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
  can: { approve: boolean; post: boolean };
  /** Post answers only: false when the run was already posted (a repeated request). */
  created?: boolean;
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
