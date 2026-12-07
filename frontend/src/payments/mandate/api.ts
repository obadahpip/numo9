/** Public mandate setup API (P-04-T04): `/api/v1/public/mandate/<token>…` — no sign-in. */
import { apiRequest, type ApiResult } from "@/auth/client";

export type MandateMethod = "acss_debit" | "card";
export type MandateState = "ready" | "verification_pending" | "active" | "expired";

export interface MandatePageData {
  state: MandateState;
  organisation: { name: string };
  contact: string;
  methods: MandateMethod[];
  available: boolean;
  publishable_key: string;
  stripe_account: string;
  mandate: {
    method: MandateMethod;
    status: string;
    display_last4: string;
    bank_name: string;
  };
}

const base = (token: string, suffix = "") =>
  `/api/v1/public/mandate/${encodeURIComponent(token)}${suffix}`;

export const getMandatePage = (token: string): Promise<ApiResult<MandatePageData>> =>
  apiRequest<MandatePageData>(base(token));

export const startSetup = (
  token: string,
  method: MandateMethod,
): Promise<ApiResult<{ client_secret: string; method: string; code?: string; detail?: string }>> =>
  apiRequest(base(token, "/setup"), { method: "POST", body: { method } });

export const getMandateStatus = (token: string): Promise<ApiResult<MandatePageData>> =>
  apiRequest<MandatePageData>(base(token, "/status"));
