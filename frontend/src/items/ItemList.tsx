"use client";

/**
 * Items list (H-01-T16), `/o/:org/inventory/items`: the catalog in a server-side `DataGrid` —
 * search on name, code, SKU and barcode (exact SKU / barcode first), sort, pages of 50 with
 * "Show more" (10,000-item catalogues), the column chooser and density of the grid, saved views
 * (`inventory.items`: search, category, types, status, columns, sort, density — the person's
 * default view opens first), a category tree filter (a category takes its whole subtree), type
 * chips with the active counts and status chips. Stock and margin badges: the margin is the
 * base one (price − cost); the stock badge says "Counted once stock is set up" until locations
 * and stock on hand arrive (H-03).
 *
 * Without the Inventory product the tracked chip is named locked and the list shows services and
 * untracked goods (part of Accounting) — never hidden, never a redirect (gap-14); a 402 on the
 * whole list shows the locked panel. Read-only people get the list without Add.
 *
 * Keyboard: `/` focuses the search, `N` adds an item, J / K move, Enter opens, X selects.
 */
import {
  Badge,
  Button,
  DataGrid,
  EMPTY_VIEW,
  EmptyState,
  ErrorState,
  formatMoney,
  type AppLocale,
  type DataGridColumn,
  type DataGridLabels,
  type DataGridStatus,
  type FeatureDecision,
  type GridViewState,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { lm } from "@/contacts/listMessages";
import { useFormatMessage } from "@/i18n";
import { rm } from "@/inventory/reorderMessages";
import { SavedViewChips } from "@/sales/invoices/SavedViewChips";
import type { ListView } from "@/sales/invoices/savedViews";

import {
  ITEM_TYPES,
  itemUrl,
  itemsApi,
  type Category,
  type ItemListPage,
  type ItemRow,
  type ItemType,
} from "./api";
import { ItemBulkEdit } from "./ItemBulkEdit";
import { itm } from "./listMessages";
import { itemViewsApi, itemViewFields, itemViewState, type ItemListState } from "./savedViews";

export const PAGE_SIZE = 50;
export const SEARCH_DEBOUNCE_MS = 300;

export type StatusFilter = "active" | "archived" | "all";

/** Default columns: barcode and cost start hidden (column chooser). */
export const ITEM_VIEW: GridViewState = {
  ...EMPTY_VIEW,
  hiddenColumns: ["barcode", "purchase_price"],
};

export function orderingParam(view: GridViewState): string {
  const [first] = view.sorting;
  if (!first || !["code", "name", "sales_price", "updated_at"].includes(first.id)) return "code";
  return first.desc ? `-${first.id}` : first.id;
}

function useLabels(): DataGridLabels {
  const fm = useFormatMessage();
  return {
    grid: fm(itm.caption),
    search: fm(itm.search),
    columns: fm(lm.columns),
    density: fm(lm.density),
    comfortable: fm(lm.comfortable),
    compact: fm(lm.compact),
    filterAll: fm(lm.all),
    filterChip: (column, value) => fm(lm.chip, { column, value }),
    clearFilters: fm(lm.clear),
    selectAll: fm(lm.selectAll),
    selectRow: (row) => fm(lm.selectRow, { row }),
    selectedCount: (count) => fm(lm.selected, { count }),
    clearSelection: fm(lm.clearSelection),
    resultCount: (shown, total) => fm(itm.results, { shown, total }),
    loading: fm(itm.loading),
  };
}

export function StockBadge({
  row,
}: {
  row: Pick<ItemRow, "type" | "on_hand"> & { low_stock?: number | null };
}) {
  const fm = useFormatMessage();
  if (row.type !== "tracked") return <Badge tone="neutral">{fm(itm.notStocked)}</Badge>;
  if (row.on_hand === null) return <Badge tone="info">{fm(itm.stockPending)}</Badge>;
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      <Badge tone="success">{fm(itm.stockOnHand, { qty: row.on_hand })}</Badge>
      <LowStockBadge count={row.low_stock ?? 0} />
    </span>
  );
}

