/**
 * Saved views of the loans list (FN-01-T13) on the list views API (D-09-T03), list
 * `finance.loans`: the search, statuses, type, direction and archived (`filters`), the columns
 * shown in order, the sort and the density.
 */
import type { GridViewState } from "@numo9/ui";

import { apiRequest, type ApiResult } from "@/auth/client";
import type { ListView, ListViewInput } from "@/sales/invoices/savedViews";

import {
  LOAN_STATUSES,
  LOAN_TYPES,
  type LoanDirection,
  type LoanStatus,
  type LoanType,
} from "./api";

export const LOAN_LIST_KEY = "finance.loans";

export interface LoanListState {
  view: GridViewState;
  statuses: LoanStatus[];
  type: LoanType | null;
  direction: LoanDirection | null;
  archived: boolean;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/views`;

export const loanViewsApi = {
  list: (org: string): Promise<ApiResult<ListView[]>> =>
    apiRequest(`${base(org)}?list=${encodeURIComponent(LOAN_LIST_KEY)}`),
  create: (org: string, body: ListViewInput): Promise<ApiResult<ListView>> =>
    apiRequest(base(org), { method: "POST", body: { list: LOAN_LIST_KEY, ...body } }),
  update: (org: string, id: string, body: ListViewInput): Promise<ApiResult<ListView>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  remove: (org: string, id: string): Promise<ApiResult<unknown>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

export function loanViewFields(state: LoanListState, columnIds: string[]): ListViewInput {
  const order = state.view.columnOrder?.length ? state.view.columnOrder : columnIds;
  const filters: Record<string, string> = {};
  if (state.view.search.trim()) filters.q = state.view.search.trim();
  if (state.statuses.length) filters.status = state.statuses.join(",");
  if (state.type) filters.type = state.type;
  if (state.direction) filters.direction = state.direction;
  if (state.archived) filters.archived = "all";
  return {
    filters,
    columns: order.filter((id) => columnIds.includes(id) && !state.view.hiddenColumns.includes(id)),
    sort: state.view.sorting.map(({ id, desc }) => (desc ? `-${id}` : id)),
    density: state.view.density,
  };
}

export function loanViewState(view: ListView, columnIds: string[]): LoanListState {
  const text = (value: string | string[] | undefined) =>
    Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
  const type = text(view.filters.type);
  const direction = text(view.filters.direction);
  const shown = view.columns.filter((id) => columnIds.includes(id));
  return {
    statuses: text(view.filters.status)
      .split(",")
      .filter((s): s is LoanStatus => (LOAN_STATUSES as readonly string[]).includes(s)),
    type: (LOAN_TYPES as readonly string[]).includes(type) ? (type as LoanType) : null,
    direction: direction === "borrowed" || direction === "lent" ? direction : null,
    archived: text(view.filters.archived) === "all",
    view: {
      search: text(view.filters.q),
      filters: {},
      sorting: view.sort.slice(0, 1).map((key) => ({
        id: key.replace(/^-/, ""),
        desc: key.startsWith("-"),
      })),
      hiddenColumns: shown.length ? columnIds.filter((id) => !shown.includes(id)) : [],
      density: view.density,
      ...(shown.length
        ? { columnOrder: [...shown, ...columnIds.filter((id) => !shown.includes(id))] }
        : {}),
    },
  };
}
