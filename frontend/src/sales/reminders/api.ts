/**
 * Invoice reminders API client (D-07-T09): `/api/v1/o/<org>/reminders/…` — the schedules with
 * their steps (the timeline editor), the preview of a step's reminder with a real invoice, the
 * log; an invoice's reminders (`invoices/<id>/reminders`) with pause and dispute.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type ReminderChannel = "email" | "sms" | "whatsapp";
export type ReminderEscalation = "notify_owner" | "notify_salesperson" | "credit_hold";
export type ReminderTemplate =
  | "invoice_reminder_before_due"
  | "invoice_reminder_due"
  | "invoice_reminder_overdue"
  | "invoice_reminder_final";
export type ReminderLogStatus = "sent" | "would_send" | "skipped" | "failed";

export interface ReminderStep {
  /** Absent on a step not saved yet. */
  id?: string;
  offset_days: number;
  template: ReminderTemplate;
  channel: ReminderChannel;
  min_amount: string;
  escalation: ReminderEscalation[];
  is_active: boolean;
}

export interface ReminderSchedule {
  id: string;
  name: string;
  is_active: boolean;
  is_default: boolean;
  window_start: string;
  window_end: string;
  business_days_only: boolean;
  daily_cap_per_contact: number;
  time_zone: string;
  steps: ReminderStep[];
}

export interface ScheduleOptions {
  templates: ReminderTemplate[];
  channels: ReminderChannel[];
  escalations: ReminderEscalation[];
  offset_min: number;
  offset_max: number;
}

export type ScheduleInput = Partial<Omit<ReminderSchedule, "id" | "time_zone">>;

export interface ReminderPreview {
  template: ReminderTemplate;
  offset_days: number;
  language: string;
  subject: string;
  text: string;
  html: string;
  sample: boolean;
  invoice: { id: string; number: string; customer: string; url: string } | null;
}

export interface ReminderLogEntry {
  id: string;
  invoice: { id: string; number: string; url: string };
  customer: { id: string; name: string };
  offset_days: number;
  channel: ReminderChannel;
  template: string;
  scheduled_for: string;
  status: ReminderLogStatus;
  status_label: string;
  reason: string;
  amount_due: string;
  recipients: string[];
  escalations: ReminderEscalation[];
  text: string;
  at: string;
}

export type StepState = ReminderLogStatus | "due" | "upcoming";

export interface InvoiceReminders {
  invoice: { id: string; number: string };
  paused: boolean;
  disputed: boolean;
  disputed_at: string | null;
  dispute_reason: string;
  opted_out: boolean;
  credit_hold: boolean;
  credit_hold_reason: string;
  eligible: boolean;
  reason: string;
  amount_due: string;
  schedule: { id: string; name: string } | null;
  steps: (ReminderStep & { day: string; state: StepState; reason: string })[];
  log: ReminderLogEntry[];
}

export interface Refusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

type Result<T> = Promise<ApiResult<T>>;
const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}`;
const schedules = (org: string) => `${base(org)}/reminders/schedules`;
const invoice = (org: string, id: string) => `${base(org)}/invoices/${encodeURIComponent(id)}`;

export const remindersApi = {
  schedules: (
    org: string,
  ): Result<{ results: ReminderSchedule[]; options: ScheduleOptions } & Refusal> =>
    apiRequest(schedules(org)),
  update: (
    org: string,
    id: string,
    body: ScheduleInput,
  ): Result<ReminderSchedule & { options: ScheduleOptions } & Refusal> =>
    apiRequest(`${schedules(org)}/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  preview: (
    org: string,
    query: { template: string; offset_days: number; language?: string; invoice?: string },
  ): Result<ReminderPreview & Refusal> => {
    const search = new URLSearchParams(
      Object.entries(query)
        .filter(([, v]) => v !== undefined && v !== "")
        .map(([k, v]) => [k, String(v)]),
    ).toString();
    return apiRequest(`${base(org)}/reminders/preview?${search}`);
  },
  invoice: (org: string, id: string): Result<InvoiceReminders> =>
    apiRequest(`${invoice(org, id)}/reminders`),
  pause: (org: string, id: string, paused: boolean): Result<InvoiceReminders & Refusal> =>
    apiRequest(`${invoice(org, id)}/reminders/pause`, { method: "POST", body: { paused } }),
  dispute: (
    org: string,
    id: string,
    disputed: boolean,
    reason = "",
  ): Result<InvoiceReminders & Refusal> =>
    apiRequest(`${invoice(org, id)}/dispute`, { method: "POST", body: { disputed, reason } }),
};

/** The template a step on `offset` days uses unless another is chosen (the server's rule). */
export function templateFor(offset: number): ReminderTemplate {
  if (offset < 0) return "invoice_reminder_before_due";
  return offset === 0 ? "invoice_reminder_due" : "invoice_reminder_overdue";
}

/** The first refusal message of a 400 answer: `detail`, else the first field error. */
export function refusalText(body: Refusal | undefined, fallback: string): string {
  if (!body) return fallback;
  if (typeof body.detail === "string" && body.detail) return body.detail;
  for (const value of Object.values(body)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return fallback;
}
