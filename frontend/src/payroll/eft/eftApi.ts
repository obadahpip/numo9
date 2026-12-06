/**
 * Client for the EFT endpoints (N-06-T09): a pay run's direct-deposit file (`GET` / `POST
 * /api/v1/o/<org>/payroll/runs/<id>/eft-file`, the download URL) and the CPA 005 decoder (`POST
 * /api/v1/o/<org>/eft/decode`). Money arrives as plain text ("5037.07"); bank numbers never
 * reach the browser except inside the downloaded file. Every call resolves.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export interface EftOriginator {
  id: string;
  name: string;
  institution: string;
  /** Masked: "•••• 2345". */
  originator_id: string;
  is_default: boolean;
}

export interface EftPerson {
  worker: string;
  name: string;
  net: string;
  reason: string;
  reason_label: string;
}

export interface EftFile {
  id: string;
  file_name: string;
  file_creation_number: number;
  creation_date: string;
  due_date: string;
  payment_count: number;
  total: string;
  sha256: string;
  status: "generated" | "superseded";
  originator: { id: string; name: string };
  created_by: string | null;
  download_count: number;
}

export interface EftSummary {
  run: { id: string; number: string; status: string };
  posted: boolean;
  due_date: string;
  count: number;
  total: string;
  excluded: EftPerson[];
  blocking: EftPerson[];
  originators: EftOriginator[];
  originator: string | null;
  next_file_number: number | null;
  file: EftFile | null;
  created?: boolean;
}

export interface EftRefusal {
  code?: string;
  detail?: string;
  problems?: Array<{ name?: string; payee?: string; message?: string; reason_label?: string }>;
}

export interface FieldShown {
  name: string;
  start: number;
  end: number;
  kind: "a" | "n";
  value: string;
}

export interface DecodedRecord {
  record: number;
  type: string;
  fields: FieldShown[];
  creation_date?: string | null;
  segments: Array<{
    segment: number;
    fields: FieldShown[];
    amount_cents: number | null;
    due_date: string | null;
  }>;
}

export interface Decoded {
  valid: boolean;
  records: DecodedRecord[];
  problems: Array<{ record: number; field: string; message: string }>;
  totals: {
    credit_value: number;
    credit_count: number;
    debit_value: number;
    debit_count: number;
    records: number;
  };
}

export function eftFileUrl(org: string, run: string, action = ""): string {
  const base = `/api/v1/o/${encodeURIComponent(org)}/payroll/runs/${encodeURIComponent(run)}/eft-file`;
  return action ? `${base}/${action}` : base;
}

export const eftApi = {
  summary: (org: string, run: string): Promise<ApiResult<EftSummary>> =>
    apiRequest<EftSummary>(eftFileUrl(org, run)),
  generate: (
    org: string,
    run: string,
    input: { originator: string | null; regenerate?: boolean; reason?: string },
  ): Promise<ApiResult<EftSummary | EftRefusal>> =>
    apiRequest<EftSummary | EftRefusal>(eftFileUrl(org, run), { method: "POST", body: input }),
  downloadUrl: (org: string, run: string): string => eftFileUrl(org, run, "download"),
  decode: (org: string, content: string): Promise<ApiResult<Decoded | EftRefusal>> =>
    apiRequest<Decoded | EftRefusal>(`/api/v1/o/${encodeURIComponent(org)}/eft/decode`, {
      method: "POST",
      body: { content },
    }),
};
