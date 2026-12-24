/**
 * Client for the year-end hub (N-08-T20 API, N-08-T21 screen), under
 * `/api/v1/o/<org>/payroll/year-end/<year>`: overview + readiness, slip grids, slip changes
 * (amend / cancel), review / reopen / generate, XML filings and their validation, amended returns,
 * download URLs (XML, slip PDFs, RL-1 CSV). Money arrives as plain text ("68000.00"); a SIN or BN
 * arrives masked ("*** *** 286"). Every call resolves.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type SlipType = "t4" | "t4a" | "t5";
export const SLIP_TYPES: SlipType[] = ["t4", "t4a", "t5"];
export type YearStatus = "open" | "reviewed" | "generated" | "amended";
export type CardStatus = "ready" | "attention" | "blocked" | "info";
export type ReportType = "original" | "amended" | "cancelled";

export interface ReadinessCard {
  key: string;
  status: CardStatus;
  count: number;
  message: string;
  /** Screen that fixes it, relative to the organisation (e.g. "payroll/settings"). */
  fix: string;
}

export interface FilingIssue {
  slip_type: string;
  slip: string;
  holder: string;
  box: string;
  element: string;
  message: string;
  part: string;
}

export interface Filing {
  id: string;
  slip_type: SlipType;
  report_type: "original" | "amended";
  reference: string;
  file_name: string;
  slip_count: number;
  created_at: string | null;
  valid: boolean | null;
  validated_at: string | null;
  schema_version: string;
  issues: FilingIssue[];
  warnings: { code: string; message: string; blocking: boolean }[];
}

export interface TypeOverview {
  label: string;
  slip_count: number;
  amended: number;
  cancelled: number;
  totals: Record<string, string>;
  latest_filing: Filing | null;
  unfiled_changes: number;
  can_build: boolean;
  /** > 5 slips of the type: the CRA requires Internet filing (N-08-T22). */
  efile_required?: boolean;
}

export interface Overview {
  tax_year: number;
  exists: boolean;
  status: YearStatus;
  due_date: string;
  rz_account: string;
  reviewed_at: string | null;
  generated_at: string | null;
  schema_installed: boolean;
  /** Tax year of the organisation's latest pay run; null when it never ran payroll. */
  latest_payroll_year?: number | null;
  readiness: ReadinessCard[];
  types: Record<SlipType, TypeOverview>;
  filings?: Filing[];
  /** Slips issued to employees (N-08-T18). */
  issue?: IssueSummary;
}

export interface IssueSummary {
  can_issue: boolean;
  issued: number;
  employees: number;
  emailed?: number;
  to_issue: number;
  last: string | null;
}

export interface IssueResult {
  issued: number;
  by_type: Record<string, number>;
  withdrawn: number;
  employees: number;
  emailed: number;
  no_email: number;
}

export interface SlipRow {
  id: string;
  slip_type: SlipType;
  report_type: ReportType;
  report_type_code: "O" | "A" | "C";
  is_current: boolean;
  holder: { kind: string; name: string; identifier: string };
  province: string;
  boxes: Record<string, string>;
  box_labels: Record<string, string>;
  details: Record<string, unknown>;
  reason: string;
  replaces: string | null;
  created_at: string | null;
  problems: { code: string; message: string }[];
}

export interface SlipGrid {
  slip_type: SlipType;
  results: SlipRow[];
  summary: {
    slip_count: number;
    totals: Record<string, string>;
    lines: Record<string, string>;
    remittances: string | null;
    difference: string | null;
  };
}

export interface Refusal {
  code?: string;
  detail?: string;
  errors?: Record<string, string[]>;
}

const base = (org: string, year: number) =>
  `/api/v1/o/${encodeURIComponent(org)}/payroll/year-end/${year}`;

export const hubApi = {
  overview: (org: string, year: number): Promise<ApiResult<Overview>> =>
    apiRequest<Overview>(base(org, year)),
  setRzAccount: (org: string, year: number, rz: string): Promise<ApiResult<Overview & Refusal>> =>
    apiRequest<Overview & Refusal>(base(org, year), {
      method: "PATCH",
      body: { rz_account: rz },
    }),
  build: (
    org: string,
    year: number,
  ): Promise<ApiResult<{ results: Record<string, unknown> } & Refusal>> =>
    apiRequest<{ results: Record<string, unknown> } & Refusal>(`${base(org, year)}/build`, {
      method: "POST",
      body: {},
    }),
  slips: (org: string, year: number, type: SlipType): Promise<ApiResult<SlipGrid>> =>
    apiRequest<SlipGrid>(`${base(org, year)}/slips?type=${type}`),
  changeSlip: (
    org: string,
    year: number,
    slip: string,
    body: { boxes?: Record<string, string>; reason?: string },
  ): Promise<ApiResult<SlipRow & Refusal>> =>
    apiRequest<SlipRow & Refusal>(`${base(org, year)}/slips/${slip}`, { method: "PATCH", body }),
  cancelSlip: (
    org: string,
    year: number,
    slip: string,
    reason: string,
  ): Promise<ApiResult<(SlipRow & Refusal) | null>> =>
    apiRequest<(SlipRow & Refusal) | null>(`${base(org, year)}/slips/${slip}/cancel`, {
      method: "POST",
      body: { reason },
    }),
  transition: (
    org: string,
    year: number,
    action: "review" | "reopen" | "generate",
  ): Promise<ApiResult<Overview & Refusal>> =>
    apiRequest<Overview & Refusal>(`${base(org, year)}/${action}`, { method: "POST" }),
  issue: (
    org: string,
    year: number,
  ): Promise<ApiResult<Overview & Refusal & { result?: IssueResult }>> =>
    apiRequest<Overview & Refusal & { result?: IssueResult }>(`${base(org, year)}/issue`, {
      method: "POST",
    }),
  filings: (org: string, year: number): Promise<ApiResult<{ results: Filing[] }>> =>
    apiRequest<{ results: Filing[] }>(`${base(org, year)}/filings`),
  validate: (org: string, year: number, filing: string): Promise<ApiResult<Filing & Refusal>> =>
    apiRequest<Filing & Refusal>(`${base(org, year)}/filings/${filing}/validate`, {
      method: "POST",
    }),
  fileAmendments: (
    org: string,
    year: number,
    type: SlipType,
    note: string,
  ): Promise<ApiResult<Filing & Refusal>> =>
    apiRequest<Filing & Refusal>(`${base(org, year)}/amendments`, {
      method: "POST",
      body: { type, note },
    }),
  xmlUrl: (org: string, year: number, filing: string): string =>
    `${base(org, year)}/filings/${filing}/xml`,
  slipPdfUrl: (org: string, year: number, slip: string): string =>
    `${base(org, year)}/slips/${slip}/pdf`,
  slipsPdfUrl: (org: string, year: number, type: SlipType): string =>
    `${base(org, year)}/slips.pdf?type=${type}`,
  rl1CsvUrl: (org: string, year: number): string => `${base(org, year)}/rl1.csv`,
};
