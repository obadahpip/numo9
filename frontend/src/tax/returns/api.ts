/**
 * Sales-tax returns API client: GST/HST (G-03-T10) and QST (G-04-T07), `/api/v1/o/<org>/tax/returns…`.
 * One return shape for both: the lines follow the return's form (GST34 or FPZ-500).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type ReturnStatus = "draft" | "reviewed" | "filed" | "amended";
/** The filing registration a return belongs to: GST/HST (CRA program account RT) or QST (Revenu Québec). */
export type ReturnKind = "rt" | "qst";
export type ReturnMethod = "regular" | "quick";

/** The lines a person types on the return (instalments, rebates, other debits, adjustments). */
export const ENTRY_LINES = ["104", "107", "110", "111", "113B"] as const;

export interface ReturnLine {
  line: string;
  label: string;
  amount: string;
  /** The line drills to the documents behind it. */
  drill: boolean;
  /** The line is typed on the return. */
  entry: boolean;
  /** The line is a total (bold, ruled above). Older answers leave it out. */
  total?: boolean;
}

/** The form edition a return's lines come from (G-04-T01). */
export interface ReturnForm {
  code: string;
  edition: string;
  authority: string;
  title: string;
  confirmed: boolean;
}

export interface ReturnPeriod {
  id: string;
  start: string;
  end: string;
  label: string;
  status: string;
  due_date: string;
  locked: boolean;
}

export interface ReturnPerson {
  id: string;
  name: string;
}

export interface ReturnVersion {
  id: string;
  version: number;
  status: ReturnStatus;
  current: boolean;
  filed_on: string | null;
  confirmation_no: string;
  amend_reason: string;
}

export interface LineChange {
  line: string;
  was: string;
  now: string;
}

export interface TaxReturn {
  id: string;
  registration: string;
  /** GST/HST (`rt`) or QST; older answers leave it out (GST/HST). */
  registration_type?: ReturnKind;
  /** Detail only: the form edition. */
  form?: ReturnForm | null;
  period: ReturnPeriod;
  version: number;
  status: ReturnStatus;
  method: ReturnMethod;
  is_current: boolean;
  lines: ReturnLine[];
  entries: Record<string, string>;
  prepared_by: ReturnPerson | null;
  prepared_at: string | null;
  reviewed_by: ReturnPerson | null;
  filed_by: ReturnPerson | null;
  filed_on: string | null;
  confirmation_no: string;
  amend_reason: string;
  /** Detail only: every version of the period's return, newest first. */
  versions?: ReturnVersion[];
  /** Detail only, drafts: the lines the books now put differently. */
  changed?: LineChange[];
}

/** A document behind a line, with its share of the line. */
export interface DrillDocument {
  entry: string;
  number: string;
  journal?: string;
  contact?: string;
  date: string;
  type?: string;
  url?: string;
  amount: string;
  detail?: { filed_period?: string };
}

/** One item of the "Ready to file" checklist (G-04-T06). */
export interface ChecklistItem {
  code: string;
  severity: "blocker" | "warning";
  ok: boolean;
  count: number;
  label: string;
  url: string;
}

export interface ReturnChecklist {
  ready: boolean;
  items: ChecklistItem[];
  difference: string;
}

/** A QST registration as the QST returns list gives it. */
export interface QstRegistration {
  id: string;
  type: "qst";
  number: string;
  effective_from: string | null;
  effective_to: string | null;
}

/** A period of the combined GST/HST + QST view (G-04-T09), with its current return. */
export interface CombinedPeriod extends ReturnPeriod {
  kind: string;
  frequency: string;
  return: {
    id: string;
    status: ReturnStatus;
    version: number;
    net_tax: string;
    payment: string;
    refund: string;
  } | null;
}

export interface CombinedRegistration {
  id: string;
  type: ReturnKind;
  number: string;
  frequency: string | null;
  periods: CombinedPeriod[];
}

