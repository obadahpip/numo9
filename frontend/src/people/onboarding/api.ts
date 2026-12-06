/**
 * Client for the onboarding / offboarding API (M-04-T10), under `/api/v1/o/<org>/people/`:
 * checklists and their tasks, TD1 forms (helper, capture, live claim code, signed copies), direct
 * deposit (masked only) and the offboarding state. Every call resolves (never throws on an HTTP
 * error). Shapes mirror `numo9/people/onboarding_api.py`.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type ChecklistKind = "onboarding" | "offboarding";
export type ItemStatus = "open" | "done" | "skipped";
export type OwnerRole = "hr" | "payroll" | "manager" | "employee" | "it";
export type ItemAction = "complete" | "skip" | "reopen";

export interface PersonRef {
  id: string;
  name: string;
}

export interface ChecklistProgress {
  done: number;
  skipped: number;
  total: number;
  required_open: number;
  percent: number;
  text: string;
}

export interface ChecklistSummary {
  id: string;
  worker: PersonRef;
  kind: ChecklistKind;
  name: string;
  anchor_date: string;
  status: "open" | "complete";
  completed_at: string | null;
  progress: ChecklistProgress;
}

export interface ChecklistItem {
  code: string;
  position: number;
  title: string;
  description: string;
  owner_role: OwnerRole;
  owner_label: string;
  due_date: string;
  status: ItemStatus;
  status_label: string;
  overdue: boolean;
  overdue_days: number;
  required: boolean;
  note: string;
  completed_by: PersonRef | null;
  completed_at: string | null;
  label: string;
}

export interface Checklist extends ChecklistSummary {
  template: string;
  items: ChecklistItem[];
  my_roles: OwnerRole[];
  today: string;
}

export interface TD1Line {
  key: string;
  line: string;
  label: string;
  guidance: string;
}

export interface TD1Form {
  jurisdiction: string;
  form_name: string;
  lines: TD1Line[];
  basic_personal_amount: string | null;
  on_file: boolean;
}

export interface FileRef {
  id: string;
  name: string;
  status: string;
  size: number;
}

export interface TD1Claim {
  id: string;
  worker: string;
  jurisdiction: string;
  form_name: string;
  tax_year: number;
  effective_from: string;
  total_claim_amount: string;
  lines: Record<string, string>;
  claim_code: string;
  claim_code_edition: string;
  additional_tax: string;
  multiple_employers: boolean;
  non_resident: boolean;
  exempt: boolean;
  prescribed_zone: boolean;
  source: "hr" | "self_service";
  signed_on: string | null;
  signed_forms: FileRef[];
  updated_at: string;
}

export interface TD1Answer {
  worker: PersonRef;
  tax_year: number;
  province: string;
  forms: TD1Form[];
  edition: string | null;
  claims: TD1Claim[];
  missing: string[];
  missing_message: string;
  flags_help: Record<string, string>;
}

export interface TD1Input {
  worker: string;
  jurisdiction: string;
  tax_year: number;
  total_claim_amount: string;
  lines: Record<string, string>;
  additional_tax: string;
  multiple_employers: boolean;
  non_resident: boolean;
  exempt: boolean;
  prescribed_zone: boolean;
  signed_on?: string | null;
  effective_from?: string | null;
}

export interface CodePreview {
  code: string;
  tc: string | null;
  from_table: boolean;
  edition: string | null;
  reason: string;
}

export type FieldErrors = Record<string, string[]>;

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/people`;

export const onboardingApi = {
  checklists: (org: string, worker: string): Promise<ApiResult<{ results: ChecklistSummary[] }>> =>
    apiRequest(`${base(org)}/checklists?worker=${encodeURIComponent(worker)}`),
  checklist: (org: string, id: string): Promise<ApiResult<Checklist>> =>
    apiRequest(`${base(org)}/checklists/${encodeURIComponent(id)}`),
  act: (
    org: string,
    id: string,
    code: string,
    action: ItemAction,
    note = "",
  ): Promise<ApiResult<Checklist | FieldErrors>> =>
    apiRequest(`${base(org)}/checklists/${encodeURIComponent(id)}/items/${code}`, {
      method: "POST",
      body: { action, note },
    }),
  td1: (org: string, worker: string, year: number): Promise<ApiResult<TD1Answer>> =>
    apiRequest(`${base(org)}/td1?worker=${encodeURIComponent(worker)}&tax_year=${year}`),
  capture: (org: string, body: TD1Input): Promise<ApiResult<TD1Claim | FieldErrors>> =>
    apiRequest(`${base(org)}/td1`, { method: "POST", body }),
  preview: (
    org: string,
    body: {
      jurisdiction: string;
      tax_year: number;
      total_claim_amount: string;
      exempt: boolean;
    },
  ): Promise<ApiResult<CodePreview>> =>
    apiRequest(`${base(org)}/td1/preview`, { method: "POST", body }),
  attachSigned: (org: string, claim: string, document: string): Promise<ApiResult<TD1Claim>> =>
    apiRequest(`${base(org)}/td1/${encodeURIComponent(claim)}/signed-forms`, {
      method: "POST",
      body: { document },
    }),
};
