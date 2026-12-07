/**
 * Client for the client portal API (O-05): `/api/v1/o/:org/portal/…` and
 * `/api/v1/me/portal-organisations`. Every call resolves (never throws on an HTTP error): screens
 * branch on `status`; a person without portal access to the organisation gets 404.
 */
import { apiRequest } from "@/auth/client";

export const PORTAL_ORGS_URL = "/api/v1/me/portal-organisations";

export const portalUrl = (org: string, path: string) => `/api/v1/o/${org}/portal/${path}`;

export interface PortalOrganisation {
  id: string;
  name: string;
  status: string;
  role: string;
  role_label: string;
}

export interface PortalSession {
  organisation: { id: string; name: string; status: string; time_zone: string; locale: string };
  person: { id: string; name: string; role: string | null; role_label: string | null };
  practices: { id: string; name: string }[];
  view_as: { practice: string | null; read_only: boolean } | null;
}

export interface ApiFailure {
  detail?: string;
  code?: string;
  [key: string]: unknown;
}

export const portalApi = {
  organisations: () => apiRequest<PortalOrganisation[]>(PORTAL_ORGS_URL),
  session: (org: string) => apiRequest<PortalSession>(portalUrl(org, "session")),
};

/** The first readable message of a refusal body, if any. */
export function failureText(body: unknown): string | undefined {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as ApiFailure).detail;
    if (typeof detail === "string" && detail) return detail;
  }
  return undefined;
}
