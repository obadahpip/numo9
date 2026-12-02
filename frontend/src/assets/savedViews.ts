/**
 * Saved views of the asset register (I-01-T16) on the list views API (D-09-T03), list
 * `assets.register`: the tab, search and asset type (`filters`), the columns shown in order, the
 * sort and the density.
 */
import type { GridViewState } from "@numo9/ui";

import { apiRequest, type ApiResult } from "@/auth/client";
import type { ListView, ListViewInput } from "@/sales/invoices/savedViews";

import { ASSET_STATUSES, type AssetStatus } from "./api";

export const ASSET_LIST_KEY = "assets.register";

export type AssetTab = AssetStatus | "all";

export interface AssetListState {
  view: GridViewState;
  tab: AssetTab;
  assetType: string | null;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/views`;

export const assetViewsApi = {
  list: (org: string): Promise<ApiResult<ListView[]>> =>
    apiRequest(`${base(org)}?list=${encodeURIComponent(ASSET_LIST_KEY)}`),
  create: (org: string, body: ListViewInput): Promise<ApiResult<ListView>> =>
    apiRequest(base(org), { method: "POST", body: { list: ASSET_LIST_KEY, ...body } }),
  update: (org: string, id: string, body: ListViewInput): Promise<ApiResult<ListView>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  remove: (org: string, id: string): Promise<ApiResult<unknown>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

export function assetViewFields(state: AssetListState, columnIds: string[]): ListViewInput {
  const order = state.view.columnOrder?.length ? state.view.columnOrder : columnIds;
  const filters: Record<string, string> = { tab: state.tab };
  if (state.view.search.trim()) filters.q = state.view.search.trim();
  if (state.assetType) filters.asset_type = state.assetType;
  return {
    filters,
    columns: order.filter((id) => columnIds.includes(id) && !state.view.hiddenColumns.includes(id)),
    sort: state.view.sorting.map(({ id, desc }) => (desc ? `-${id}` : id)),
    density: state.view.density,
  };
}

export function assetViewState(view: ListView, columnIds: string[]): AssetListState {
  const text = (value: string | string[] | undefined) =>
    Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
  const tab = text(view.filters.tab);
  const shown = view.columns.filter((id) => columnIds.includes(id));
  return {
    tab: (ASSET_STATUSES as readonly string[]).includes(tab) ? (tab as AssetStatus) : "all",
    assetType: text(view.filters.asset_type) || null,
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
