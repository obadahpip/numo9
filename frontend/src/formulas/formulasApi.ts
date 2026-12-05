/**
 * Client for the Formula Registry APIs (H-11-T11, ADR-0014), under `/api/v1/o/<org>/formulas`:
 * the versions an organisation sees (its own, its practices', Numo9's defaults), drafts (create,
 * edit, new version from another), approve and retire, the test console (`/test` on a saved
 * version, `/check` on an unsaved draft). Every call resolves (never throws on an HTTP error).
 * Numbers are decimal strings.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

const enc = encodeURIComponent;
const base = (org: string) => `/api/v1/o/${enc(org)}/formulas`;

export type FormulaStatus = "draft" | "approved" | "retired";
export type FormulaScope = "platform" | "practice" | "organisation";

/** One declared input of a formula: the variable, its label and unit, range and sample. */
export interface FormulaInput {
  name: string;
  label: string;
  unit: string;
  min: string | null;
  max: string | null;
  exclusive_min: boolean;
  sample: string | null;
}

export interface Formula {
  id: string;
  key: string;
  version: number;
  name: string;
  description: string;
  expression: string;
  inputs: FormulaInput[];
  output_unit: string;
  status: FormulaStatus;
  scope: FormulaScope;
  owner: string | null;
  effective_from: string;
  source_note: string;
  is_default: boolean;
  author: string | null;
  approved_by: string | null;
  approved_at: string | null;
  retired_at: string | null;
  created_at: string;
  /** The version the organisation's figures use today. */
  in_use: boolean;
  /** The organisation's own version and the person may manage formulas (edit a draft, retire). */
  can_edit: boolean;
  /** The person may approve formulas and didn't write this version. */
  can_approve: boolean;
}

export interface FormulaDetail extends Formula {
  /** Every version of the key the organisation sees, newest first. */
  history: Formula[];
}

export interface FormulaList {
  results: Formula[];
}

export interface FormulaDraft {
  key: string;
  name: string;
  description?: string;
  expression: string;
  inputs: FormulaInput[];
  output_unit: string;
  effective_from: string;
  source_note?: string;
  /** Start from this version (a new version of its key for the organisation). */
  from?: string;
}

export interface FieldError {
  field: string;
  code: string;
  detail: string;
}

export interface FormulaRefusal {
  code?: string;
  detail?: string;
  field?: string;
  errors?: FieldError[];
}

export interface CheckResult {
  variables: string[];
  unused: string[];
  sample_result: string;
}

export interface TestResult {
  value: string;
  output_unit: string;
  inputs: Record<string, string>;
}

export const formulasApi = {
  list: (org: string, params: { key?: string; status?: string } = {}) => {
    const pairs = Object.entries(params).filter(([, v]) => v);
    const q = pairs.length ? `?${new URLSearchParams(pairs as [string, string][])}` : "";
    return apiRequest<FormulaList>(`${base(org)}${q}`);
  },
  get: (org: string, id: string): Promise<ApiResult<FormulaDetail>> =>
    apiRequest<FormulaDetail>(`${base(org)}/${enc(id)}`),
  create: (org: string, draft: FormulaDraft): Promise<ApiResult<Formula & FormulaRefusal>> =>
    apiRequest<Formula & FormulaRefusal>(base(org), { method: "POST", body: draft }),
  update: (
    org: string,
    id: string,
    draft: Partial<FormulaDraft>,
  ): Promise<ApiResult<Formula & FormulaRefusal>> =>
    apiRequest<Formula & FormulaRefusal>(`${base(org)}/${enc(id)}`, {
      method: "PATCH",
      body: draft,
    }),
  approve: (org: string, id: string): Promise<ApiResult<Formula & FormulaRefusal>> =>
    apiRequest<Formula & FormulaRefusal>(`${base(org)}/${enc(id)}/approve`, { method: "POST" }),
  retire: (org: string, id: string): Promise<ApiResult<Formula & FormulaRefusal>> =>
    apiRequest<Formula & FormulaRefusal>(`${base(org)}/${enc(id)}/retire`, { method: "POST" }),
  test: (
    org: string,
    id: string,
    inputs: Record<string, string>,
  ): Promise<ApiResult<TestResult & FormulaRefusal>> =>
    apiRequest<TestResult & FormulaRefusal>(`${base(org)}/${enc(id)}/test`, {
      method: "POST",
      body: { inputs },
    }),
  check: (
    org: string,
    expression: string,
    inputs: FormulaInput[],
  ): Promise<ApiResult<CheckResult & FormulaRefusal>> =>
    apiRequest<CheckResult & FormulaRefusal>(`${base(org)}/check`, {
      method: "POST",
      body: { expression, inputs },
    }),
};

/** The first readable message of a refusal (field errors first). */
export function refusalMessage(body: FormulaRefusal | null | undefined): string {
  if (!body) return "";
  if (body.errors?.length) return body.errors[0]!.detail;
  return typeof body.detail === "string" ? body.detail : "";
}
