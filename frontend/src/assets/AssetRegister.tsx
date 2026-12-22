"use client";

/**
 * The fixed-asset register (I-01-T16, wireframes i01-117 and i01-119),
 * `/o/:org/accounting/fixed-assets`: opens with **no setup** (the start date is the conversion
 * date, shown in one line — gap #34). The reconciliation strip on top ties the register to the GL;
 * tabs Draft / Registered / Disposed / All with their counts (a tab's count is its list's count:
 * the API counts with the other filters applied); a type filter; search on number, name, serial
 * and location; a server-side `DataGrid` with the column chooser, sort and density; saved views
 * (`assets.register`); pages of 50 with "Show more" and the filtered total cost.
 *
 * States: loading skeleton, the first-run empty state (one sentence; Add asset, Import register,
 * Create from a bill), no results, error with retry, the locked panel on a 402 (never hidden);
 * read-only people get the list without the add actions. Keyboard: `/` search, `N` add, J/K move,
 * Enter opens.
 */
import {
  Button,
  DataGrid,
  EMPTY_VIEW,
  EmptyState,
  ErrorState,
  StatusBadge,
  formatDate,
  formatMoney,
  type AppLocale,
  type DataGridColumn,
  type DataGridLabels,
  type DataGridStatus,
  type FeatureDecision,
  type GridViewState,
  type StatusKey,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { lm } from "@/contacts/listMessages";
import { useFormatMessage } from "@/i18n";
import { SavedViewChips } from "@/sales/invoices/SavedViewChips";
import type { ListView } from "@/sales/invoices/savedViews";

import {
  ASSET_STATUSES,
  assetUrl,
  assetsApi,
  importUrl,
  newAssetUrl,
  type AssetListPage,
  type AssetRow,
  type AssetStatus,
  type AssetType,
  type Overview,
} from "./api";
import { alm } from "./listMessages";
import { assetLabels } from "./messages";
import { ReconciliationStrip } from "./ReconciliationStrip";
import { DisposalList } from "./disposals/DisposalList";
import {
  assetViewFields,
  assetViewState,
  assetViewsApi,
  type AssetListState,
  type AssetTab,
} from "./savedViews";

export const PAGE_SIZE = 50;
export const SEARCH_DEBOUNCE_MS = 300;
const SORTABLE = ["number", "name", "cost", "in_service_date"];
const TABS: readonly AssetTab[] = ["draft", "registered", "disposed", "all"];
const STATUS_KEYS: Record<AssetStatus, StatusKey> = {
  draft: "draft",
  registered: "active",
  disposed: "archived",
};

export const ASSET_VIEW: GridViewState = { ...EMPTY_VIEW };

export function orderingParam(view: GridViewState): string {
  const [first] = view.sorting;
  if (!first || !SORTABLE.includes(first.id)) return "number";
  return first.desc ? `-${first.id}` : first.id;
}

function useLabels(): DataGridLabels {
  const fm = useFormatMessage();
  return {
    grid: fm(alm.caption),
    search: fm(alm.search),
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
    resultCount: (shown, total) => fm(alm.results, { shown, total }),
    loading: fm(alm.loading),
  };
}

export function AssetStatusChip({ status }: { status: AssetStatus }) {
  const fm = useFormatMessage();
  return <StatusBadge status={STATUS_KEYS[status]} label={fm(assetLabels.status, { status })} />;
}

export type Row = AssetRow & { url?: string };

export function useAssetColumns(): DataGridColumn<Row>[] {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  return useMemo<DataGridColumn<Row>[]>(
    () => [
      {
        id: "number",
        header: fm(alm.colNumber),
        accessor: (row) => row.number,
        hideable: false,
        sortable: true,
        width: 110,
      },
      {
        id: "name",
        header: fm(alm.colName),
        accessor: (row) => row.name,
        hideable: false,
        sortable: true,
        cell: (row) => (
          <Link
            href={row.url ?? ""}
            className="font-semibold text-fg underline"
            onClick={(event) => event.stopPropagation()}
            data-asset-row={row.id}
          >
            {row.name}
          </Link>
        ),
      },
      {
        id: "type",
        header: fm(alm.colType),
        accessor: (row) => row.asset_type.name,
        width: 180,
      },
      {
        id: "in_service_date",
        header: fm(alm.colInService),
        accessor: (row) => row.in_service_date,
        sortable: true,
        cell: (row) =>
          row.in_service_date ? (
            formatDate(row.in_service_date, { locale })
          ) : (
            <span className="text-fg-muted">{fm(alm.noDate)}</span>
          ),
        width: 130,
      },
      {
        id: "cost",
        header: fm(alm.colCost),
        accessor: (row) => row.cost,
        sortable: true,
        align: "end",
        cell: (row) => <span className="tabular-nums">{formatMoney(row.cost, { locale })}</span>,
        width: 140,
      },
      {
        id: "method",
        header: fm(alm.colMethod),
        accessor: (row) => fm(assetLabels.method, { method: row.book_method }),
        width: 150,
      },
      {
        id: "cca_class",
        header: fm(alm.colClass),
        accessor: (row) => row.cca_class?.class_no ?? "",
        cell: (row) =>
          row.cca_class ? (
            fm(assetLabels.classShort, { classNo: row.cca_class.class_no })
          ) : (
            <span className="text-fg-muted">{fm(alm.noClass)}</span>
          ),
        width: 110,
      },
      {
        id: "serial_number",
        header: fm(alm.colSerial),
        accessor: (row) => row.serial_number,
        width: 130,
      },
      {
        id: "location",
        header: fm(alm.colLocation),
        accessor: (row) => row.location,
        width: 150,
      },
      {
        id: "source",
        header: fm(alm.colSource),
        accessor: (row) => row.source.kind,
        cell: (row) =>
          row.source.kind === "bill"
            ? fm(assetLabels.fromBill, { number: row.source.bill_number ?? "" })
            : row.source.kind === "journal"
              ? fm(assetLabels.fromJournal, { number: row.source.entry_number ?? "" })
              : fm(assetLabels.manual),
        width: 140,
      },
      {
        id: "status",
        header: fm(alm.colStatus),
        accessor: (row) => row.status,
        cell: (row) => <AssetStatusChip status={row.status} />,
        width: 130,
      },
    ],
    [fm, locale],
  );
}

export interface AssetRegisterProps {
  org: string;
  /** May the person add and edit assets (`assets.manage`)? */
  canManage?: boolean;
  navigate?: (href: string) => void;
}

function isTyping(target: EventTarget | null): boolean {
  const node = target as HTMLElement | null;
  if (!node) return false;
  const tag = node.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || node.isContentEditable;
}

export function AssetRegister({
  org,
  canManage = true,
  navigate = (href) => window.location.assign(href),
}: Readonly<AssetRegisterProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const labels = useLabels();
  const columns = useAssetColumns();
  const columnIds = useMemo(() => columns.map((c) => c.id), [columns]);
  const rootRef = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<AssetListState>({
    view: ASSET_VIEW,
    tab: "all",
    assetType: null,
  });
  const [rows, setRows] = useState<Row[]>([]);
  const [page, setPage] = useState<AssetListPage | null>(null);
  const [offset, setOffset] = useState(0);
  const [status, setStatus] = useState<DataGridStatus>("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [views, setViews] = useState<ListView[]>([]);
  const [activeView, setActiveView] = useState<string | null>(null);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [types, setTypes] = useState<AssetType[]>([]);
  const { view, tab, assetType } = state;
  const search = view.search.trim();
  const ordering = orderingParam(view);

  useEffect(() => {
    let cancelled = false;
    void assetsApi.overview(org).then((result) => {
      if (!cancelled && result.status === 200 && result.body?.start_date) setOverview(result.body);
    });
    void assetsApi.types(org).then((result) => {
      if (!cancelled && result.status === 200 && Array.isArray(result.body?.results))
        setTypes(result.body.results);
    });
    return () => {
      cancelled = true;
    };
  }, [org, attempt]);

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    const timer = setTimeout(
      () => {
        void assetsApi
          .list(org, {
            q: search,
            statuses: tab === "all" ? [] : [tab],
            assetType,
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
              const got = result.body.results.map((r) => ({ ...r, url: assetUrl(org, r.id) }));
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
  }, [org, search, tab, assetType, ordering, offset, attempt]);

  const change = useCallback((next: Partial<AssetListState>) => {
    setState((current) => ({ ...current, ...next }));
    setOffset(0);
  }, []);

  const applyView = useCallback(
    (saved: ListView) => {
      setState(assetViewState(saved, columnIds));
      setOffset(0);
      setActiveView(saved.id);
    },
    [columnIds],
  );

  useEffect(() => {
    let cancelled = false;
    void assetViewsApi
      .list(org)
      .then((result) => {
        if (cancelled || result.status !== 200 || !Array.isArray(result.body)) return;
        setViews(result.body);
        const opening = result.body.find((v) => v.is_default);
        if (opening) applyView(opening);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per organisation
  }, [org]);

  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.ctrlKey || event.metaKey || event.altKey || isTyping(event.target)) return;
      if (event.key === "/") {
        const box = rootRef.current?.querySelector<HTMLInputElement>('input[type="search"]');
        if (box) {
          event.preventDefault();
          box.focus();
        }
      } else if ((event.key === "n" || event.key === "N") && canManage) {
        event.preventDefault();
        navigate(newAssetUrl(org));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [org, canManage, navigate]);

  const active = views.find((v) => v.id === activeView) ?? null;
  const modified =
    active !== null &&
    JSON.stringify(assetViewFields(assetViewState(active, columnIds), columnIds)) !==
      JSON.stringify(assetViewFields(state, columnIds));
  const saveView = async (name: string): Promise<string | null> => {
    const result = await assetViewsApi.create(org, { name, ...assetViewFields(state, columnIds) });
    if (result.status !== 201) return fm(alm.viewNotSaved);
    setViews((all) => [...all, result.body]);
    setActiveView(result.body.id);
    return null;
  };
  const updateView = async () => {
    if (!active) return;
    const result = await assetViewsApi.update(org, active.id, assetViewFields(state, columnIds));
    if (result.status === 200)
      setViews((all) => all.map((v) => (v.id === active.id ? result.body : v)));
  };
  const deleteView = async (saved: ListView) => {
    const result = await assetViewsApi.remove(org, saved.id);
    if (result.status === 204 || result.status === 200) {
      setViews((all) => all.filter((v) => v.id !== saved.id));
      setActiveView(null);
    }
  };

  const counts = page?.status_counts;
  const countOf = (value: AssetTab) =>
    value === "all"
      ? ASSET_STATUSES.reduce((sum, s) => sum + (counts?.[s] ?? 0), 0)
      : (counts?.[value] ?? 0);
  const onTabKey = (event: KeyboardEvent<HTMLButtonElement>) => {
    const index = TABS.indexOf(tab);
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = TABS[(index + step + TABS.length) % TABS.length] ?? "all";
    change({ tab: next });
    rootRef.current?.querySelector<HTMLButtonElement>(`[data-asset-tab="${next}"]`)?.focus();
  };
  const filtered = search !== "" || tab !== "all" || assetType !== null;
  const firstRun = overview?.empty === true && !filtered;
  const firstRunActions = canManage
    ? [
        <Link key="add" href={newAssetUrl(org)} className="font-semibold text-fg underline">
          {fm(alm.addAsset)}
        </Link>,
        <Link key="import" href={importUrl(org)} className="text-fg underline">
          {fm(alm.importRegister)}
        </Link>,
        <Link key="bill" href={`/o/${org}/purchases/bills`} className="text-fg underline">
          {fm(alm.fromBill)}
        </Link>,
      ]
    : undefined;

  return (
    <div ref={rootRef} className="flex flex-col gap-5" data-asset-register="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(alm.title)}</h1>
        {canManage && !gated ? (
          <div className="flex flex-wrap items-center gap-2">
            <Link
              href={`/o/${encodeURIComponent(org)}/accounting/fixed-assets/templates`}
              className="rounded-md px-3 py-2 text-sm text-fg-link underline"
              data-asset-templates=""
            >
              {fm(alm.templates)}
            </Link>
            <Link
              href={importUrl(org)}
              className="rounded-md px-3 py-2 text-sm text-fg-link underline"
            >
              {fm(alm.importRegister)}
            </Link>
            <Link
              href={newAssetUrl(org)}
              className="inline-flex min-h-touch-target items-center justify-center gap-2 rounded-md border px-4 text-sm font-semibold whitespace-nowrap transition-colors lg:pointer-fine:min-h-control-md border-transparent bg-surface-accent text-fg-on-accent hover:bg-surface-accent-hover"
              aria-keyshortcuts="N"
              data-add-asset=""
            >
              {fm(alm.addAsset)}
            </Link>
          </div>
        ) : null}
      </div>
      {overview && !gated ? (
        <p className="text-sm text-fg-muted" data-start-date={overview.start_date}>
          {fm(alm.startDate, {
            source: overview.start_source,
            date: formatDate(overview.start_date, { locale }),
          })}
        </p>
      ) : null}
      {!canManage ? <p className="text-sm text-fg-muted">{fm(alm.readOnly)}</p> : null}
      {gated ? (
        <GatedPanel decision={gated} />
      ) : (
        <>
          <ReconciliationStrip org={org} refresh={attempt} />
          {firstRun ? (
            <EmptyState
              title={fm(alm.emptyTitle)}
              body={fm(alm.emptyBody)}
              actions={firstRunActions}
            />
          ) : (
            <div className="flex min-w-0 flex-col gap-3">
              <SavedViewChips
                views={views}
                activeId={activeView}
                modified={modified}
                onApply={applyView}
                onSave={saveView}
                onUpdate={() => void updateView()}
                onDelete={(saved) => void deleteView(saved)}
              />
              <div className="flex flex-wrap items-center gap-3">
                <div role="tablist" aria-label={fm(alm.tabs)} className="flex flex-wrap gap-1">
                  {TABS.map((value) => (
                    <button
                      key={value}
                      type="button"
                      role="tab"
                      aria-selected={tab === value}
                      tabIndex={tab === value ? 0 : -1}
                      className={`min-h-11 rounded-md border-b-2 px-3 py-1 text-sm ${
                        tab === value
                          ? "border-border-strong font-semibold text-fg"
                          : "border-transparent text-fg-muted"
                      }`}
                      onClick={() => change({ tab: value })}
                      onKeyDown={onTabKey}
                      data-asset-tab={value}
                    >
                      {fm(alm.tab, { status: value, count: countOf(value) })}
                    </button>
                  ))}
                </div>
                <label className="flex items-center gap-2 text-sm text-fg">
                  {fm(alm.typeFilter)}
                  <select
                    className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm"
                    value={assetType ?? ""}
                    onChange={(event) => change({ assetType: event.target.value || null })}
                    data-type-filter=""
                  >
                    <option value="">{fm(alm.anyType)}</option>
                    {types.map((kind) => (
                      <option key={kind.id} value={kind.id}>
                        {kind.name}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <DataGrid
                manual
                data={rows}
                totalCount={page?.count}
                columns={columns}
                getRowId={(row) => row.id}
                getRowLabel={(row) => `${row.number} ${row.name}`}
                labels={labels}
                status={status === "ready" && !page ? "loading" : status}
                view={view}
                onViewChange={(next) => change({ view: next })}
                isFiltered={filtered}
                searchPlaceholder={fm(alm.search)}
                onRowOpen={(row) => navigate(assetUrl(org, row.id))}
                letterKeys
                emptyState={
                  <EmptyState
                    title={fm(alm.emptyTitle)}
                    body={fm(alm.emptyBody)}
                    actions={firstRunActions}
                    compact
                  />
                }
                noResultsState={<EmptyState title={fm(alm.noResults)} compact />}
                errorState={
                  <ErrorState
                    title={fm(alm.failed)}
                    retryLabel={fm(alm.retry)}
                    onRetry={() => setAttempt((n) => n + 1)}
                  />
                }
              />
              {page ? (
                <p className="text-sm tabular-nums text-fg" data-total-cost="">
                  {fm(alm.total, { amount: formatMoney(page.total_cost, { locale }) })}
                </p>
              ) : null}
              {page?.next_offset !== null && page?.next_offset !== undefined ? (
                <div className="flex justify-center">
                  <Button size="sm" onClick={() => setOffset(page.next_offset ?? 0)}>
                    {fm(alm.more)}
                  </Button>
                </div>
              ) : null}
              <p className="text-xs text-fg-muted">{fm(alm.keyboardHint)}</p>
              {tab === "disposed" ? (
                <DisposalList org={org} onChanged={() => setAttempt((n) => n + 1)} />
              ) : null}
            </div>
          )}
        </>
      )}
    </div>
  );
}
