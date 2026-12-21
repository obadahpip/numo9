"use client";

/**
 * Loans list (FN-01-T13), `/o/:org/finance/loans`: every financing arrangement in a server-side
 * `DataGrid` — the loan (name and reference), lender or borrower, type, rate, balance (right
 * aligned, in the loan's currency), next payment and a status chip (text, never colour alone).
 * Status chips with counts, a type and a direction filter, "Show archived", search on lender,
 * reference and type, sort, pages of 50 with "Show more", saved views (`finance.loans`: search,
 * statuses, type, direction, archived, columns, sort, density — the default view opens first).
 *
 * States: loading skeleton, the teaching empty state with the card's copy ("Record a car,
 * equipment or shareholder loan…") and its two actions, no results, error with retry, and the
 * locked panel on a 402 (the Finance product isn't in the package — never hidden, never a
 * redirect, gap-14). Read-only people get the list without Add.
 *
 * Keyboard: `/` focuses the search, `N` adds a loan, J / K move, Enter opens; `Alt+Shift+L`
 * (quick-create, FN-01-T15) works anywhere in the app.
 */
import {
  Button,
  DataGrid,
  EMPTY_VIEW,
  EmptyState,
  ErrorState,
  formatDate,
  formatMoney,
  Badge,
  StatusBadge,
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
  LOAN_STATUSES,
  LOAN_TYPES,
  loanUrl,
  loansApi,
  type LoanDirection,
  type LoanListPage,
  type LoanRow,
  type LoanStatus,
  type LoanType,
} from "./api";
import { llm } from "./listMessages";
import { loanLabels } from "./messages";
import { loanViewFields, loanViewState, loanViewsApi, type LoanListState } from "./savedViews";

export const PAGE_SIZE = 50;
export const SEARCH_DEBOUNCE_MS = 300;
const SORTABLE = ["reference", "nominal_annual_rate", "created_at"];

export const LOAN_VIEW: GridViewState = { ...EMPTY_VIEW };

export function orderingParam(view: GridViewState): string {
  const [first] = view.sorting;
  if (!first || !SORTABLE.includes(first.id)) return "-created_at";
  return first.desc ? `-${first.id}` : first.id;
}

/** The new-loan URL; `existing` opens the editor in existing-loan mode. */
export function newLoanUrl(org: string, existing = false): string {
  return `/o/${org}/finance/loans/new${existing ? "?existing=1" : ""}`;
}

function useLabels(): DataGridLabels {
  const fm = useFormatMessage();
  return {
    grid: fm(llm.caption),
    search: fm(llm.search),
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
    resultCount: (shown, total) => fm(llm.results, { shown, total }),
    loading: fm(llm.loading),
  };
}

export function LoanStatusChip({ status }: { status: LoanStatus }) {
  const fm = useFormatMessage();
  return <StatusBadge status={status} label={fm(loanLabels.status, { status })} />;
}

/** A row with its page URL (the grid opens it). */
export type Row = LoanRow & { url?: string };

export function useLoanColumns(): DataGridColumn<Row>[] {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  return useMemo<DataGridColumn<Row>[]>(
    () => [
      {
        id: "reference",
        header: fm(llm.loan),
        accessor: (row) => row.label,
        hideable: false,
        sortable: true,
        cell: (row) => (
          <span className="flex flex-col" data-loan-row={row.id}>
            <span className="inline-flex items-center gap-2">
              <Link
                href={row.url ?? ""}
                className="font-semibold text-fg underline"
                onClick={(event) => event.stopPropagation()}
              >
                {row.label}
              </Link>
              {row.direction === "lent" ? <Badge tone="info">{fm(llm.lentBadge)}</Badge> : null}
              {row.archived ? <Badge tone="neutral">{fm(llm.archivedBadge)}</Badge> : null}
            </span>
            {row.reference ? <span className="text-xs text-fg-muted">{row.reference}</span> : null}
          </span>
        ),
      },
      {
        id: "contact",
        header: fm(llm.contact),
        accessor: (row) => row.contact?.name ?? "",
        width: 200,
      },
      {
        id: "type",
        header: fm(llm.type),
        accessor: (row) => fm(loanLabels.type, { type: row.type }),
        width: 160,
      },
      {
        id: "nominal_annual_rate",
        header: fm(llm.rate),
        accessor: (row) => row.nominal_annual_rate,
        cell: (row) => fm(loanLabels.rate, { rate: Number(row.nominal_annual_rate).toString() }),
        align: "end",
        sortable: true,
        width: 100,
      },
      {
        id: "balance",
        header: fm(llm.balance),
        accessor: (row) => row.balance,
        cell: (row) => (
          <span className="tabular-nums" data-balance="">
            {formatMoney(row.balance, { locale, currency: row.currency })}
          </span>
        ),
        align: "end",
        width: 150,
      },
      {
        id: "next_payment",
        header: fm(llm.nextPayment),
        accessor: (row) => row.next_payment_date,
        cell: (row) =>
          row.next_payment_date ? (
            formatDate(row.next_payment_date, { locale })
          ) : (
            <span className="text-fg-muted">{fm(llm.noNextPayment)}</span>
          ),
        width: 150,
      },
      {
        id: "status",
        header: fm(llm.status),
        accessor: (row) => row.status,
        cell: (row) => <LoanStatusChip status={row.status} />,
        width: 130,
      },
    ],
    [fm, locale],
  );
}

