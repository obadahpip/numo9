/**
 * Client for the HR documents API (M-05), under `/api/v1/o/<org>/hr-documents/`: letter
 * templates, the merge-field registry, the live preview and generated letters. Every call
 * resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export interface LetterTemplate {
  id: string;
  key: string;
  letter_type: string;
  language: "en-ca" | "fr-ca";
  name: string;
  subject: string;
  body: string;
  version: number;
  is_builtin: boolean;
  i18n_key: string;
  active: boolean;
  archived: boolean;
  /** An unwritten language variant (M-05-T11): letters use the English text until it is written. */
  slot: boolean;
  updated_at: string;
}

export interface MergeField {
  key: string;
  tag: string;
  label: string;
  kind: string;
  typed: boolean;
}

export interface FieldGroup {
  key: string;
  label: string;
  fields: MergeField[];
}

export interface Problem {
  tag: string;
  code: string;
  message: string;
}

export interface MissingField {
  key: string;
  label: string;
  group: string;
  group_label: string;
  typed: boolean;
  hint: string;
}

export interface Preview {
  html: string;
  problems: Problem[];
  missing: MissingField[];
}

export interface TemplateDraft {
  name: string;
  subject: string;
  body: string;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/hr-documents`;

export const hrdocsApi = {
  templates: (org: string): Promise<ApiResult<{ results: LetterTemplate[] }>> =>
    apiRequest(`${base(org)}/templates`),
  updateTemplate: (
    org: string,
    id: string,
    body: Partial<TemplateDraft & { active: boolean }>,
  ): Promise<ApiResult<LetterTemplate>> =>
    apiRequest(`${base(org)}/templates/${id}`, { method: "PATCH", body }),
  fields: (org: string): Promise<ApiResult<{ groups: FieldGroup[] }>> =>
    apiRequest(`${base(org)}/fields`),
  preview: (
    org: string,
    body: TemplateDraft & { language: string; worker?: string | null },
  ): Promise<ApiResult<Preview>> =>
    apiRequest(`${base(org)}/templates/preview`, { method: "POST", body }),
};

/** Insert `tag` into `text` in place of the selection [start, end); returns the new text and
 * the caret position just after the tag. */
export function insertAt(
  text: string,
  tag: string,
  start: number,
  end: number = start,
): { text: string; caret: number } {
  const from = Math.max(0, Math.min(start, text.length));
  const to = Math.max(from, Math.min(end, text.length));
  return { text: text.slice(0, from) + tag + text.slice(to), caret: from + tag.length };
}

/** Field errors of a refused save (`{field: [message]}`) as one sentence. */
export function errorText(body: unknown): string {
  if (!body || typeof body !== "object") return "";
  const data = body as Record<string, unknown>;
  if (typeof data.detail === "string") return data.detail;
  return Object.values(data)
    .flatMap((v) => (Array.isArray(v) ? v : []))
    .map(String)
    .join(" ");
}
