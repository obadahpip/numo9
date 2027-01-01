/**
 * What the organisation home reads beside its widgets (Z-03): the figures of the five product
 * notes and the dates of the next 90 days. Each answer is asked for once per visit and shared by
 * the note and the tickets that need it; each fails on its own, so one product that is not in the
 * package, or not for this person, never empties the others.
 */
import type { ApiResult } from "@/auth/client";
import { loansApi } from "@/finance/api";
import { reorderApi } from "@/inventory/reorderApi";
import { remittanceApi } from "@/payroll/remittances/remittanceApi";
import { scheduleApi } from "@/payroll/schedules/scheduleApi";
import { billsApi } from "@/purchases/api";
import { invoicesApi } from "@/sales/invoices/api";
import type { TaxesDueData } from "@/tax/payments/TaxesDueWidget";

import { orgDashboardApi } from "./api";

export interface TaxDeadline {
  kind: string;
  label: string;
  period_start: string;
  period_end: string;
  due_date: string;
  days: number;
  status: string;
  href: string;
}

export interface OwedData {
  total?: string;
  overdue_count?: number;
  open_count?: number;
}

/** Ask once, answer everyone. */
function once<T>(load: () => Promise<ApiResult<T>>): () => Promise<ApiResult<T>> {
  let answer: Promise<ApiResult<T>> | null = null;
  return () => (answer ??= load());
}

export function homeSources(org: string) {
  const widget = <T>(key: string) =>
    once(() => orgDashboardApi.widget(org, key) as unknown as Promise<ApiResult<T>>);
  return {
    owed: widget<OwedData>("invoices_owed"),
    taxesDue: widget<TaxesDueData>("taxes_due"),
    deadlines: widget<{ items?: TaxDeadline[] }>("deadlines"),
    lateInvoices: once(() => invoicesApi.listTab(org, { tab: "overdue", sort: "due_date" })),
    openInvoices: once(() =>
      invoicesApi.listTab(org, { tab: "awaiting_payment", sort: "due_date" }),
    ),
    openBills: once(() => billsApi.list(org, { tab: "awaiting_payment" })),
    schedules: once(() => scheduleApi.list(org)),
    remittances: once(() => remittanceApi.list(org)),
    lowStock: once(() => reorderApi.alerts(org, { status: "open" })),
    loans: once(() => loansApi.list(org, { statuses: ["active"], limit: 20 })),
  };
}

export type HomeSources = ReturnType<typeof homeSources>;

/** Today on the person's own calendar, as `2027-01-31`. */
export function isoToday(now = new Date()): string {
  const two = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

/** Calendar days from `from` to `to` (both `2027-01-31`). */
export function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000);
}