export interface ReturnRefusal {
  code?: string;
  detail?: string;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/tax/returns`;
const one = (org: string, id: string) => `${base(org)}/${encodeURIComponent(id)}`;

type Result<T> = Promise<ApiResult<T & ReturnRefusal>>;

export const returnsApi = {
  list: (org: string, registration?: string): Result<{ returns: TaxReturn[] }> =>
    apiRequest(
      registration ? `${base(org)}?registration=${encodeURIComponent(registration)}` : base(org),
    ),
  generate: (org: string, period: string, method?: ReturnMethod): Result<TaxReturn> =>
    apiRequest(base(org), { method: "POST", body: method ? { period, method } : { period } }),
  get: (org: string, id: string): Result<TaxReturn> => apiRequest(one(org, id)),
  recalculate: (org: string, id: string, entries?: Record<string, string>): Result<TaxReturn> =>
    apiRequest(`${one(org, id)}/recalculate`, {
      method: "POST",
      body: entries ? { entries } : {},
    }),
  review: (org: string, id: string): Result<TaxReturn> =>
    apiRequest(`${one(org, id)}/review`, { method: "POST", body: {} }),
  sendBack: (org: string, id: string, reason: string): Result<TaxReturn> =>
    apiRequest(`${one(org, id)}/send-back`, { method: "POST", body: { reason } }),
  file: (
    org: string,
    id: string,
    body: { confirmation_no: string; filed_on?: string },
  ): Result<TaxReturn> => apiRequest(`${one(org, id)}/file`, { method: "POST", body }),
  amend: (org: string, id: string, reason: string): Result<TaxReturn> =>
    apiRequest(`${one(org, id)}/amend`, { method: "POST", body: { reason } }),
  drill: (
    org: string,
    id: string,
    line: string,
  ): Result<{ line: string; documents: DrillDocument[] }> =>
    apiRequest(`${one(org, id)}/drill?line=${encodeURIComponent(line)}`),
  checklist: (org: string, id: string): Result<ReturnChecklist> =>
    apiRequest(`${one(org, id)}/checklist`),
  qstList: (
    org: string,
    registration?: string,
  ): Result<{ registrations: QstRegistration[]; returns: TaxReturn[] }> =>
    apiRequest(
      registration
        ? `${base(org)}/qst?registration=${encodeURIComponent(registration)}`
        : `${base(org)}/qst`,
    ),
  qstGenerate: (org: string, period: string): Result<TaxReturn> =>
    apiRequest(`${base(org)}/qst`, { method: "POST", body: { period } }),
  combined: (
    org: string,
    year: number,
  ): Result<{ year: number; registrations: CombinedRegistration[] }> =>
    apiRequest(`${base(org)}/combined?year=${year}`),
  pdfUrl: (org: string, id: string) => `${one(org, id)}/pdf`,
  csvUrl: (org: string, id: string) => `${one(org, id)}/csv`,
  xlsxUrl: (org: string, id: string) => `${one(org, id)}/xlsx`,
};

/** The step a return is at on the stepper: prepare → review → file. */
export const STEPS = ["draft", "reviewed", "filed"] as const;

export function stepIndex(status: ReturnStatus): number {
  if (status === "amended") return 2;
  return STEPS.indexOf(status);
}

/** The worksheet url of a return. */
export const returnUrl = (org: string, id: string) =>
  `/o/${encodeURIComponent(org)}/tax/returns/${encodeURIComponent(id)}`;

/** The returns list of a registration kind: GST/HST, or QST (G-04-T08). */
export const returnsListUrl = (org: string, kind: ReturnKind = "rt") =>
  `/o/${encodeURIComponent(org)}/tax/returns${kind === "qst" ? "/qst" : ""}`;

/** The combined GST/HST + QST period view (G-04-T09). */
export const combinedUrl = (org: string) => `/o/${encodeURIComponent(org)}/tax/returns/combined`;

/** The kind of a return (GST/HST when the answer predates QST returns). */
export const kindOf = (data: Pick<TaxReturn, "registration_type">): ReturnKind =>
  data.registration_type === "qst" ? "qst" : "rt";
