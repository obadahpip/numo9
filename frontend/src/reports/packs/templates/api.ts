/** Engagement templates API (K-06-T08): versions, placeholders, practice drafts, publish, preview. */
import { apiRequest, type ApiResult } from "@/auth/client";

export interface EngagementTemplate {
  id: string;
  type: "ntr" | "compilation" | "review";
  type_label: string;
  scope: "numo9" | "practice";
  practice: { id: string; name: string } | null;
  language: string;
  version: number;
  label: string;
  name: string;
  body: string;
  status: "draft" | "published" | "superseded";
  review_status: "" | "pending_client_review" | "approved";
  based_on: string | null;
  in_use: boolean;
  placeholders: { used: string[]; unknown: { name: string; line: number }[] };
  published_at: string | null;
  updated_at: string | null;
}

export interface Placeholder {
  name: string;
  label: string;
  value: string;
}

export interface Preview {
  blocks: { type: "heading" | "paragraph" | "signature"; text: string }[];
  unknown: { name: string; line: number }[];
  missing: string[];
}

export interface Refusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

const base = (org: string, rest = "") =>
  `/api/v1/o/${encodeURIComponent(org)}/reports/engagement-templates${rest}`;

export const templatesApi = {
  list: (org: string): Promise<ApiResult<{ results: EngagementTemplate[] }>> =>
    apiRequest(base(org)),
  placeholders: (org: string): Promise<ApiResult<{ placeholders: Placeholder[] }>> =>
    apiRequest(base(org, "/placeholders")),
  newDraft: (org: string, from: string): Promise<ApiResult<EngagementTemplate & Refusal>> =>
    apiRequest(base(org), { method: "POST", body: { base: from } }),
  update: (
    org: string,
    id: string,
    body: { name?: string; body?: string },
  ): Promise<ApiResult<EngagementTemplate & Refusal>> =>
    apiRequest(base(org, `/${encodeURIComponent(id)}`), { method: "PUT", body }),
  publish: (org: string, id: string): Promise<ApiResult<EngagementTemplate & Refusal>> =>
    apiRequest(base(org, `/${encodeURIComponent(id)}/publish`), { method: "POST" }),
  preview: (org: string, id: string, body?: string): Promise<ApiResult<Preview>> =>
    apiRequest(base(org, `/${encodeURIComponent(id)}/preview`), {
      method: "POST",
      body: body === undefined ? {} : { body },
    }),
};
