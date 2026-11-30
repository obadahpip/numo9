/**
 * Saved views of the items list (H-01-T16) on the list views API (D-09-T03), list
 * `inventory.items`: the search, category, types and status (`filters`), the columns shown in
 * order, the sort and the density.
 */
import type { GridViewState } from "@numo9/ui";

import { apiRequest, type ApiResult } from "@/auth/client";
import type { ListView, ListViewInput } from "@/sales/invoices/savedViews";

import { ITEM_TYPES, type ItemType } from "./api";

export const ITEM_LIST_KEY = "inventory.items";

export interface ItemListState {
  view: GridViewState;
  /** A category id, "none" (no category) or null (every item). */
  category: string | null;
  types: ItemType[];
  status: "active" | "archived" | "all";
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/views`;

export const itemViewsApi = {
  list: (org: string): Promise<ApiResult<ListView[]>> =>
    apiRequest(`${base(org)}?list=${encodeURIComponent(ITEM_LIST_KEY)}`),
  create: (org: string, body: ListViewInput): Promise<ApiResult<ListView>> =>
    apiRequest(base(org), { method: "POST", body: { list: ITEM_LIST_KEY, ...body } }),
  update: (org: string, id: string, body: ListViewInput): Promise<ApiResult<ListView>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  remove: (org: string, id: string): Promise<ApiResult<unknown>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

export function itemViewFields(state: ItemListState, columnIds: string[]): ListViewInput {
  const order = state.view.columnOrder?.length ? state.view.columnOrder : columnIds;
  const filters: Record<string, string> = {};
  if (state.view.search.trim()) filters.q = state.view.search.trim();
  if (state.category) filters.category = state.category;
  if (state.types.length) filters.type = state.types.join(",");
  if (state.status !== "active") filters.status = state.status;
  return {
    filters,
    columns: order.filter((id) => columnIds.includes(id) && !state.view.hiddenColumns.includes(id)),
    sort: state.view.sorting.map(({ id, desc }) => (desc ? `-${id}` : id)),
    density: state.view.density,
  };
}

export function itemViewState(view: ListView, columnIds: string[]): ItemListState {
  const text = (value: string | string[] | undefined) =>
    Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
  const status = text(view.filters.status);
  const shown = view.columns.filter((id) => columnIds.includes(id));
  return {
    category: text(view.filters.category) || null,
    types: text(view.filters.type)
      .split(",")
      .filter((t): t is ItemType => (ITEM_TYPES as readonly string[]).includes(t)),
    status: status === "archived" || status === "all" ? status : "active",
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
