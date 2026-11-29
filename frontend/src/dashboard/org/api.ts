/**
 * Organisation dashboard API client (K-05-T06): `/api/v1/o/<org>/dashboard` — my layout (role
 * default the first time), save / reset it, and one widget's figures at a time
 * (`dashboard/widgets/<key>`): a widget outside the package answers 402 with its gate, one the
 * person may not see 403 — both are widget states, never a page error.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type WidgetState = "available" | "gated" | "forbidden";

export interface WidgetInfo {
  key: string;
  name: string;
  description: string;
  feature: string;
  product: string;
  product_name: string;
  state: WidgetState;
  settings_schema: Record<string, { default: unknown }>;
}

export interface LayoutWidget extends WidgetInfo {
  settings: Record<string, unknown>;
}

export interface LibraryWidget extends WidgetInfo {
  on_dashboard: boolean;
}

export interface DashboardBody {
  role: string;
  customised: boolean;
  widgets: LayoutWidget[];
  library: LibraryWidget[];
  as_of: string;
}

export interface WidgetGate {
  code: string;
  gated?: boolean;
  product?: string;
  product_name?: string;
  packages?: { code: string; name: string }[];
  detail?: string;
  permission?: string;
}

/** A widget's answer: its own fields (see backend/numo9/dashboard/data.py). */
export type WidgetData = Record<string, unknown> & {
  widget: string;
  as_of: string;
  computed_at: string;
  href?: string;
};

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/dashboard`;

export const orgDashboardApi = {
  layout: (org: string): Promise<ApiResult<DashboardBody>> => apiRequest(base(org)),
  save: (
    org: string,
    widgets: { key: string; settings: Record<string, unknown> }[],
  ): Promise<ApiResult<DashboardBody & WidgetGate>> =>
    apiRequest(base(org), { method: "PUT", body: { widgets } }),
  reset: (org: string): Promise<ApiResult<DashboardBody>> =>
    apiRequest(`${base(org)}/reset`, { method: "POST" }),
  widget: (org: string, key: string): Promise<ApiResult<WidgetData & WidgetGate>> =>
    apiRequest(`${base(org)}/widgets/${encodeURIComponent(key)}`),
};
