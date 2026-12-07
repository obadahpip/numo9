/** Website lead capture (Q-02-T07): `POST /api/public/v1/leads/` (Q-02-T03). */
import { apiRequest, type ApiResult } from "@/auth/client";

export const LEADS_URL = "/api/public/v1/leads/";

/** Version of the consent wording these forms show (backend `numo9/leads/consent.py`). */
export const CONSENT_VERSION = "2026-12-v1";

export type LeadType = "contact" | "demo" | "partner" | "newsletter";

export type LeadAnswer = { status?: string; code?: string; detail?: string } & Record<
  string,
  unknown
>;

export function submitLead(body: Record<string, unknown>): Promise<ApiResult<LeadAnswer>> {
  return apiRequest<LeadAnswer>(LEADS_URL, { method: "POST", body });
}

/** Field errors of a 400 answer: `{field: ["message", …]}` → `{field: "message …"}`. */
export function leadFieldErrors(body: LeadAnswer): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [field, value] of Object.entries(body ?? {})) {
    if (Array.isArray(value) && value.length) out[field] = value.map(String).join(" ");
  }
  return out;
}
