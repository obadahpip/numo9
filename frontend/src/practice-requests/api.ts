/**
 * Client for the document requests API (O-03-T07 / T06): practice side
 * `/api/v1/practice/document-request…` and the organisation's checklist
 * `/api/v1/o/:org/document-requests…`. Every call resolves (never throws on an HTTP error):
 * screens branch on `status`; refusals carry `{detail, code, field?, allowed?, invite?}`.
 */
import { apiRequest, formCsrfToken } from "@/auth/client";

export const REQUESTS_URL = "/api/v1/practice/document-requests";
export const TEMPLATES_URL = "/api/v1/practice/document-request-templates";

export type RequestStatus = "draft" | "sent" | "completed" | "cancelled";
export type ItemStatus = "pending" | "uploaded" | "accepted" | "rejected" | "na";
export const ITEM_STATUSES: ItemStatus[] = ["pending", "uploaded", "accepted", "rejected", "na"];

export interface Progress {
  total: number;
  required: number;
  done: number;
  required_done: number;
  percent: number;
  pending: number;
  uploaded: number;
  accepted: number;
  rejected: number;
  na: number;
}

export interface Person {
  id: string;
  name: string;
}

export interface UploadRow {
  id: string;
  version: number;
  current: boolean;
  duplicate: boolean;
  uploaded_at: string;
  uploaded_by: Person | null;
  document: { id: string; name: string; size: number; mime: string; status: string };
}

export interface RequestItem {
  id: string;
  position: number;
  label: string;
  label_en: string;
  label_fr: string;
  description: string;
  required: boolean;
  due_date: string | null;
  status: ItemStatus;
  status_label: string;
  na_reason: string;
  review_comment: string;
  reviewed_by: Person | null;
  reviewed_at: string | null;
  uploads: UploadRow[];
}

export interface DocRequest {
  id: string;
  number: string;
  title: string;
  message: string;
  status: RequestStatus;
  status_label: string;
  practice: { id: string; name: string };
  organisation: { id: string; name: string };
  tax_year: number | null;
  period: string;
  due_date: string | null;
  sent_at: string | null;
  completed_at: string | null;
  cancelled_reason: string;
  progress: Progress;
}

export interface DocRequestDetail extends DocRequest {
  items: RequestItem[];
  engagement?: { id: string; number: string } | null;
  template?: string | null;
  sent_by?: Person | null;
  owners?: Person[];
  /** The portal upload's answer (O-03-T06). */
  duplicate?: boolean;
  warning?: string;
}

export interface TemplateItem {
  label: string;
  label_fr: string;
  description: string;
  required: boolean;
  due_offset_days: number | null;
}

export interface Template {
  id: string;
  name: string;
  description: string;
  seed_key: string;
  items: TemplateItem[];
}

export interface ClientOrganisation {
  id: string;
  name: string;
  has_owner: boolean;
}

export interface Refusal {
  detail?: string;
  code?: string;
  field?: string;
  allowed?: string[];
  invite?: string;
}

export function refusal(result: { status: number; body: unknown }): string | null {
  const detail = (result.body as Refusal | null)?.detail;
  return result.status >= 400 && typeof detail === "string" ? detail : null;
}

/** One builder row (`key` is the browser's own id for reordering). */
export interface ItemDraft {
  key: string;
  label: string;
  label_fr: string;
  description: string;
  required: boolean;
  due_date: string;
}

export interface RequestInput {
  practice: string;
  organisation: string;
  template: string | null;
  title: string;
  message: string;
  tax_year: number | null;
  period: string;
  due_date: string | null;
  items: Omit<ItemDraft, "key">[];
  send?: boolean;
}

export interface ListFilters {
  organisation?: string;
  status?: RequestStatus[];
  outstanding?: "yes";
  scope?: "mine" | "all";
  q?: string;
}

export function listQuery(practice: string, filters: ListFilters = {}): string {
  const params = new URLSearchParams({ practice });
  for (const [key, value] of Object.entries(filters)) {
    if (Array.isArray(value)) value.forEach((v: string) => params.append(key, v));
    else if (value) params.set(key, String(value));
  }
  return params.toString();
}

