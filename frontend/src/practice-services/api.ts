/**
 * Client for the practice service catalogue API (O-01-T07): `/api/v1/practice/services…` and
 * `/api/v1/practice/service-categories`. Every call resolves (never throws on an HTTP error):
 * screens branch on `status`; refusals carry `{detail, code, field}`.
 */
import { apiRequest } from "@/auth/client";

export const SERVICES_URL = "/api/v1/practice/services";
export const CATEGORIES_URL = "/api/v1/practice/service-categories";

export type BillingType = "one_off" | "monthly" | "quarterly" | "annual" | "per_unit";
export const BILLING_TYPES: BillingType[] = [
  "one_off",
  "monthly",
  "quarterly",
  "annual",
  "per_unit",
];

export type DeliverableKind = "task" | "document" | "review";
export const DELIVERABLE_KINDS: DeliverableKind[] = ["task", "document", "review"];

export interface Deliverable {
  key: string;
  label: string;
  kind: DeliverableKind;
  due_offset_days: number | null;
}

export interface ServicePrice {
  id: string;
  amount: string;
  currency: string;
  effective_from: string;
  effective_to: string | null;
}

export interface Service {
  id: string;
  name: string;
  code: string;
  description: string;
  category: { id: string; name: string } | null;
  billing_type: BillingType;
  billing_type_label: string;
  unit_label: string;
  default_tax_code: string;
  portal_visible: boolean;
  deliverables: Deliverable[];
  archived: boolean;
  archived_at: string | null;
  price_today: ServicePrice | null;
  next_price: ServicePrice | null;
  created_at: string;
  updated_at: string;
  warnings?: string[];
}

export interface ServiceList {
  practice: string;
  count: number;
  archived_count: number;
  services: Service[];
}

export interface Category {
  id: string;
  name: string;
  service_count: number;
}

export interface TaxCodeOption {
  id: string;
  code: string;
  name: string;
  side: "sales" | "purchase";
  type: "taxable" | "zero_rated" | "exempt" | "out_of_scope";
  effective_from: string;
  effective_to: string | null;
}

export interface TaxCodes {
  registered: boolean;
  billing_organisation: { id: string; name: string } | null;
  codes: TaxCodeOption[];
}

export interface Refusal {
  detail?: string;
  code?: string;
  field?: string;
  count?: number;
}

/** A refusal's message (400/403/409 `{"detail"}`), or null. */
export function refusal(result: { status: number; body: unknown }): string | null {
  const detail = (result.body as Refusal | null)?.detail;
  return result.status >= 400 && typeof detail === "string" ? detail : null;
}

const q = (practice: string) => `?practice=${encodeURIComponent(practice)}`;

export interface ServiceInput {
  name?: string;
  code?: string;
  description?: string;
  category?: string | null;
  billing_type?: BillingType;
  unit_label?: string;
  default_tax_code?: string;
  portal_visible?: boolean;
  deliverables?: Deliverable[];
  price?: string;
  price_from?: string;
}

export const servicesApi = {
  list: (practice: string, archived: "false" | "true" | "all" = "all") =>
    apiRequest<ServiceList>(`${SERVICES_URL}${q(practice)}&archived=${archived}`),
  get: (id: string) => apiRequest<Service>(`${SERVICES_URL}/${id}`),
  create: (practice: string, body: ServiceInput) =>
    apiRequest<Service>(SERVICES_URL, { method: "POST", body: { practice, ...body } }),
  update: (id: string, body: ServiceInput) =>
    apiRequest<Service>(`${SERVICES_URL}/${id}`, { method: "PATCH", body }),
  remove: (id: string) => apiRequest<Refusal>(`${SERVICES_URL}/${id}`, { method: "DELETE" }),
  archive: (id: string) => apiRequest<Service>(`${SERVICES_URL}/${id}/archive`, { method: "POST" }),
  unarchive: (id: string) =>
    apiRequest<Service>(`${SERVICES_URL}/${id}/archive`, { method: "DELETE" }),
  starter: (practice: string) =>
    apiRequest<ServiceList>(`${SERVICES_URL}/starter${q(practice)}`, {
      method: "POST",
      body: { practice },
    }),
  prices: (id: string) => apiRequest<{ prices: ServicePrice[] }>(`${SERVICES_URL}/${id}/prices`),
  schedulePrice: (id: string, amount: string, effectiveFrom: string) =>
    apiRequest<ServicePrice>(`${SERVICES_URL}/${id}/prices`, {
      method: "POST",
      body: { amount, effective_from: effectiveFrom },
    }),
  removePrice: (id: string, priceId: string) =>
    apiRequest<Refusal>(`${SERVICES_URL}/${id}/prices/${priceId}`, { method: "DELETE" }),
  taxCodes: (practice: string) => apiRequest<TaxCodes>(`${SERVICES_URL}/tax-codes${q(practice)}`),
  categories: (practice: string) =>
    apiRequest<{ categories: Category[] }>(`${CATEGORIES_URL}${q(practice)}`),
  createCategory: (practice: string, name: string) =>
    apiRequest<Category>(CATEGORIES_URL, { method: "POST", body: { practice, name } }),
};