/** H-07-T12: red badge when locations are below their reorder point (open low-stock alerts). */
export function LowStockBadge({ count }: { count: number }) {
  const fm = useFormatMessage();
  if (!count) return null;
  return (
    <Badge tone="danger" dot data-low-stock={count} title={fm(rm.lowBadgeTitle, { count })}>
      {fm(rm.lowBadge, { count })}
    </Badge>
  );
}

export function MarginBadge({ pct }: { pct: string | null }) {
  const fm = useFormatMessage();
  if (pct === null) return <span className="text-xs text-fg-muted">{fm(itm.noMargin)}</span>;
  const value = Number(pct);
  const tone = value < 0 ? "danger" : value < 20 ? "warning" : "success";
  return <Badge tone={tone}>{fm(itm.marginBadge, { pct })}</Badge>;
}

/** A row with its page URL (the grid opens it). */
export type Row = ItemRow & { url?: string };

export function useItemColumns(): DataGridColumn<Row>[] {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  return useMemo<DataGridColumn<Row>[]>(
    () => [
      {
        id: "code",
        header: fm(itm.code),
        accessor: (row) => row.code,
        hideable: false,
        sortable: true,
        width: 140,
        cell: (row) => (
          <span className="inline-flex items-center gap-2" data-item-row={row.id}>
            <Link
              href={row.url ?? ""}
              className="font-semibold text-fg underline"
              onClick={(event) => event.stopPropagation()}
            >
              {row.code}
            </Link>
            {row.archived ? <Badge tone="neutral">{fm(itm.archivedBadge)}</Badge> : null}
          </span>
        ),
      },
      {
        id: "name",
        header: fm(itm.name),
        accessor: (row) => row.name,
        sortable: true,
        cell: (row) => (
          <span className="inline-flex items-center gap-2">
            {row.thumbnail ? (
              // A signed, short-lived storage URL: a background, not an optimised <img>.
              <span
                aria-hidden="true"
                className="inline-block size-6 shrink-0 rounded-sm bg-cover bg-center"
                style={{ backgroundImage: `url("${row.thumbnail}")` }}
                data-thumbnail=""
              />
            ) : null}
            {row.name}
          </span>
        ),
      },
      {
        id: "type",
        header: fm(itm.type),
        accessor: (row) => fm(itm.typeLabel, { type: row.type }),
        width: 150,
      },
      { id: "sku", header: fm(itm.sku), accessor: (row) => row.sku ?? "", width: 130 },
      { id: "barcode", header: fm(itm.barcode), accessor: (row) => row.barcode ?? "", width: 150 },
      {
        id: "category",
        header: fm(itm.category),
        accessor: (row) => row.category?.name ?? "",
        width: 160,
      },
      {
        id: "sales_price",
        header: fm(itm.salesPrice),
        accessor: (row) => row.sales_price,
        cell: (row) => (row.sales_price ? formatMoney(row.sales_price, { locale }) : ""),
        align: "end",
        sortable: true,
        width: 120,
      },
      {
        id: "purchase_price",
        header: fm(itm.purchasePrice),
        accessor: (row) => row.purchase_price,
        cell: (row) => (row.purchase_price ? formatMoney(row.purchase_price, { locale }) : ""),
        align: "end",
        width: 120,
      },
      {
        id: "stock",
        header: fm(itm.stock),
        accessor: (row) => row.on_hand,
        cell: (row) => <StockBadge row={row} />,
        width: 210,
      },
      {
        id: "margin",
        header: fm(itm.margin),
        accessor: (row) => row.margin_pct,
        cell: (row) => <MarginBadge pct={row.margin_pct} />,
        width: 130,
      },
    ],
    [fm, locale],
  );
}

export interface ItemListProps {
  org: string;
  /** May the person add and edit items (`inventory.items.manage`)? */
  canManage?: boolean;
  /** `?category=` from the search result of a category (H-01-T14). */
  initialCategory?: string | null;
  navigate?: (href: string) => void;
}

function isTyping(target: EventTarget | null): boolean {
  const node = target as HTMLElement | null;
  if (!node) return false;
  const tag = node.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || node.isContentEditable;
}

