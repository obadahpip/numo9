/**
 * Client for the engagements API (O-02-T11): `/api/v1/practice/engagements…`. Every call resolves
 * (never throws on an HTTP error): screens branch on `status`; refusals carry
 * `{detail, code, allowed?}` (409 for a refused move).
 */
import { apiRequest } from "@/auth/client";

export const ENGAGEMENTS_URL = "/api/v1/practice/engagements";

export type EngagementStatus =
  | "proposed"
  | "awaiting_signature"
  | "engaged"
  | "in_progress"
  | "in_review"
  | "completed"
  | "billed"
  | "cancelled";

/** Board columns, in pipeline order (cancelled engagements are listed, not on the board). */
export const BOARD_STATUSES: EngagementStatus[] = [
  "proposed",
  "awaiting_signature",
  "engaged",
  "in_progress",
  "in_review",
  "completed",
  "billed",
];

export interface Engagement {
  id: string;
  number: string;
  title: string;
  status: EngagementStatus;
  status_label: string;
  organisation: { id: string; name: string };
  owner: { id: string; name: string } | null;
  engagement_date: string;
  period_start: string | null;
  period_end: string | null;
  due_date: string | null;
  recurs: boolean;
  cancelled_reason: string;
  invoice: { id: string; number: string; organisation: string | null } | null;
  total: string;
  next: EngagementStatus[];
  services: string[];
}

export interface EngagementLineRow {
  service: string;
  description: string;
  billing_type: string;
  unit_label: string;
  tax_code: string;
  quantity: string;
  unit_price: string;
  catalogue_price: string;
  override_reason: string;
  amount: string;
}

export interface Letter {
  id: string;
  version: number;
  status: "sent" | "signed" | "withdrawn";
  status_label: string;
  language: string;
  text: string;
  sha256: string;
  document: string | null;
  sent_at: string | null;
  withdrawn_at: string | null;
  signed_at: string | null;
  signer: { name: string; email: string } | null;
  signer_ip: string | null;
  signer_user_agent: string;
  consent_text: string;
  certificate: string | null;
  certificate_sha256: string;
}

export interface Activity {
  id: string;
  at: string;
  from: string;
  from_label: string;
  to: EngagementStatus;
  to_label: string;
  by: string;
  reason: string;
  via: string;
}

export interface Deliverable {
  source: string;
  service: string;
  key: string;
  label: string;
  kind: "task" | "document" | "review";
  due_date: string | null;
}

export interface EngagementDetail extends Engagement {
  notes: string;
  deliverables: Deliverable[];
  lines: EngagementLineRow[];
  letters: Letter[];
  activity: Activity[];
}

export interface EngagementList {
  count: number;
  counts: Record<EngagementStatus, number>;
  engagements: Engagement[];
}

export interface Refusal {
  detail?: string;
  code?: string;
  allowed?: string[];
}

export function refusal(result: { status: number; body: unknown }): string | null {
  const detail = (result.body as Refusal | null)?.detail;
  return result.status >= 400 && typeof detail === "string" ? detail : null;
}

export interface ListFilters {
  organisation?: string;
  group?: string;
  service?: string;
  status?: string[];
  staff?: string;
  due_before?: string;
  q?: string;
}

export function listQuery(practice: string, filters: ListFilters = {}): string {
  const params = new URLSearchParams({ practice });
  for (const [key, value] of Object.entries(filters)) {
    if (Array.isArray(value)) value.forEach((v) => params.append(key, v));
    else if (value) params.set(key, value);
  }
  return params.toString();
}

export interface SavedView {
  id: string;
  name: string;
  filters: ListFilters;
}

export const engagementsApi = {
  views: (practice: string) =>
    apiRequest<{ views: SavedView[] }>(
      `${ENGAGEMENTS_URL}/views?practice=${encodeURIComponent(practice)}`,
    ),
  saveView: (practice: string, name: string, filters: ListFilters) =>
    apiRequest<SavedView>(`${ENGAGEMENTS_URL}/views?practice=${encodeURIComponent(practice)}`, {
      method: "POST",
      body: { practice, name, filters },
    }),
  deleteView: (id: string) =>
    apiRequest<Refusal>(`${ENGAGEMENTS_URL}/views/${id}`, { method: "DELETE" }),
  list: (practice: string, filters: ListFilters = {}) =>
    apiRequest<EngagementList>(`${ENGAGEMENTS_URL}?${listQuery(practice, filters)}`),
  get: (id: string) => apiRequest<EngagementDetail>(`${ENGAGEMENTS_URL}/${id}`),
  transition: (id: string, to: EngagementStatus, reason = "", meta: Record<string, string> = {}) =>
    apiRequest<EngagementDetail>(`${ENGAGEMENTS_URL}/${id}/transition`, {
      method: "POST",
      body: { to, reason, meta },
    }),
  send: (id: string) =>
    apiRequest<EngagementDetail>(`${ENGAGEMENTS_URL}/${id}/send-for-signature`, {
      method: "POST",
    }),
  bill: (id: string) =>
    apiRequest<EngagementDetail>(`${ENGAGEMENTS_URL}/${id}/bill`, { method: "POST" }),
};

/** The forward move the board's → key makes: the first allowed status later in the pipeline. */
export function forwardMove(
  engagement: Pick<Engagement, "status" | "next">,
): EngagementStatus | null {
  const order = BOARD_STATUSES.indexOf(engagement.status);
  return (
    engagement.next
      .filter((s) => s !== "cancelled" && BOARD_STATUSES.indexOf(s) > order)
      .sort((a, b) => BOARD_STATUSES.indexOf(a) - BOARD_STATUSES.indexOf(b))[0] ?? null
  );
}

/** Moves that need a reason (the server's guards, O-02-T03). */
export function needsReason(from: EngagementStatus, to: EngagementStatus): boolean {
  return (
    to === "cancelled" ||
    (from === "proposed" && to === "engaged") ||
    (from === "in_review" && to === "in_progress") ||
    (from === "completed" && to === "in_review")
  );
}
