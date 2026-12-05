/**
 * Saved views of the worker list (M-01-T11) on the list views API (D-09-T03), list
 * `people.workers`: the search, statuses, type tab, province and archived (`filters`), the columns
 * shown in order, the sort and the density.
 */
import type { GridViewState } from "@numo9/ui";

import { apiRequest, type ApiResult } from "@/auth/client";
import type { ListView, ListViewInput } from "@/sales/invoices/savedViews";

import {
  PROVINCES,
  WORKER_STATUSES,
  type Province,
  type WorkerStatus,
  type WorkerType,
} from "./api";

export const WORKER_LIST_KEY = "people.workers";

export interface WorkerListState {
  view: GridViewState;
  statuses: WorkerStatus[];
  type: WorkerType | null;
  province: Province | null;
  archived: boolean;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/views`;

export const workerViewsApi = {
  list: (org: string): Promise<ApiResult<ListView[]>> =>
    apiRequest(`${base(org)}?list=${encodeURIComponent(WORKER_LIST_KEY)}`),
  create: (org: string, body: ListViewInput): Promise<ApiResult<ListView>> =>
    apiRequest(base(org), { method: "POST", body: { list: WORKER_LIST_KEY, ...body } }),
  update: (org: string, id: string, body: ListViewInput): Promise<ApiResult<ListView>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  remove: (org: string, id: string): Promise<ApiResult<unknown>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

export function visibleColumns(view: GridViewState, columnIds: string[]): string[] {
  const order = view.columnOrder?.length ? view.columnOrder : columnIds;
  return order.filter((id) => columnIds.includes(id) && !view.hiddenColumns.includes(id));
}

export function workerViewFields(state: WorkerListState, columnIds: string[]): ListViewInput {
  const filters: Record<string, string> = {};
  if (state.view.search.trim()) filters.q = state.view.search.trim();
  if (state.statuses.length) filters.status = state.statuses.join(",");
  if (state.type) filters.type = state.type;
  if (state.province) filters.province = state.province;
  if (state.archived) filters.archived = "true";
  return {
    filters,
    columns: visibleColumns(state.view, columnIds),
    sort: state.view.sorting.map(({ id, desc }) => (desc ? `-${id}` : id)),
    density: state.view.density,
  };
}

export function workerViewState(view: ListView, columnIds: string[]): WorkerListState {
  const text = (value: string | string[] | undefined) =>
    Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
  const type = text(view.filters.type);
  const province = text(view.filters.province);
  const shown = view.columns.filter((id) => columnIds.includes(id));
  return {
    statuses: text(view.filters.status)
      .split(",")
      .filter((s): s is WorkerStatus => (WORKER_STATUSES as readonly string[]).includes(s)),
    type: type === "employee" || type === "contractor" ? type : null,
    province: (PROVINCES as readonly string[]).includes(province) ? (province as Province) : null,
    archived: text(view.filters.archived) === "true",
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
