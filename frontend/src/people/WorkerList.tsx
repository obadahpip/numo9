"use client";

/**
 * Employee list (M-01-T11, wireframe m01-300), `/o/:org/people/employees`: every worker in a
 * server-side `DataGrid` — employee no., name (preferred name first), type, province of
 * employment, hire date, pay method, the masked SIN (`*** *** 286`, never the value) and a status
 * chip (icon-free text, never colour alone). Employees / Contractors / All tabs with counts,
 * status chips, a province filter, "Show archived", search on name and employee number, sort,
 * the column chooser (hide / reorder) and saved views (`people.workers`). Export downloads the
 * visible columns as CSV or Excel from the server, which never writes SIN or bank numbers.
 *
 * States: loading, teaching empty state ("Add first employee" / Import), no results, error with
 * retry, the locked panel on a 402 (HR is part of the Payroll product — never a redirect).
 * Read-only people (no `hr.worker.edit`) get the list without New / Import.
 *
 * N-11-T10: a Classification column (the badge — icon + word — and View / Review / Continue /
 * Classify) and a Classification filter with counts, from the classification badges API; both
 * stay hidden for people without classification access.
 *
 * Keyboard: `/` focuses the search, `N` opens the add-employee wizard, J / K move, Enter opens.
 */
import {
  Button,
  DataGrid,
  EMPTY_VIEW,
  EmptyState,
  ErrorState,
  StatusBadge,
  formatDate,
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
import { SavedViewChips } from "@/sales/invoices/SavedViewChips";
import type { ListView } from "@/sales/invoices/savedViews";

import {
  PROVINCES,
  WORKER_STATUSES,
  newWorkerUrl,
  workerUrl,
  workersApi,
  type Province,
  type WorkerPage,
  type WorkerRow,
  type WorkerStatus,
  type WorkerType,
} from "./api";
import {
  BADGE_STATES,
  classificationApi,
  classificationUrl,
  type Badge,
  type BadgeState,
} from "./classification/api";
import { ClassificationBadge } from "./classification/ClassificationBadge";
import { cbm } from "./classification/messages";
import { pm, wlm } from "./messages";
import {
  visibleColumns,
  workerViewFields,
  workerViewState,
  workerViewsApi,
  type WorkerListState,
} from "./savedViews";

export const PAGE_SIZE = 200;
export const SEARCH_DEBOUNCE_MS = 300;
const SORTS: Record<string, string> = {
  name: "name",
  employee_number: "number",
  hire_date: "hire_date",
};

export function orderingParam(view: GridViewState): string {
  const [first] = view.sorting;
  const key = first ? SORTS[first.id] : undefined;
  if (!first || !key) return "name";
  return first.desc ? `-${key}` : key;
}

function useLabels(): DataGridLabels {
  const fm = useFormatMessage();
  return {
    grid: fm(wlm.caption),
    search: fm(wlm.search),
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
    resultCount: (shown, total) => fm(wlm.results, { shown, total }),
    loading: fm(wlm.loading),
  };
}

export function WorkerStatusChip({ status }: { status: WorkerStatus }) {
  const fm = useFormatMessage();
  return <StatusBadge status={status} label={fm(pm.status, { status })} />;
}

export function useWorkerColumns(
  badges: Record<string, Badge> | null = null,
  org = "",
): DataGridColumn<WorkerRow>[] {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  return useMemo<DataGridColumn<WorkerRow>[]>(
    () => [
      {
        id: "employee_number",
        header: fm(wlm.number),
        accessor: (row) => row.employee_number,
        sortable: true,
        width: 120,
      },
      {
        id: "name",
        // Names are what people look for: never squeezed to "Chen, …" by narrower columns.
        width: 240,
        header: fm(wlm.name),
        accessor: (row) => row.display_name,
        hideable: false,
        sortable: true,
        cell: (row) => (
          <Link
            href={row.url}
            className="font-semibold text-fg underline"
            onClick={(event) => event.stopPropagation()}
            data-worker-row={row.id}
          >
            {fm(wlm.sortName, {
              last: row.legal_last_name,
              first: row.preferred_name || row.legal_first_name,
            })}
          </Link>
        ),
      },
      {
        id: "type",
        header: fm(wlm.typeColumn),
        accessor: (row) => fm(pm.type, { type: row.type }),
        width: 120,
      },
      ...(badges
        ? [
            {
              id: "classification",
              header: fm(cbm.column),
              accessor: (row: WorkerRow) => badges[row.id]?.state ?? "",
              cell: (row: WorkerRow) => {
                const found = badges[row.id];
                if (!found) return null;
                return (
                  <span className="flex flex-wrap items-center gap-2">
                    <ClassificationBadge badge={found} />
                    <Link
                      href={classificationUrl(org, row.id)}
                      className="text-sm text-fg underline"
                      aria-label={fm(cbm.actionFor, {
                        state: found.state,
                        name: row.display_name,
                      })}
                      onClick={(event) => event.stopPropagation()}
                    >
                      {fm(cbm.action, { state: found.state })}
                    </Link>
                  </span>
                );
              },
              width: 260,
            } satisfies DataGridColumn<WorkerRow>,
          ]
        : []),
      {
        id: "province_of_employment",
        header: fm(wlm.provinceColumn),
        accessor: (row) => row.province_of_employment,
        cell: (row) => (
          <abbr
            title={fm(pm.province, { code: row.province_of_employment })}
            // An abbreviation, not a link: no (dotted) underline.
            className="no-underline [text-decoration:none]"
          >
            {row.province_of_employment}
          </abbr>
        ),
        width: 100,
      },
      {
        id: "hire_date",
        header: fm(wlm.hireDate),
        accessor: (row) => row.hire_date,
        cell: (row) => formatDate(row.hire_date, { locale }),
        sortable: true,
        width: 130,
      },
      {
        id: "pay_method",
        header: fm(wlm.payMethodColumn),
        accessor: (row) => fm(pm.payMethod, { method: row.pay_method }),
        width: 140,
      },
      {
        id: "email",
        header: fm(wlm.email),
        accessor: (row) => row.email,
        width: 220,
      },
      {
        id: "sin",
        header: fm(wlm.sinColumn),
        accessor: (row) => row.sin.masked,
        cell: (row) =>
          row.sin.has_value ? (
            <span className="font-mono tabular-nums" data-sin-mask="">
              {row.sin.masked}
            </span>
          ) : (
            <span className="text-fg-muted">{fm(wlm.noSin)}</span>
          ),
        width: 130,
      },
      {
        id: "status",
        header: fm(wlm.statusColumn),
        accessor: (row) => row.status,
        cell: (row) => <WorkerStatusChip status={row.status} />,
        width: 130,
      },
    ],
    [fm, locale, badges, org],
  );
}

/** List column → export column (the SIN column has none: it is never exported). */
const EXPORT_COLUMNS: Record<string, string[]> = {
  employee_number: ["employee_number"],
  name: ["legal_last_name", "legal_first_name", "preferred_name"],
  type: ["type"],
  province_of_employment: ["province_of_employment"],
  hire_date: ["hire_date"],
  pay_method: ["pay_method"],
  email: ["email"],
  status: ["status"],
};

export function exportColumns(visible: string[]): string[] {
  return visible.flatMap((id) => EXPORT_COLUMNS[id] ?? []);
}

export interface WorkerListProps {
  org: string;
  /** May the person add and change workers (`hr.worker.edit`)? */
  canEdit?: boolean;
  navigate?: (href: string) => void;
}

function isTyping(target: EventTarget | null): boolean {
  const node = target as HTMLElement | null;
  if (!node) return false;
  const tag = node.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || node.isContentEditable;
}

export function WorkerList({
  org,
  canEdit = true,
  navigate = (href) => window.location.assign(href),
}: Readonly<WorkerListProps>) {
  const fm = useFormatMessage();
  const labels = useLabels();
  const [badges, setBadges] = useState<Record<string, Badge> | null>(null);
  const [badgeCounts, setBadgeCounts] = useState<Record<BadgeState, number> | null>(null);
  const [classification, setClassification] = useState<BadgeState | "">("");
  const columns = useWorkerColumns(badges, org);
  const columnIds = useMemo(() => columns.map((c) => c.id), [columns]);
  const rootRef = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<WorkerListState>({
    view: { ...EMPTY_VIEW, hiddenColumns: ["email"] },
    statuses: [],
    type: "employee",
    province: null,
    archived: false,
  });
  const [rows, setRows] = useState<WorkerRow[]>([]);
  const [page, setPage] = useState<WorkerPage | null>(null);
  const [offset, setOffset] = useState(0);
  const [status, setStatus] = useState<DataGridStatus>("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [views, setViews] = useState<ListView[]>([]);
  const [activeView, setActiveView] = useState<string | null>(null);
  const { view, statuses, type, province, archived } = state;
  const search = view.search.trim();
  const ordering = orderingParam(view);
  const query = useMemo(
    () => ({ q: search, statuses, type, province, archived, ordering }),
    [search, statuses, type, province, archived, ordering],
  );

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    const timer = setTimeout(
      () => {
        void workersApi
          .list(org, { ...query, limit: PAGE_SIZE, offset })
          .then((result) => {
            if (cancelled) return;
            const decision = result.status === 402 ? decisionFromError(result.body) : null;
            if (decision) {
              setGated(decision);
              setStatus("ready");
            } else if (result.status === 200 && Array.isArray(result.body?.results)) {
              setGated(null);
              const got = result.body.results.map((r) => ({ ...r, url: workerUrl(org, r.id) }));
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
  }, [org, query, search, offset, attempt]);

  // Classification badges (N-11-T10): absent without access (403 / 402) — no column, no filter.
  useEffect(() => {
    let cancelled = false;
    void classificationApi
      .badges(org)
      .then((result) => {
        const body = result.body;
        if (cancelled || result.status !== 200 || !Array.isArray(body?.results) || !body.counts)
          return;
        setBadges(Object.fromEntries(body.results.map((b) => [b.worker, b])));
        setBadgeCounts(body.counts);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [org, attempt]);
  const shown = useMemo(
    () =>
      classification && badges
        ? rows.filter((row) => badges[row.id]?.state === classification)
        : rows,
    [rows, badges, classification],
  );

  const change = useCallback((next: Partial<WorkerListState>) => {
    setState((current) => ({ ...current, ...next }));
    setOffset(0);
  }, []);

  const applyView = useCallback(
    (saved: ListView) => {
      setState(workerViewState(saved, columnIds));
      setOffset(0);
      setActiveView(saved.id);
    },
    [columnIds],
  );

  useEffect(() => {
    let cancelled = false;
    void workerViewsApi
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
    const onKey = (event: KeyboardEvent) => {
      if (event.ctrlKey || event.metaKey || event.altKey || isTyping(event.target)) return;
      if (event.key === "/") {
        const box = rootRef.current?.querySelector<HTMLInputElement>('input[type="search"]');
        if (box) {
          event.preventDefault();
          box.focus();
        }
      } else if ((event.key === "n" || event.key === "N") && canEdit) {
        event.preventDefault();
        navigate(newWorkerUrl(org));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [org, canEdit, navigate]);

  const active = views.find((v) => v.id === activeView) ?? null;
  const modified =
    active !== null &&
    JSON.stringify(workerViewFields(workerViewState(active, columnIds), columnIds)) !==
      JSON.stringify(workerViewFields(state, columnIds));
  const saveView = async (name: string): Promise<string | null> => {
    const result = await workerViewsApi.create(org, {
      name,
      ...workerViewFields(state, columnIds),
    });
    if (result.status !== 201) return fm(wlm.viewNotSaved);
    setViews((all) => [...all, result.body]);
    setActiveView(result.body.id);
    return null;
  };
  const updateView = async () => {
    if (!active) return;
    const result = await workerViewsApi.update(org, active.id, workerViewFields(state, columnIds));
    if (result.status === 200)
      setViews((all) => all.map((v) => (v.id === active.id ? result.body : v)));
  };
  const deleteView = async (saved: ListView) => {
    const result = await workerViewsApi.remove(org, saved.id);
    if (result.status === 204 || result.status === 200) {
      setViews((all) => all.filter((v) => v.id !== saved.id));
      setActiveView(null);
    }
  };

  const counts = page?.counts;
  const toggleStatus = (value: WorkerStatus) =>
    change({
      statuses: statuses.includes(value)
        ? statuses.filter((s) => s !== value)
        : [...statuses, value],
    });
  const chip = (pressed: boolean) =>
    `min-h-11 rounded-full border px-3 py-1 text-sm ${
      pressed
        ? "border-border-strong bg-surface-muted font-semibold text-fg"
        : "border-border text-fg-muted"
    }`;
  const isFiltered =
    search !== "" || statuses.length > 0 || province !== null || archived || classification !== "";
  const exported = exportColumns(visibleColumns(view, columnIds));
  const tabs: { key: WorkerType | null; count: number }[] = [
    { key: "employee", count: counts?.employee ?? 0 },
    { key: "contractor", count: counts?.contractor ?? 0 },
    { key: null, count: (counts?.employee ?? 0) + (counts?.contractor ?? 0) },
  ];

  return (
    <div ref={rootRef} className="flex flex-col gap-5" data-workers-page="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="page-title">{fm(wlm.title)}</h1>
        <div className="flex flex-wrap items-center gap-2">
          {canEdit ? (
            <Link
              href={`/o/${org}/people/employees/import`}
              className="rounded-md px-3 py-2 text-sm text-fg-link underline"
            >
              {fm(wlm.importLink)}
            </Link>
          ) : null}
          <a
            href={workersApi.exportUrl(org, query, exported, "csv")}
            className="n9-press rounded-[0.8125rem] border border-border px-3 py-2 text-sm text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
            data-export="csv"
          >
            {fm(wlm.exportCsv)}
          </a>
          <a
            href={workersApi.exportUrl(org, query, exported, "xlsx")}
            className="n9-press rounded-[0.8125rem] border border-border px-3 py-2 text-sm text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
            data-export="xlsx"
          >
            {fm(wlm.exportXlsx)}
          </a>
          {canEdit ? (
            <Link
              href={newWorkerUrl(org)}
              className="n9-press inline-flex min-h-touch-target items-center rounded-[0.8125rem] bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
              aria-keyshortcuts="N"
              data-add-worker=""
            >
              {fm(wlm.add)}
            </Link>
          ) : null}
        </div>
      </div>
      <p className="text-xs text-fg-muted">{fm(wlm.exportNote)}</p>
      {!canEdit ? <p className="text-sm text-fg-muted">{fm(wlm.readOnly)}</p> : null}
      {gated ? (
        <GatedPanel decision={gated} />
      ) : (
        <div className="flex min-w-0 flex-col gap-3">
          <div
            role="tablist"
            aria-label={fm(wlm.tabs)}
            className="flex gap-4 border-b border-border"
          >
            {tabs.map((tab) => (
              <button
                key={tab.key ?? "all"}
                type="button"
                role="tab"
                aria-selected={type === tab.key}
                className={`min-h-11 px-1 text-sm ${
                  type === tab.key ? "border-b-2 border-fg font-semibold text-fg" : "text-fg-muted"
                }`}
                onClick={() => change({ type: tab.key })}
                data-type-tab={tab.key ?? "all"}
              >
                {fm(wlm.tab, { tab: tab.key ?? "all", count: tab.count })}
              </button>
            ))}
          </div>
          <SavedViewChips
            views={views}
            activeId={activeView}
            modified={modified}
            onApply={applyView}
            onSave={saveView}
            onUpdate={() => void updateView()}
            onDelete={(saved) => void deleteView(saved)}
          />
          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label={fm(wlm.statuses)} className="flex flex-wrap gap-1">
              <button
                type="button"
                aria-pressed={statuses.length === 0}
                className={chip(statuses.length === 0)}
                onClick={() => change({ statuses: [] })}
                data-status-chip="all"
              >
                {fm(wlm.allStatuses)}
              </button>
              {WORKER_STATUSES.map((value) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={statuses.includes(value)}
                  className={chip(statuses.includes(value))}
                  onClick={() => toggleStatus(value)}
                  data-status-chip={value}
                >
                  {fm(pm.status, { status: value })}
                </button>
              ))}
            </div>
            <label className="flex items-center gap-2 text-sm text-fg">
              {fm(wlm.provinceFilter)}
              <select
                className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm"
                value={province ?? ""}
                onChange={(event) =>
                  change({ province: (event.target.value || null) as Province | null })
                }
                data-province-filter=""
              >
                <option value="">{fm(wlm.anyProvince)}</option>
                {PROVINCES.map((code) => (
                  <option key={code} value={code}>
                    {fm(pm.province, { code })}
                  </option>
                ))}
              </select>
            </label>
            {badges && badgeCounts ? (
              <label className="flex items-center gap-2 text-sm text-fg">
                {fm(cbm.column)}
                <select
                  className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm"
                  value={classification}
                  onChange={(event) => setClassification(event.target.value as BadgeState | "")}
                  data-classification-filter=""
                >
                  <option value="">{fm(cbm.any)}</option>
                  {BADGE_STATES.map((value) => (
                    <option key={value} value={value}>
                      {fm(cbm.filterOption, { state: value, count: badgeCounts[value] ?? 0 })}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
            <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
              <input
                type="checkbox"
                checked={archived}
                onChange={(event) => change({ archived: event.target.checked })}
              />
              {fm(wlm.showArchived)}
            </label>
          </div>
          <DataGrid
            manual
            data={shown}
            totalCount={classification ? shown.length : page?.count}
            columns={columns}
            getRowId={(row) => row.id}
            getRowLabel={(row) => `${row.display_name} ${row.employee_number}`}
            labels={labels}
            status={status === "ready" && !page ? "loading" : status}
            view={view}
            onViewChange={(next) => change({ view: next })}
            isFiltered={isFiltered}
            searchPlaceholder={fm(wlm.search)}
            onRowOpen={(row) => navigate(workerUrl(org, row.id))}
            letterKeys
            emptyState={
              <EmptyState
                title={fm(wlm.emptyTitle)}
                body={fm(wlm.emptyBody)}
                actions={
                  canEdit
                    ? [
                        <Link
                          key="add"
                          href={newWorkerUrl(org)}
                          className="font-semibold text-fg underline"
                        >
                          {fm(wlm.addFirst)}
                        </Link>,
                        <Link
                          key="import"
                          href={`/o/${org}/people/employees/import`}
                          className="text-fg underline"
                        >
                          {fm(wlm.importLink)}
                        </Link>,
                      ]
                    : undefined
                }
                compact
              />
            }
            noResultsState={<EmptyState title={fm(wlm.noResults)} compact />}
            errorState={
              <ErrorState
                title={fm(wlm.failed)}
                retryLabel={fm(wlm.retry)}
                onRetry={() => setAttempt((n) => n + 1)}
              />
            }
          />
          {page?.next_offset !== null && page?.next_offset !== undefined ? (
            <div className="flex justify-center">
              <Button size="sm" onClick={() => setOffset(page.next_offset ?? 0)}>
                {fm(wlm.more)}
              </Button>
            </div>
          ) : null}
          <p className="text-xs text-fg-muted">{fm(wlm.keyboardHint)}</p>
        </div>
      )}
    </div>
  );
}
