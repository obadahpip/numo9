/**
 * Client for the corporate tax rates API (G-08-T17): the platform console's
 * `/api/v1/platform/tax/corporate-rates…` and an organisation's `/tax/corporate/rates`. Shapes
 * mirror `backend/numo9/corptax/rates_api.py`.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import { corporateBase, type Refusal } from "../api";

export interface RateRow {
  id: number;
  jurisdiction: string;
  jurisdiction_label: string;
  rate_type: "small_business" | "general" | "abatement";
  rate_type_label: string;
  rate: string;
  business_limit: string | null;
  effective_from: string;
  effective_to: string | null;
  source: string;
  note: string;
  client_confirmed: boolean;
}

export interface Proposal {
  id: string;
  organisation: string;
  practice: string | null;
  jurisdiction: string;
  rate_type: string;
  rate: string;
  business_limit: string | null;
  effective_from: string;
  effective_to: string | null;
  note: string;
  status: "pending" | "accepted" | "rejected";
  status_label: string;
  proposed_by: string | null;
  created_at: string;
  decided_at: string | null;
  decision_note: string;
}

export interface RateInput {
  jurisdiction: string;
  rate_type: string;
  rate: string;
  business_limit?: string | null;
  effective_from: string;
  effective_to?: string | null;
  source?: string;
  note?: string;
  end_previous?: boolean;
}

const PLATFORM = "/api/v1/platform/tax";

export const platformRatesApi = {
  list: (): Promise<ApiResult<{ rates: RateRow[]; pending_proposals: number } & Refusal>> =>
    apiRequest(`${PLATFORM}/corporate-rates`),
  add: (body: RateInput): Promise<ApiResult<RateRow & Refusal>> =>
    apiRequest(`${PLATFORM}/corporate-rates`, { method: "POST", body }),
  confirm: (id: number): Promise<ApiResult<RateRow & Refusal>> =>
    apiRequest(`${PLATFORM}/corporate-rates/${id}/confirm`, { method: "POST", body: {} }),
  proposals: (): Promise<ApiResult<{ proposals: Proposal[] } & Refusal>> =>
    apiRequest(`${PLATFORM}/corporate-rate-proposals`),
  decide: (
    id: string,
    body: { accept: boolean; note?: string },
  ): Promise<ApiResult<Proposal & Refusal>> =>
    apiRequest(`${PLATFORM}/corporate-rate-proposals/${encodeURIComponent(id)}/decide`, {
      method: "POST",
      body,
    }),
};

export const orgRatesApi = {
  list: (org: string): Promise<ApiResult<{ rates: RateRow[]; proposals: Proposal[] } & Refusal>> =>
    apiRequest(`${corporateBase(org)}/rates`),
  propose: (org: string, body: RateInput): Promise<ApiResult<Proposal & Refusal>> =>
    apiRequest(`${corporateBase(org)}/rates/proposals`, { method: "POST", body }),
};
