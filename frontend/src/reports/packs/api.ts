/**
 * Management packs API (K-06-T08): `reports/packs` (definitions, the section palette, runs,
 * the PDF, publishing) and `reports/engagement-templates` (versions, placeholders, practice
 * drafts, publish, preview).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export interface OptionSpec {
  name: string;
  kind: "text" | "longtext" | "choice" | "bool" | "int" | "date";
  default: unknown;
  choices: string[];
  required: boolean;
}

export interface SectionTypeInfo {
  key: string;
  label: string;
  description: string;
  options: OptionSpec[];
  feature: string | null;
  owner: string;
  group: "reports" | "other" | string;
  available: boolean;
}

export interface Palette {
  sections: SectionTypeInfo[];
  reports: { id: string; name: string; available: boolean }[];
}

export interface PackSection {
  id?: string;
  key: string;
  title: string;
  options: Record<string, unknown>;
}

export interface PackOptions {
  cover: boolean;
  contents: boolean;
  title: string;
  subtitle: string;
  branding: "practice" | "none";
}

export interface PackRun {
  id: string;
  pack: string;
  status: "queued" | "running" | "succeeded" | "failed";
  state: "draft" | "published";
  params: { date_from: string; date_to: string; book: "accounting" | "tax" };
  snapshot_at: string | null;
  pages: number | null;
  file_name: string | null;
  file_size: number | null;
  duration_ms: number | null;
  error: { code: string; detail: string } | null;
  job: { id: string; status: string; done: number; total: number | null } | null;
  created_at: string | null;
  created_by: { name: string } | null;
  published_at: string | null;
  published_by: { name: string } | null;
}

export interface PackDefinition {
  id: string;
  name: string;
  description: string;
  sections: PackSection[];
  options: PackOptions;
  default_params: { period: string; book: "accounting" | "tax" };
  updated_at: string | null;
  last_run: PackRun | null;
}

export interface PackInput {
  name: string;
  description: string;
  sections: PackSection[];
  options: PackOptions;
  default_params: { period: string; book: "accounting" | "tax" };
}

export interface Refusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

const reports = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/reports`;
const packs = (org: string, rest = "") => `${reports(org)}/packs${rest}`;

export const packsApi = {
  list: (org: string): Promise<ApiResult<{ results: PackDefinition[] }>> => apiRequest(packs(org)),
  palette: (org: string): Promise<ApiResult<Palette>> => apiRequest(packs(org, "/sections")),
  get: (org: string, id: string): Promise<ApiResult<PackDefinition & Refusal>> =>
    apiRequest(packs(org, `/${encodeURIComponent(id)}`)),
  create: (org: string, body: PackInput): Promise<ApiResult<PackDefinition & Refusal>> =>
    apiRequest(packs(org), { method: "POST", body }),
  update: (
    org: string,
    id: string,
    body: PackInput,
  ): Promise<ApiResult<PackDefinition & Refusal>> =>
    apiRequest(packs(org, `/${encodeURIComponent(id)}`), { method: "PUT", body }),
  runs: (org: string, id: string): Promise<ApiResult<{ results: PackRun[] }>> =>
    apiRequest(packs(org, `/${encodeURIComponent(id)}/runs`)),
  generate: (
    org: string,
    id: string,
    body: { date_from?: string; date_to?: string; book?: string },
  ): Promise<ApiResult<PackRun & Refusal>> =>
    apiRequest(packs(org, `/${encodeURIComponent(id)}/runs`), { method: "POST", body }),
  publish: (org: string, run: string): Promise<ApiResult<PackRun & Refusal>> =>
    apiRequest(packs(org, `/runs/${encodeURIComponent(run)}/publish`), { method: "POST" }),
  fileUrl: (org: string, run: string): string =>
    packs(org, `/runs/${encodeURIComponent(run)}/file`),
};

export function toInput(pack: PackDefinition): PackInput {
  return {
    name: pack.name,
    description: pack.description,
    sections: pack.sections,
    options: pack.options,
    default_params: pack.default_params,
  };
}

/** Move the item at `from` to `to` (both indexes in the list before the move). */
export function moved<T>(list: readonly T[], from: number, to: number): T[] {
  if (from === to || from < 0 || from >= list.length || to < 0 || to >= list.length)
    return [...list];
  const copy = [...list];
  const [item] = copy.splice(from, 1);
  copy.splice(to, 0, item as T);
  return copy;
}

/** A section's default options from its type. */
export function defaultOptions(type: SectionTypeInfo, extra: Record<string, unknown> = {}) {
  const options: Record<string, unknown> = {};
  for (const spec of type.options) options[spec.name] = spec.default ?? null;
  return { ...options, ...extra };
}