export type ReviewAction = "accept" | "reject" | "na" | "reopen";

export const requestsApi = {
  templates: (practice: string) =>
    apiRequest<{ templates: Template[]; organisations: ClientOrganisation[] }>(
      `${TEMPLATES_URL}?practice=${encodeURIComponent(practice)}`,
    ),
  list: (practice: string, filters: ListFilters = {}) =>
    apiRequest<{ count: number; counts: Record<RequestStatus, number>; requests: DocRequest[] }>(
      `${REQUESTS_URL}?${listQuery(practice, filters)}`,
    ),
  create: (body: RequestInput) =>
    apiRequest<DocRequestDetail & Refusal>(REQUESTS_URL, { method: "POST", body }),
  get: (id: string) => apiRequest<DocRequestDetail>(`${REQUESTS_URL}/${id}`),
  update: (id: string, body: Partial<RequestInput>) =>
    apiRequest<DocRequestDetail & Refusal>(`${REQUESTS_URL}/${id}`, { method: "PATCH", body }),
  send: (id: string) =>
    apiRequest<DocRequestDetail & Refusal>(`${REQUESTS_URL}/${id}/send`, { method: "POST" }),
  cancel: (id: string, reason: string) =>
    apiRequest<DocRequestDetail & Refusal>(`${REQUESTS_URL}/${id}/cancel`, {
      method: "POST",
      body: { reason },
    }),
  review: (id: string, item: string, action: ReviewAction, comment = "") =>
    apiRequest<DocRequestDetail & Refusal>(`${REQUESTS_URL}/${id}/items/${item}/review`, {
      method: "POST",
      body: { action, comment },
    }),
};

// ---- the organisation's checklist (portal) ------------------------------------------------------

export function portalUrl(org: string): string {
  return `/api/v1/o/${org}/document-requests`;
}

export const portalApi = {
  list: (org: string) => apiRequest<{ requests: DocRequest[] }>(portalUrl(org)),
  get: (org: string, id: string) => apiRequest<DocRequestDetail>(`${portalUrl(org)}/${id}`),
  notApplicable: (org: string, id: string, item: string, reason: string) =>
    apiRequest<DocRequestDetail & Refusal>(`${portalUrl(org)}/${id}/items/${item}/not-applicable`, {
      method: "POST",
      body: { reason },
    }),
};

export interface UploadAnswer {
  status: number;
  body: (DocRequestDetail & Refusal) | null;
}

/** Upload one file for an item (multipart, XHR so progress can be shown; 0 = network failure). */
export async function uploadItemFile(
  org: string,
  id: string,
  item: string,
  file: File,
  onProgress: (percent: number) => void,
): Promise<UploadAnswer> {
  const token = await formCsrfToken().catch(() => "");
  return new Promise((resolve) => {
    const body = new FormData();
    body.append("file", file);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${portalUrl(org)}/${id}/items/${item}/upload`);
    if (token) xhr.setRequestHeader("X-CSRFToken", token);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    };
    xhr.onload = () => {
      let parsed: (DocRequestDetail & Refusal) | null = null;
      try {
        parsed = JSON.parse(xhr.responseText) as DocRequestDetail & Refusal;
      } catch {
        parsed = null;
      }
      resolve({ status: xhr.status, body: parsed });
    };
    xhr.onerror = () => resolve({ status: 0, body: null });
    xhr.send(body);
  });
}

/** `/p/:practice/document-requests…` and `/o/:org/document-requests…` page URLs. */
export const requestPages = {
  list: (practice: string) => `/p/${practice}/document-requests`,
  outstanding: (practice: string) => `/p/${practice}/document-requests?outstanding=yes`,
  create: (practice: string) => `/p/${practice}/document-requests/new`,
  detail: (practice: string, id: string) => `/p/${practice}/document-requests/${id}`,
  portalList: (org: string) => `/o/${org}/document-requests`,
  portal: (org: string, id: string) => `/o/${org}/document-requests/${id}`,
};

/** Today + `days` as YYYY-MM-DD (local date). */
export function addDays(days: number, from = new Date()): string {
  const date = new Date(from.getFullYear(), from.getMonth(), from.getDate() + days);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}
