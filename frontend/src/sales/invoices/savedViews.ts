/**
 * Saved views of the invoices list (D-09-T09) on the organisation's list views API (D-09-T03):
 * `/api/v1/o/<org>/views?list=sales.invoices` — personal, named states of the list: the tab, the
 * search and "Show voided" (`filters`), the columns shown in order, the sort and the density.
 */
import type { GridViewState } from "@numo9/ui";

import { apiRequest, type ApiResult } from "@/auth/client";

import { isInvoiceTab, type InvoiceTab } from "./api";

export const LIST_KEY = "sales.invoices";

export interface ListView {
  id: string;
  list: string;
  name: string;
  filters: Record<string, string | string[]>;
  columns: string[];
  sort: string[];
  density: "comfortable" | "compact";
  is_default: boolean;
}

export interface ListViewInput {
  list?: string;
  name?: string;
  filters?: Record<string, string>;
  columns?: string[];
  sort?: string[];
  density?: "comfortable" | "compact";
  is_default?: boolean;
}

/** What a view restores on the list. */
export interface InvoiceListState {
  tab: InvoiceTab;
  showVoided: boolean;
  view: GridViewState;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/views`;

export const listViewsApi = {
  list: (org: string): Promise<ApiResult<ListView[]>> =>
    apiRequest(`${base(org)}?list=${encodeURIComponent(LIST_KEY)}`),
  create: (org: string, body: ListViewInput): Promise<ApiResult<ListView>> =>
    apiRequest(base(org), { method: "POST", body: { list: LIST_KEY, ...body } }),
  update: (org: string, id: string, body: ListViewInput): Promise<ApiResult<ListView>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  remove: (org: string, id: string): Promise<ApiResult<unknown>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

/** The list's state as a view's fields (`columns`: the shown ones, in order). */
export function viewFields(state: InvoiceListState, columnIds: string[]): ListViewInput {
  const order = state.view.columnOrder?.length ? state.view.columnOrder : columnIds;
  const filters: Record<string, string> = { tab: state.tab };
  if (state.view.search.trim()) filters.q = state.view.search.trim();
  if (state.showVoided) filters.show_voided = "1";
  return {
    filters,
    columns: order.filter((id) => columnIds.includes(id) && !state.view.hiddenColumns.includes(id)),
    sort: state.view.sorting.map(({ id, desc }) => (desc ? `-${id}` : id)),
    density: state.view.density,
  };
}

/** A saved view back into the list's state. */
export function stateOf(view: ListView, columnIds: string[]): InvoiceListState {
  const text = (value: string | string[] | undefined) =>
    Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
  const tab = text(view.filters.tab);
  const shown = view.columns.filter((id) => columnIds.includes(id));
  return {
    tab: isInvoiceTab(tab) ? tab : "all",
    showVoided: text(view.filters.show_voided) === "1",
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
