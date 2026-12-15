/**
 * Report a problem and My requests (T-05H-T05/T06): `/api/v1/support/requests`.
 * Every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type Impact = "cant_work" | "wrong" | "question";
export type RequestStatus = "received" | "acknowledged" | "in_progress" | "fix_released" | "closed";
export const STATUSES: RequestStatus[] = [
  "received",
  "acknowledged",
  "in_progress",
  "fix_released",
  "closed",
];

export interface SupportContext {
  org?: string | null;
  route?: string;
  app_version?: string;
  last_error_id?: string;
  user_agent?: string;
  locale?: string;
  viewport?: string;
}

export interface SupportRequest {
  id: string;
  number: number;
  kind: string;
  impact: string;
  severity: "sev-1" | "sev-2" | "sev-3" | "sev-4";
  module: string;
  title: string;
  description: string;
  status: RequestStatus;
  has_screenshot: boolean;
  on_github: boolean;
  reported_at: string;
  /** When the team will respond by (SLA timer, T-05H-T08); absent before it. */
  acknowledge_by?: string | null;
  acknowledged_at: string | null;
  resolved_at: string | null;
  closed_at: string | null;
  updated_at: string;
}

export interface NewRequest {
  impact: Impact;
  title: string;
  description: string;
  context: SupportContext;
  screenshot?: File | null;
}

export const URL = "/api/v1/support/requests";

export function createRequest(input: NewRequest): Promise<ApiResult<SupportRequest>> {
  const { screenshot, ...rest } = input;
  if (screenshot) {
    const form = new FormData();
    form.set("impact", rest.impact);
    form.set("title", rest.title);
    form.set("description", rest.description);
    form.set("context", JSON.stringify(rest.context));
    form.set("screenshot", screenshot);
    return apiRequest<SupportRequest>(URL, { method: "POST", body: form });
  }
  return apiRequest<SupportRequest>(URL, { method: "POST", body: rest });
}

export const listRequests = (): Promise<ApiResult<{ requests: SupportRequest[] }>> =>
  apiRequest<{ requests: SupportRequest[] }>(URL);