export function ItemList({
  org,
  canManage = true,
  initialCategory = null,
  navigate = (href) => window.location.assign(href),
}: Readonly<ItemListProps>) {
  const fm = useFormatMessage();
  const labels = useLabels();
  const columns = useItemColumns();
  const columnIds = useMemo(() => columns.map((c) => c.id), [columns]);
  const rootRef = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<ItemListState>({
    view: ITEM_VIEW,
    category: initialCategory,
    types: [],
    status: "active",
  });
  const [rows, setRows] = useState<Row[]>([]);
  const [page, setPage] = useState<ItemListPage | null>(null);
  const [offset, setOffset] = useState(0);
  const [status, setStatus] = useState<DataGridStatus>("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [attempt, setAttempt] = useState(0);
  const [views, setViews] = useState<ListView[]>([]);
  const [activeView, setActiveView] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const { view, category, types } = state;
  const search = view.search.trim();
  const ordering = orderingParam(view);

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    const timer = setTimeout(
      () => {
        void itemsApi
          .list(org, {
            q: search,
            types,
            category,
            status: state.status,
            ordering,
            limit: PAGE_SIZE,
            offset,
          })
          .then((result) => {
            if (cancelled) return;
            const decision = result.status === 402 ? decisionFromError(result.body) : null;
            if (decision) {
              setGated(decision);
              setStatus("ready");
            } else if (result.status === 200 && Array.isArray(result.body?.results)) {
              setGated(null);
              const got = result.body.results.map((r) => ({ ...r, url: itemUrl(org, r.id) }));
              setRows((before) => (offset === 0 ? got : [...before, ...got]));
              setPage(result.body);
              setStatus("ready");
            } else setStatus("error");
          })
          .catch(() => !cancelled && setStatus("error"));
      },
      search ? SEARCH_DEBOUNCE_MS : 0,
    );
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [org, search, types, category, state.status, ordering, offset, attempt]);

  useEffect(() => {
    void itemsApi
      .categories(org)
      .then((r) => setCategories(r.status === 200 ? r.body.results : []))
      .catch(() => setCategories([]));
  }, [org]);

  const change = useCallback((next: Partial<ItemListState>) => {
    setState((current) => ({ ...current, ...next }));
    setOffset(0);
  }, []);

  const applyView = useCallback(
    (saved: ListView) => {
      setState(itemViewState(saved, columnIds));
      setOffset(0);
      setActiveView(saved.id);
    },
    [columnIds],
  );

  useEffect(() => {
    let cancelled = false;
    void itemViewsApi
      .list(org)
      .then((result) => {
        if (cancelled || result.status !== 200 || !Array.isArray(result.body)) return;
        setViews(result.body);
        const opening = result.body.find((v) => v.is_default);
        if (opening && !initialCategory) applyView(opening);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per organisation
  }, [org]);

  // `/` searches and `N` adds an item, anywhere on the page but in a field.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.ctrlKey || event.metaKey || event.altKey || isTyping(event.target)) return;
      if (event.key === "/") {
        const box = rootRef.current?.querySelector<HTMLInputElement>('input[type="search"]');
        if (box) {
          event.preventDefault();
          box.focus();
        }
      } else if ((event.key === "n" || event.key === "N") && canManage) {
        event.preventDefault();
        navigate(itemUrl(org, "new"));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [org, canManage, navigate]);

  const active = views.find((v) => v.id === activeView) ?? null;
  const modified =
    active !== null &&
    JSON.stringify(itemViewFields(itemViewState(active, columnIds), columnIds)) !==
      JSON.stringify(itemViewFields(state, columnIds));
  const saveView = async (name: string): Promise<string | null> => {
    const result = await itemViewsApi.create(org, { name, ...itemViewFields(state, columnIds) });
    if (result.status !== 201) return fm(itm.viewNotSaved);
    setViews((all) => [...all, result.body]);
    setActiveView(result.body.id);
    return null;
  };
  const updateView = async () => {
    if (!active) return;
    const result = await itemViewsApi.update(org, active.id, itemViewFields(state, columnIds));
    if (result.status === 200)
      setViews((all) => all.map((v) => (v.id === active.id ? result.body : v)));
  };
  const deleteView = async (saved: ListView) => {
    const result = await itemViewsApi.remove(org, saved.id);
    if (result.status === 204 || result.status === 200) {
      setViews((all) => all.filter((v) => v.id !== saved.id));
      setActiveView(null);
    }
  };

  const inventory = page?.inventory_included ?? true;
  const counts = page?.type_counts;
  const allCount = counts ? ITEM_TYPES.reduce((sum, t) => sum + (counts[t] ?? 0), 0) : 0;
  const toggleType = (type: ItemType) =>
    change({ types: types.includes(type) ? types.filter((t) => t !== type) : [...types, type] });
  const chip = (pressed: boolean) =>
    `rounded-full border px-3 py-1 text-sm ${
      pressed
        ? "border-border-strong bg-surface-muted font-semibold text-fg"
        : "border-border text-fg-muted"
    }`;

  const filtered =
    search !== "" || types.length > 0 || category !== null || state.status !== "active";
  const errorState = (
    <ErrorState
      title={fm(itm.failed)}
      retryLabel={fm(itm.retry)}
      onRetry={() => setAttempt((n) => n + 1)}
    />
  );

  return (
    <div ref={rootRef} className="flex flex-col gap-5" data-items-page="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(itm.title)}</h1>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href={`/o/${org}/inventory/price-lists`}
            className="rounded-md px-3 py-2 text-sm text-fg-link underline"
          >
            {fm(itm.priceLists)}
          </Link>
          {canManage ? (
            <>
              <Link
                href={`/o/${org}/inventory/items/import`}
                className="rounded-md px-3 py-2 text-sm text-fg-link underline"
              >
                {fm(itm.importItems)}
              </Link>
              <Link
                href={itemUrl(org, "new")}
                className="inline-flex min-h-touch-target items-center justify-center gap-2 rounded-md border px-4 text-sm font-semibold whitespace-nowrap transition-colors lg:pointer-fine:min-h-control-md border-transparent bg-surface-accent text-fg-on-accent hover:bg-surface-accent-hover"
                aria-keyshortcuts="N"
                data-add-item=""
              >
                {fm(itm.addItem)}
              </Link>
            </>
          ) : null}
        </div>
      </div>
      {!canManage ? <p className="text-sm text-fg-muted">{fm(itm.readOnly)}</p> : null}
      <SavedViewChips
        views={views}
        activeId={activeView}
        modified={modified}
        onApply={applyView}
        onSave={saveView}
        onUpdate={() => void updateView()}
        onDelete={(saved) => void deleteView(saved)}
      />
      {gated ? (
        <GatedPanel decision={gated} />
      ) : (
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start">
          <nav
            aria-label={fm(itm.categories)}
            className="flex flex-col gap-1 lg:w-56"
            data-category-tree=""
          >
            <h2 className="text-sm font-semibold text-fg">{fm(itm.categories)}</h2>
            <ul className="flex flex-col gap-0.5">
              <li>
                <button
                  type="button"
                  aria-pressed={category === null}
                  className={`w-full rounded-md px-2 py-1 text-start text-sm ${category === null ? "bg-surface-muted font-semibold text-fg" : "text-fg-muted"}`}
                  onClick={() => change({ category: null })}
                >
                  {fm(itm.allCategories)}
                </button>
              </li>
              {categories.map((c) => (
                <li key={c.id} style={{ paddingInlineStart: `${(c.depth - 1) * 12}px` }}>
                  <button
                    type="button"
                    aria-pressed={category === c.id}
                    data-category={c.id}
                    className={`w-full rounded-md px-2 py-1 text-start text-sm ${category === c.id ? "bg-surface-muted font-semibold text-fg" : "text-fg-muted"}`}
                    onClick={() => change({ category: c.id })}
                  >
                    {c.item_count === null
                      ? c.name
                      : fm(itm.categoryCount, { name: c.name, count: c.item_count })}
                  </button>
                </li>
              ))}
              <li>
                <button
                  type="button"
                  aria-pressed={category === "none"}
                  className={`w-full rounded-md px-2 py-1 text-start text-sm ${category === "none" ? "bg-surface-muted font-semibold text-fg" : "text-fg-muted"}`}
                  onClick={() => change({ category: "none" })}
                >
                  {fm(itm.noCategory)}
                </button>
              </li>
            </ul>
          </nav>
          <div className="flex min-w-0 flex-1 flex-col gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <div role="group" aria-label={fm(itm.types)} className="flex flex-wrap gap-1">
                <button
                  type="button"
                  aria-pressed={types.length === 0}
                  className={chip(types.length === 0)}
                  onClick={() => change({ types: [] })}
                  data-type-chip="all"
                >
                  {fm(itm.typeChip, { type: "all", count: allCount })}
                </button>
                {ITEM_TYPES.map((type) =>
                  type === "tracked" && !inventory ? (
                    <span key={type} className={`${chip(false)} opacity-70`} data-type-chip={type}>
                      {fm(itm.typeChipGated)}
                    </span>
                  ) : (
                    <button
                      key={type}
                      type="button"
                      aria-pressed={types.includes(type)}
                      className={chip(types.includes(type))}
                      onClick={() => toggleType(type)}
                      data-type-chip={type}
                    >
                      {fm(itm.typeChip, { type, count: counts?.[type] ?? 0 })}
                    </button>
                  ),
                )}
              </div>
              <div role="group" aria-label={fm(itm.statuses)} className="flex flex-wrap gap-1">
                {(["active", "archived", "all"] as const).map((value) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={state.status === value}
                    className={chip(state.status === value)}
                    onClick={() => change({ status: value })}
                    data-status-chip={value}
                  >
                    {fm(itm.statusChip, { status: value })}
                  </button>
                ))}
              </div>
            </div>
            <DataGrid
              manual
              data={rows}
              totalCount={page?.count}
              columns={columns}
              getRowId={(row) => row.id}
              getRowLabel={(row) => `${row.code} ${row.name}`}
              labels={labels}
              status={status === "ready" && !page ? "loading" : status}
              view={view}
              onViewChange={(next) => change({ view: next })}
              isFiltered={filtered}
              searchPlaceholder={fm(itm.search)}
              onRowOpen={(row) => navigate(itemUrl(org, row.id))}
              letterKeys
              selectable={canManage}
              selectedIds={selected}
              onSelectionChange={setSelected}
              bulkActions={(chosen) => (
                <ItemBulkEdit
                  org={org}
                  ids={chosen.map((r) => r.id)}
                  onDone={() => {
                    setOffset(0);
                    setAttempt((n) => n + 1);
                  }}
                />
              )}
              emptyState={
                <EmptyState
                  title={fm(itm.emptyTitle)}
                  body={fm(itm.emptyBody)}
                  actions={
                    canManage
                      ? [
                          <Link
                            key="add"
                            href={itemUrl(org, "new")}
                            className="font-semibold text-fg underline"
                          >
                            {fm(itm.addItem)}
                          </Link>,
                          <Link
                            key="import"
                            href={`/o/${org}/inventory/items/import`}
                            className="text-fg underline"
                          >
                            {fm(itm.importItems)}
                          </Link>,
                          <Link
                            key="scan"
                            href={`${itemUrl(org, "new")}?scan=1`}
                            className="text-fg underline"
                          >
                            {fm(itm.scanFirst)}
                          </Link>,
                        ]
                      : undefined
                  }
                  compact
                />
              }
              noResultsState={<EmptyState title={fm(itm.noResults)} compact />}
              errorState={errorState}
            />
            {page?.next_offset !== null && page?.next_offset !== undefined ? (
              <div className="flex justify-center">
                <Button size="sm" onClick={() => setOffset(page.next_offset ?? 0)}>
                  {fm(itm.more)}
                </Button>
              </div>
            ) : null}
            <p className="text-xs text-fg-muted">{fm(itm.keyboardHint)}</p>
          </div>
        </div>
      )}
    </div>
  );
}
