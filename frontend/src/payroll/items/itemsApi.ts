/**
 * Client for earnings, deductions and benefits (N-03-T12): pay item types, the T4 / T4A / RL-1
 * box and code picker, an employee's pay items and the automobile calculator, under
 * `/api/v1/o/<org>/payroll/`. Decimals arrive as text ("1.5000", "22.50"); every call resolves
 * (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export const CATEGORIES = [
  "earning",
  "pre_tax_deduction",
  "post_tax_deduction",
  "taxable_benefit",
  "reimbursement",
  "employer_contribution",
] as const;
export type Category = (typeof CATEGORIES)[number];

export const FLAGS = [
  "taxable_federal",
  "taxable_provincial",
  "taxable_quebec",
  "pensionable",
  "insurable",
  "qpip_insurable",
  "vacationable",
  "non_cash",
  "insurable_with_cash_pay",
] as const;
export type Flag = (typeof FLAGS)[number];
export type Flags = Record<Flag, boolean>;

export type CalcMethod = "fixed" | "hours" | "percent" | "formula";
export type Slip = "T4" | "T4A" | "RL1";

export interface ItemType {
  id: string;
  code: string;
  name: string;
  display_name: string;
  description: string;
  category: Category;
  category_label: string;
  kind: string;
  flags: Flags;
  calc_method: CalcMethod;
  multiplier: string;
  percent_base: string;
  base_type: string | null;
  formula: string;
  gl_account: { id: string; code: string; name: string } | null;
  t4_box: string;
  t4_code: string;
  t4a_box: string;
  rl1_box: string;
  not_reported: boolean;
  reporting: { slip: Slip; code: string }[];
  is_system: boolean;
  locked: string[];
  active: boolean;
  sort: number;
}

export interface BoxCode {
  slip: Slip;
  kind: "box" | "code";
  code: string;
  title: string;
  description: string;
  included_in: string;
}

export interface PayItem {
  id: string;
  worker: string;
  item_type: {
    id: string;
    code: string;
    name: string;
    category: Category;
    calc_method: CalcMethod;
    formula: string;
    flags: Flags;
  };
  amount: string | null;
  quantity: string | null;
  rate: string | null;
  frequency: "every_pay" | "monthly" | "once";
  effective_from: string;
  effective_to: string | null;
  inputs: Record<string, unknown>;
  note: string;
  status: "current" | "scheduled" | "ended";
}

export interface AutomobileStep {
  key: string;
  label: string;
  working: string;
  value: string;
}

export interface AutomobileResult {
  pay_date: string;
  periods: string;
  standby: string;
  reduced: boolean;
  standby_after_reduction: string;
  operating: string;
  operating_method: string;
  total: string;
  per_pay: string | null;
  business_use: string | null;
  edition: string;
  steps: AutomobileStep[];
}

export type Body = Record<string, unknown>;

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/payroll`;

export function itemTypesUrl(org: string, id = ""): string {
  return id ? `${base(org)}/item-types/${encodeURIComponent(id)}` : `${base(org)}/item-types`;
}

export function boxCodesUrl(org: string, query: string, slip: Slip): string {
  const params = new URLSearchParams({ slip });
  if (query) params.set("q", query);
  return `${base(org)}/box-codes?${params.toString()}`;
}

export function payItemsUrl(org: string, worker: string, id = ""): string {
  const list = `${base(org)}/workers/${encodeURIComponent(worker)}/pay-items`;
  return id ? `${list}/${encodeURIComponent(id)}` : list;
}

export const itemsApi = {
  types: (org: string): Promise<ApiResult<{ results: ItemType[] }>> =>
    apiRequest<{ results: ItemType[] }>(itemTypesUrl(org)),
  createType: (org: string, body: Body): Promise<ApiResult<ItemType | Body>> =>
    apiRequest<ItemType | Body>(itemTypesUrl(org), { method: "POST", body }),
  updateType: (org: string, id: string, body: Body): Promise<ApiResult<ItemType | Body>> =>
    apiRequest<ItemType | Body>(itemTypesUrl(org, id), { method: "PATCH", body }),
  boxCodes: (org: string, query: string, slip: Slip): Promise<ApiResult<{ results: BoxCode[] }>> =>
    apiRequest<{ results: BoxCode[] }>(boxCodesUrl(org, query, slip)),
  payItems: (org: string, worker: string): Promise<ApiResult<{ results: PayItem[] }>> =>
    apiRequest<{ results: PayItem[] }>(payItemsUrl(org, worker)),
  createPayItem: (org: string, worker: string, body: Body): Promise<ApiResult<PayItem | Body>> =>
    apiRequest<PayItem | Body>(payItemsUrl(org, worker), { method: "POST", body }),
  updatePayItem: (
    org: string,
    worker: string,
    id: string,
    body: Body,
  ): Promise<ApiResult<PayItem | Body>> =>
    apiRequest<PayItem | Body>(payItemsUrl(org, worker, id), { method: "PATCH", body }),
  automobile: (org: string, body: Body): Promise<ApiResult<AutomobileResult | Body>> =>
    apiRequest<AutomobileResult | Body>(`${base(org)}/automobile-benefit`, {
      method: "POST",
      body,
    }),
};

/** Field errors of a 400 answer: `{field: first message}` (and `detail` under "_"). */
export function fieldErrors(body: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries((body ?? {}) as Body)) {
    if (Array.isArray(value) && typeof value[0] === "string") out[key] = value[0];
    else if (key === "detail" && typeof value === "string") out._ = value;
  }
  return out;
}

/** Where a type's amounts land, as short text: "T4 14 · 40 · RL-1 A · L". */
export function reportingText(type: Pick<ItemType, "reporting">): string {
  const bySlip = new Map<string, string[]>();
  for (const { slip, code } of type.reporting) {
    const label = slip === "RL1" ? "RL-1" : slip;
    bySlip.set(label, [...(bySlip.get(label) ?? []), code]);
  }
  return [...bySlip.entries()].map(([slip, codes]) => `${slip} ${codes.join(" · ")}`).join(" · ");
}
