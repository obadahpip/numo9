/**
 * Client for the platform console's CRA payroll tables (N-12-T13):
 * `/api/v1/platform/payroll-editions…` — list, upload (multipart), detail, validate, reopen,
 * delete a draft, diff against the edition in force before it, activate. Every call resolves
 * (never throws on an HTTP error); decimals arrive as plain text.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type EditionStatus = "draft" | "validated" | "active" | "superseded";

export interface Person {
  name: string;
  email: string;
}

/** One problem of a file or an edition: where it is and what to fix. */
export interface RowProblem {
  sheet: string;
  row: number | null;
  field: string;
  message: string;
  code: string;
}

export interface EditionSummary {
  id: string;
  name: string;
  tax_year: number;
  effective_from: string;
  effective_until: string | null;
  status: EditionStatus;
  status_label: string;
}

export interface Edition extends EditionSummary {
  source_name: string;
  source_format: string;
  checksum: string;
  confirmed: boolean;
  uploaded_by: Person | null;
  uploaded_at: string;
  validated_at: string | null;
  activated_by: Person | null;
  activated_at: string | null;
  superseded_at: string | null;
  problems: number;
  can_activate: boolean;
  uploaded_by_you: boolean;
}

export interface EditionDetail extends Edition {
  metadata: Record<string, unknown>;
  validation_report: RowProblem[];
  figures: Record<string, number>;
  /** Only in the activation answer: the editions it superseded. */
  superseded?: EditionSummary[];
}

export type ChangeKind = "changed" | "added" | "removed";

export interface DiffEntry {
  section: string;
  key: string;
  field: string;
  old: string | null;
  new: string | null;
  change: ChangeKind;
}

export interface EditionDiff {
  edition: EditionSummary;
  previous: EditionSummary | null;
  changes: DiffEntry[];
  counts: Record<ChangeKind, number>;
}

/** A refusal: `{"<field>": [message], code}`, plus the row-level `errors` of an unreadable file. */
export interface EditionRefusal {
  code?: string;
  detail?: string;
  errors?: RowProblem[];
  [field: string]: unknown;
}

export const EDITIONS_API = "/api/v1/platform/payroll-editions";

const one = (id: string) => `${EDITIONS_API}/${encodeURIComponent(id)}`;

export const templateUrl = (kind: "xlsx" | "schema"): string =>
  `${EDITIONS_API}/template?kind=${kind}`;

export const editionsApi = {
  list: (): Promise<ApiResult<{ editions: Edition[] }>> =>
    apiRequest<{ editions: Edition[] }>(EDITIONS_API),
  upload: (file: File): Promise<ApiResult<EditionDetail | EditionRefusal>> => {
    const form = new FormData();
    form.append("file", file);
    return apiRequest(EDITIONS_API, { method: "POST", body: form });
  },
  get: (id: string): Promise<ApiResult<EditionDetail>> => apiRequest<EditionDetail>(one(id)),
  validate: (id: string): Promise<ApiResult<EditionDetail | EditionRefusal>> =>
    apiRequest(`${one(id)}/validate`, { method: "POST" }),
  reopen: (id: string): Promise<ApiResult<EditionDetail | EditionRefusal>> =>
    apiRequest(`${one(id)}/reopen`, { method: "POST" }),
  remove: (id: string): Promise<ApiResult<EditionRefusal | null>> =>
    apiRequest(one(id), { method: "DELETE" }),
  diff: (id: string): Promise<ApiResult<EditionDiff>> => apiRequest<EditionDiff>(`${one(id)}/diff`),
  activate: (
    id: string,
    effectiveFrom: string,
  ): Promise<ApiResult<EditionDetail | EditionRefusal>> =>
    apiRequest(`${one(id)}/activate`, {
      method: "POST",
      body: effectiveFrom ? { effective_from: effectiveFrom } : {},
    }),
};

/** The refusal's message as the API worded it (first field message, else `detail`). */
export function refusalText(body: unknown): string {
  if (!body || typeof body !== "object") return "";
  const value = body as EditionRefusal;
  for (const [key, item] of Object.entries(value)) {
    if (key === "code" || key === "errors") continue;
    if (Array.isArray(item) && typeof item[0] === "string") return item[0];
  }
  return typeof value.detail === "string" ? value.detail : "";
}
