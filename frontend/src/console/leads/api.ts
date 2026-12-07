/** Console → Leads (Q-02-T08): `/api/v1/platform/leads`. */
import { apiRequest, type ApiResult } from "@/auth/client";

export type LeadType = "contact" | "demo" | "partner" | "newsletter";
export type LeadStatus = "new" | "contacted" | "qualified" | "won" | "lost" | "spam";

export const LEAD_TYPES: LeadType[] = ["contact", "demo", "partner", "newsletter"];
export const LEAD_STATUSES: LeadStatus[] = ["new", "contacted", "qualified", "won", "lost", "spam"];

export interface LeadPerson {
  id: string;
  name: string;
  email: string;
}

export interface LeadRow {
  id: string;
  type: LeadType;
  status: LeadStatus;
  name: string;
  email: string;
  phone: string;
  company: string;
  province: string;
  message: string;
  client_count: string;
  preferred_time: string;
  preferred_date: string | null;
  locale: string;
  source: string;
  landing_path: string;
  consent_marketing: boolean;
  consent_newsletter: boolean;
  assigned_to: LeadPerson | null;
  anonymised: boolean;
  created_at: string;
}

export interface LeadPage {
  count: number;
  page: number;
  page_size: number;
  pages: number;
  results: LeadRow[];
}

export interface LeadFilters {
  type: string;
  status: string;
  province: string;
  q: string;
}

const API = "/api/v1/platform/leads";

/** The query string of the filters (empty values left out); the list and the export share it. */
export function leadQuery(filters: LeadFilters, page?: number): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value.trim()) params.set(key, value.trim());
  }
  if (page && page > 1) params.set("page", String(page));
  const text = params.toString();
  return text ? `?${text}` : "";
}

export const leadsExportUrl = (filters: LeadFilters): string =>
  `${API}/export${leadQuery(filters)}`;

export const getLeads = (filters: LeadFilters, page = 1): Promise<ApiResult<LeadPage>> =>
  apiRequest<LeadPage>(`${API}${leadQuery(filters, page)}`);

export const getAssignees = (): Promise<ApiResult<LeadPerson[]>> =>
  apiRequest<LeadPerson[]>(`${API}/assignees`);

export const updateLead = (
  id: string,
  body: { status?: LeadStatus; assigned_to?: string | null },
): Promise<ApiResult<LeadRow | Record<string, string[]>>> =>
  apiRequest<LeadRow | Record<string, string[]>>(`${API}/${id}`, { method: "PATCH", body });