export interface LoanListProps {
  org: string;
  /** May the person add and edit loans (`finance.loans.manage`)? */
  canManage?: boolean;
  navigate?: (href: string) => void;
}

function isTyping(target: EventTarget | null): boolean {
  const node = target as HTMLElement | null;
  if (!node) return false;
  const tag = node.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || node.isContentEditable;
}

export function LoanList({
  org,
  canManage = true,
  navigate = (href) => window.location.assign(href),
}: Readonly<LoanListProps>) {
  const fm = useFormatMessage();
  const labels = useLabels();
  const columns = useLoanColumns();
  const columnIds = useMemo(() => columns.map((c) => c.id), [columns]);
  const rootRef = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<LoanListState>({
    view: LOAN_VIEW,
    statuses: [],
    type: null,
    direction: null,
    archived: false,
  });
  const [rows, setRows] = useState<Row[]>([]);
  const [page, setPage] = useState<LoanListPage | null>(null);
  const [offset, setOffset] = useState(0);
  const [status, setStatus] = useState<DataGridStatus>("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [views, setViews] = useState<ListView[]>([]);
  const [activeView, setActiveView] = useState<string | null>(null);
  const { view, statuses, type, direction, archived } = state;
  const search = view.search.trim();
  const ordering = orderingParam(view);

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    const timer = setTimeout(
      () => {
        void loansApi
          .list(org, {
            q: search,
            statuses,
            types: type ? [type] : [],
            direction,
            archived: archived ? "all" : "false",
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
              const got = result.body.results.map((r) => ({ ...r, url: loanUrl(org, r.id) }));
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
  }, [org, search, statuses, type, direction, archived, ordering, offset, attempt]);

  const change = useCallback((next: Partial<LoanListState>) => {
    setState((current) => ({ ...current, ...next }));
    setOffset(0);
  }, []);

  const applyView = useCallback(
    (saved: ListView) => {
      setState(loanViewState(saved, columnIds));
      setOffset(0);
      setActiveView(saved.id);
    },
    [columnIds],
  );

  useEffect(() => {
    let cancelled = false;
    void loanViewsApi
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

  // `/` searches and `N` adds a loan, anywhere on the page but in a field.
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
        navigate(newLoanUrl(org));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [org, canManage, navigate]);

  const active = views.find((v) => v.id === activeView) ?? null;
  const modified =
    active !== null &&
    JSON.stringify(loanViewFields(loanViewState(active, columnIds), columnIds)) !==
      JSON.stringify(loanViewFields(state, columnIds));
  const saveView = async (name: string): Promise<string | null> => {
    const result = await loanViewsApi.create(org, { name, ...loanViewFields(state, columnIds) });
    if (result.status !== 201) return fm(llm.viewNotSaved);
    setViews((all) => [...all, result.body]);
    setActiveView(result.body.id);
    return null;
  };
  const updateView = async () => {
    if (!active) return;
    const result = await loanViewsApi.update(org, active.id, loanViewFields(state, columnIds));
    if (result.status === 200)
      setViews((all) => all.map((v) => (v.id === active.id ? result.body : v)));
  };
  const deleteView = async (saved: ListView) => {
    const result = await loanViewsApi.remove(org, saved.id);
    if (result.status === 204 || result.status === 200) {
      setViews((all) => all.filter((v) => v.id !== saved.id));
      setActiveView(null);
    }
  };

  const counts = page?.status_counts;
  const allCount = counts ? LOAN_STATUSES.reduce((sum, s) => sum + (counts[s] ?? 0), 0) : 0;
  const toggleStatus = (value: LoanStatus) =>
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
  const filtered =
    search !== "" || statuses.length > 0 || type !== null || direction !== null || archived;

  return (
    <div ref={rootRef} className="flex flex-col gap-5" data-loans-page="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(llm.title)}</h1>
        {canManage ? (
          <div className="flex flex-wrap items-center gap-2">
            <Link
              href={newLoanUrl(org, true)}
              className="rounded-md px-3 py-2 text-sm text-fg-link underline"
            >
              {fm(llm.addExisting)}
            </Link>
            <Link
              href={newLoanUrl(org)}
              className="inline-flex min-h-touch-target items-center justify-center gap-2 rounded-md border px-4 text-sm font-semibold whitespace-nowrap transition-colors lg:pointer-fine:min-h-control-md border-transparent bg-surface-accent text-fg-on-accent hover:bg-surface-accent-hover"
              aria-keyshortcuts="N Alt+Shift+L"
              data-add-loan=""
            >
              {fm(llm.addLoan)}
            </Link>
          </div>
        ) : null}
      </div>
      {!canManage ? <p className="text-sm text-fg-muted">{fm(llm.readOnly)}</p> : null}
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
        <div className="flex min-w-0 flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label={fm(llm.statuses)} className="flex flex-wrap gap-1">
              <button
                type="button"
                aria-pressed={statuses.length === 0}
                className={chip(statuses.length === 0)}
                onClick={() => change({ statuses: [] })}
                data-status-chip="all"
              >
                {fm(llm.statusChip, { status: "all", count: allCount })}
              </button>
              {LOAN_STATUSES.map((value) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={statuses.includes(value)}
                  className={chip(statuses.includes(value))}
                  onClick={() => toggleStatus(value)}
                  data-status-chip={value}
                >
                  {fm(llm.statusChip, { status: value, count: counts?.[value] ?? 0 })}
                </button>
              ))}
            </div>
            <label className="flex items-center gap-2 text-sm text-fg">
              {fm(llm.typeFilter)}
              <select
                className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm"
                value={type ?? ""}
                onChange={(event) =>
                  change({ type: (event.target.value || null) as LoanType | null })
                }
                data-type-filter=""
              >
                <option value="">{fm(llm.anyType)}</option>
                {LOAN_TYPES.map((value) => (
                  <option key={value} value={value}>
                    {fm(loanLabels.type, { type: value })}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex items-center gap-2 text-sm text-fg">
              {fm(llm.directionFilter)}
              <select
                className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm"
                value={direction ?? ""}
                onChange={(event) =>
                  change({ direction: (event.target.value || null) as LoanDirection | null })
                }
              >
                <option value="">{fm(llm.anyDirection)}</option>
                {(["borrowed", "lent"] as const).map((value) => (
                  <option key={value} value={value}>
                    {fm(loanLabels.direction, { direction: value })}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex min-h-11 items-center gap-2 text-sm text-fg">
              <input
                type="checkbox"
                checked={archived}
                onChange={(event) => change({ archived: event.target.checked })}
              />
              {fm(llm.showArchived)}
            </label>
          </div>
          <DataGrid
            manual
            data={rows}
            totalCount={page?.count}
            columns={columns}
            getRowId={(row) => row.id}
            getRowLabel={(row) => `${row.label} ${row.reference}`}
            labels={labels}
            status={status === "ready" && !page ? "loading" : status}
            view={view}
            onViewChange={(next) => change({ view: next })}
            isFiltered={filtered}
            searchPlaceholder={fm(llm.search)}
            onRowOpen={(row) => navigate(loanUrl(org, row.id))}
            letterKeys
            emptyState={
              <EmptyState
                title={fm(llm.emptyTitle)}
                body={fm(llm.emptyBody)}
                actions={
                  canManage
                    ? [
                        <Link
                          key="add"
                          href={newLoanUrl(org)}
                          className="font-semibold text-fg underline"
                        >
                          {fm(llm.addLoan)}
                        </Link>,
                        <Link
                          key="existing"
                          href={newLoanUrl(org, true)}
                          className="text-fg underline"
                        >
                          {fm(llm.addExisting)}
                        </Link>,
                      ]
                    : undefined
                }
                compact
              />
            }
            noResultsState={<EmptyState title={fm(llm.noResults)} compact />}
            errorState={
              <ErrorState
                title={fm(llm.failed)}
                retryLabel={fm(llm.retry)}
                onRetry={() => setAttempt((n) => n + 1)}
              />
            }
          />
          {page?.next_offset !== null && page?.next_offset !== undefined ? (
            <div className="flex justify-center">
              <Button size="sm" onClick={() => setOffset(page.next_offset ?? 0)}>
                {fm(llm.more)}
              </Button>
            </div>
          ) : null}
          <p className="text-xs text-fg-muted">{fm(llm.keyboardHint)}</p>
        </div>
      )}
    </div>
  );
}
