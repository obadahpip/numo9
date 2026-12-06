/**
 * Client for the onboarding / offboarding API (M-04-T10), under `/api/v1/o/<org>/people/`:
 * checklists and their tasks, TD1 forms (helper, capture, live claim code, signed copies), direct
 * deposit (masked only) and the offboarding state and wizard (M-04-T09). Every call resolves (never
 * throws on an HTTP error). Shapes mirror `numo9/people/onboarding_api.py`.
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

/** ROE reason code (block 16) offered in step 1 of the offboarding wizard. */
export interface ReasonCode {
  code: string;
  group: string;
  name: string;
  needs_comment: boolean;
}

export interface RunRef {
  id: string;
  number: string;
  status: string;
  pay_date: string;
}

export interface RoeRef {
  id: string;
  status: string;
  reason: string;
  due_on: string;
}

export type SkipReason = "permission" | "feature" | "contractor" | "not_requested";

export interface OffboardingResult {
  checklist: string | null;
  final_run: RunRef | null;
  final_run_created: boolean;
  roe: RoeRef | null;
  roe_created: boolean;
  roe_missing: string[];
  skipped: Partial<Record<"final_pay" | "roe", SkipReason>>;
  ticked: string[];
}

export interface OffboardingState {
  worker: PersonRef & { status: string; type: string; hire_date: string };
  last_day: string | null;
  reason: string;
  checklists: (ChecklistSummary & { final_pay_tasks: ChecklistItem[]; complete: boolean })[];
  wizard_available: boolean;
  reasons: ReasonCode[];
  final_run: RunRef | null;
  roe: RoeRef | null;
  self_service_ends_on: string | null;
  self_service_days: number;
  result?: OffboardingResult;
}

export interface FinalPayStep {
  employee: boolean;
  schedule: { id: string; name: string } | null;
  pay_date: string;
  regular_run: { id: string; number: string } | null;
  vacation: { policy: string; amount: string; days: string } | null;
  hours_after_last_day: string;
  final_run: RunRef | null;
  self_service_ends_on: string;
}

export interface OffboardingInput {
  worker: string;
  last_day: string;
  reason_code: string;
  note: string;
  pay_date: string | null;
  severance: string;
  pay_in_lieu: string;
  access_revoked: boolean;
  equipment_returned: boolean;
  create_roe: boolean;
}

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
  offboarding: (org: string, worker: string): Promise<ApiResult<OffboardingState>> =>
    apiRequest(`${base(org)}/offboarding?worker=${encodeURIComponent(worker)}`),
  finalPay: (org: string, worker: string, lastDay: string): Promise<ApiResult<FinalPayStep>> =>
    apiRequest(
      `${base(org)}/offboarding/preview?worker=${encodeURIComponent(worker)}&last_day=${lastDay}`,
    ),
  offboard: (
    org: string,
    body: OffboardingInput,
  ): Promise<ApiResult<OffboardingState | FieldErrors>> =>
    apiRequest(`${base(org)}/offboarding`, { method: "POST", body }),
  attachSigned: (org: string, claim: string, document: string): Promise<ApiResult<TD1Claim>> =>
    apiRequest(`${base(org)}/td1/${encodeURIComponent(claim)}/signed-forms`, {
      method: "POST",
      body: { document },
    }),
};
