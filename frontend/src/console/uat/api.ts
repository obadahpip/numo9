/** UAT sign-off sheet (T-02-T03 API, T-02-T04 screen): `/api/v1/platform/uat/…`. */
import { apiRequest, type ApiResult } from "@/auth/client";

export type RowStatus = "not_started" | "passed" | "failed" | "blocked";
export type BlockedReason = "" | "client_input" | "environment" | "dependency" | "other";
export type RunStatus = "open" | "signed" | "accepted_minor" | "deemed";

export interface UserRef {
  id: string;
  name: string;
}

export interface Evidence {
  id: string;
  kind: "file" | "text" | "link";
  filename: string;
  content_type: string;
  size: number;
  text: string;
  url: string;
  created_at: string;
  created_by: UserRef | null;
}

export interface AutomatedResult {
  runner: "pytest" | "playwright";
  test: string;
  file: string;
  outcome: "passed" | "failed" | "skipped" | "error";
  matched_by: "file" | "tag";
  run_url: string;
  commit: string;
  recorded_at: string;
}

export interface AutomatedSummary {
  passed: number;
  failed: number;
  skipped: number;
  error: number;
  /** Linked tests and none failed (T-02-T28). */
  green: boolean;
  run_url: string;
  commit: string;
  recorded_at: string | null;
}

export interface UatRow {
  id: string;
  ref: string;
  component: string;
  deliverable: string;
  kind: "criterion" | "gap";
  criterion_source: "plan" | "script";
  criterion: string;
  script_ref: string;
  steps: string;
  test_data: string;
  expected: string;
  gap_refs: string;
  deep_link: string;
  status: RowStatus;
  blocked_reason: BlockedReason;
  tester: UserRef | null;
  tested_at: string | null;
  defect_url: string;
  notes: string;
  evidence: Evidence[];
  /** Latest CI results linked to the row (evidence pull, T-02-T28). */
  automated: AutomatedResult[];
  automated_summary: AutomatedSummary;
}

export interface Progress {
  total: number;
  not_started: number;
  passed: number;
  failed: number;
  blocked: number;
}

export interface ComponentProgress extends Progress {
  component: string;
}

export interface UatRun {
  id: string;
  name: string;
  phase: number;
  environment: string;
  environment_url: string;
  status: RunStatus;
  delivered_at: string | null;
  deemed_acceptance_on: string | null;
  signed_by: UserRef | null;
  signed_name: string;
  signed_at: string | null;
  minor_defects: string;
  progress: Progress;
}

export interface UatRunDetail extends UatRun {
  components: ComponentProgress[];
  rows: UatRow[];
  can_sign: boolean;
}

export interface ApiErrorBody {
  code?: string;
  detail?: string;
}

export interface RowFilters {
  component?: string;
  status?: RowStatus[];
  mine?: boolean;
  q?: string;
}

const API = "/api/v1/platform/uat";

export const listRuns = (): Promise<ApiResult<{ runs: UatRun[] }>> =>
  apiRequest<{ runs: UatRun[] }>(`${API}/runs`);

export function runQuery(filters: RowFilters): string {
  const params = new URLSearchParams();
  if (filters.component) params.append("component", filters.component);
  for (const status of filters.status ?? []) params.append("status", status);
  if (filters.mine) params.set("mine", "1");
  if (filters.q) params.set("q", filters.q);
  const text = params.toString();
  return text ? `?${text}` : "";
}

export const getRun = (id: string, filters: RowFilters = {}): Promise<ApiResult<UatRunDetail>> =>
  apiRequest<UatRunDetail>(`${API}/runs/${id}${runQuery(filters)}`);

export interface RowUpdate {
  status?: RowStatus;
  blocked_reason?: BlockedReason;
  defect_url?: string;
  notes?: string;
}

export const updateRow = (
  id: string,
  update: RowUpdate,
): Promise<ApiResult<UatRow | ApiErrorBody>> =>
  apiRequest(`${API}/rows/${id}`, { method: "PATCH", body: update });

export const addTextEvidence = (
  rowId: string,
  body: { text: string } | { url: string },
): Promise<ApiResult<Evidence | ApiErrorBody>> =>
  apiRequest(`${API}/rows/${rowId}/evidence`, { method: "POST", body });

export function addFileEvidence(
  rowId: string,
  file: File,
): Promise<ApiResult<Evidence | ApiErrorBody>> {
  const form = new FormData();
  form.append("file", file, file.name);
  return apiRequest(`${API}/rows/${rowId}/evidence`, { method: "POST", body: form });
}

export const removeEvidence = (id: string): Promise<ApiResult<unknown>> =>
  apiRequest(`${API}/evidence/${id}`, { method: "DELETE" });

export const evidenceFileUrl = (id: string): string => `${API}/evidence/${id}/file`;

/** Repository whose issue tracker receives UAT defects (`.github/ISSUE_TEMPLATE/uat-defect.yml`). */
export const DEFECT_REPO = process.env.NEXT_PUBLIC_UAT_DEFECT_REPO ?? "obadahpip/numo9";

/**
 * A new GitHub issue from the UAT defect template, pre-filled with the row's reference, run,
 * criterion, steps and expected result (issue forms take field values from the query string).
 */
export function defectIssueUrl(run: Pick<UatRun, "name">, row: UatRow): string {
  const params = new URLSearchParams({
    template: "uat-defect.yml",
    title: `[UAT ${row.ref}] `,
    labels: "uat,defect",
    row_ref: row.ref,
    run: run.name,
    criterion: row.criterion,
    steps: row.steps,
    expected: row.expected,
  });
  return `https://github.com/${DEFECT_REPO}/issues/new?${params.toString()}`;
}

export interface SignRequest {
  name: string;
  decision: "signed" | "accepted_minor";
  minor_defects?: string;
}

export const signRun = (id: string, body: SignRequest): Promise<ApiResult<UatRun | ApiErrorBody>> =>
  apiRequest(`${API}/runs/${id}/sign`, { method: "POST", body });

export const updateRun = (
  id: string,
  body: { delivered_at?: string | null; environment_url?: string },
): Promise<ApiResult<UatRun | ApiErrorBody>> =>
  apiRequest(`${API}/runs/${id}`, { method: "PATCH", body });

/** The sheet as XLSX or PDF with the screen's filters ("export equals screen", T-02-T05). */
export const exportUrl = (id: string, kind: "xlsx" | "pdf", filters: RowFilters = {}): string =>
  `${API}/runs/${id}/export/${kind}${runQuery(filters)}`;
