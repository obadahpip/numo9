"use client";

/**
 * Invoices list (D-06-T10, D-09-T08), `/o/:org/sales/invoices`: tabs All, Draft, Awaiting
 * approval, Awaiting payment, **Overdue**, Paid, **Credit notes** and Void, each with the server's
 * count — the same numbers as the sales overview tiles (one query source, `SalesListQuery`), from
 * the same request as the rows. Server-side search, sorting and pages of 50 (10,000-invoice lists,
 * D-09-T11); the number cell carries the current revision's number and the **Revised** badge;
 * "Show voided" adds voided invoices to All. `?tab=` opens a tab directly (the overview tiles and
 * the aging bar link here).
 *
 * The Credit notes tab lists the credit notes from the same endpoint; a package without credit
 * notes keeps the tab and shows the locked panel inside it from the API's 402 — never hidden,
 * never a redirect (gap-14).
 */
import {
  Button,
  Checkbox,
  DataGrid,
  EMPTY_VIEW,
  EmptyState,
  ErrorState,
  Input,
  Skeleton,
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
import { useEffect, useId, useMemo, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { lm } from "@/contacts/listMessages";
import { useFormatMessage } from "@/i18n";
import { orgModuleUrl } from "@/routing/routes";

import type { CreditNoteRow } from "../credit-notes/api";
import { creditNoteUrl } from "../credit-notes/api";
import { rem } from "../reminders/messages";
import { CreditNoteTable } from "../credit-notes/CreditNoteList";
import {
  INVOICE_TABS,
  invoicesApi,
  type InvoiceListPage,
  type InvoiceListRow,
  type InvoiceStatus,
  type InvoiceTab,
} from "./api";
import { ilm } from "./listMessages";
import { statusLabels } from "./messages";
import { RevisedBadge } from "./revisions/RevisedBadge";

export { isInvoiceTab, type InvoiceTab } from "./api";

export const SEARCH_DEBOUNCE_MS = 300;

/** Default view of the grid: the reference column starts hidden (column chooser). */
export const INVOICE_VIEW: GridViewState = { ...EMPTY_VIEW, hiddenColumns: ["reference"] };

const BADGE: Record<InvoiceStatus, StatusKey> = {
  draft: "draft",
  awaiting_approval: "awaiting_approval",
  approved: "approved",
  sent: "sent",
  partially_paid: "partially_paid",
  paid: "paid",
  void: "voided",
};

/** The grid's sort (one column) as the API's `sort` parameter: `-amount_due`. */
export function sortParam(view: GridViewState): string {
  return view.sorting.map(({ id, desc }) => (desc ? `-${id}` : id)).join(",");
}

function useLabels(): DataGridLabels {
  const fm = useFormatMessage();
  return {
    grid: fm(ilm.caption),
    search: fm(ilm.search),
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
    resultCount: (shown, total) => fm(ilm.results, { shown, total }),
    loading: fm(ilm.loading),
  };
}

export function useInvoiceColumns(): DataGridColumn<InvoiceListRow>[] {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  return useMemo<DataGridColumn<InvoiceListRow>[]>(
    () => [
      {
        id: "number",
        header: fm(ilm.number),
        accessor: (row) => row.number_display || row.number,
        hideable: false,
        sortable: true,
        cell: (row) => (
          <span className="inline-flex items-center gap-2" data-invoice-row={row.id}>
            <Link
              href={row.url}
              className="font-semibold text-fg underline"
              onClick={(event) => event.stopPropagation()}
            >
              {row.number_display || row.number || fm(ilm.draft)}
            </Link>
            {/* D-03b-T20: the number the invoice is known by, and the Revised badge */}
            <RevisedBadge revision={row.revision} />
          </span>
        ),
        width: 190,
      },
      {
        id: "customer",
        header: fm(ilm.customer),
        accessor: (row) => row.customer.name,
        sortable: true,
      },
      {
        id: "reference",
        header: fm(ilm.reference),
        accessor: (row) => row.reference,
        sortable: true,
      },
      {
        id: "date",
        header: fm(ilm.date),
        accessor: (row) => row.date,
        cell: (row) => formatDate(row.date, { locale }),
        sortable: true,
        width: 130,
      },
      {
        id: "due_date",
        header: fm(ilm.dueDate),
        accessor: (row) => row.due_date,
        cell: (row) => (
          <span className={row.overdue ? "font-semibold text-fg-danger" : undefined}>
            {row.due_date ? formatDate(row.due_date, { locale }) : ""}
          </span>
        ),
        sortable: true,
        width: 130,
      },
      {
        id: "total",
        header: fm(ilm.total),
        accessor: (row) => row.total,
        cell: (row) => formatMoney(row.total, { locale }),
        align: "end",
        sortable: true,
        width: 130,
      },
      {
        id: "amount_due",
        header: fm(ilm.due),
        accessor: (row) => row.amount_due,
        cell: (row) => formatMoney(row.amount_due, { locale }),
        align: "end",
        sortable: true,
        width: 130,
      },
      {
        id: "status",
        header: fm(ilm.status),
        accessor: (row) => row.status_label,
        cell: (row) =>
          row.overdue ? (
            <StatusBadge status="overdue" label={fm(ilm.overdueBadge)} />
          ) : (
            <StatusBadge status={BADGE[row.status]} label={fm(statusLabels[row.status])} />
          ),
        sortable: true,
        width: 170,
      },
    ],
    [fm, locale],
  );
}

export interface InvoiceListProps {
  org: string;
  initialTab?: InvoiceTab;
}

export function InvoiceList({ org, initialTab = "all" }: Readonly<InvoiceListProps>) {
  const fm = useFormatMessage();
  const ids = useId();
  const labels = useLabels();
  const columns = useInvoiceColumns();
  const [tab, setTab] = useState<InvoiceTab>(initialTab);
  const [view, setView] = useState<GridViewState>(INVOICE_VIEW);
  const [showVoided, setShowVoided] = useState(false);
  const [page, setPage] = useState(1);
  const [list, setList] = useState<InvoiceListPage | null>(null);
  const [status, setStatus] = useState<DataGridStatus>("loading");
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [attempt, setAttempt] = useState(0);
  const search = view.search.trim();
  const sort = sortParam(view);

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    const timer = setTimeout(
      () => {
        void invoicesApi
          .listTab(org, { tab, q: search, sort, page, showVoided })
          .then((result) => {
            if (cancelled) return;
            const decision = result.status === 402 ? decisionFromError(result.body) : null;
            if (decision) {
              setGated(decision);
              setStatus("ready");
            } else if (result.status === 200 && Array.isArray(result.body?.results)) {
              setGated(null);
              setList(result.body);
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
  }, [org, tab, search, sort, page, showVoided, attempt]);

  const tabs = new Map((list?.tabs ?? []).map((t) => [t.key, t]));
  const creditNotesLocked = tabs.get("credit_notes")?.gated === true;
  // rows of another tab never show here
  const showing = list && (list.tab ?? tab) === tab ? list : null;
  const rows = showing && tab !== "credit_notes" ? (showing.results as InvoiceListRow[]) : [];
  const pages = showing?.pages ?? 1;

  const chooseTab = (value: InvoiceTab) => {
    setTab(value);
    setPage(1);
    setGated(null);
    const url = new URL(window.location.href);
    if (value === "all") url.searchParams.delete("tab");
    else url.searchParams.set("tab", value);
    window.history.replaceState(null, "", url.toString());
  };

  const retry = () => setAttempt((n) => n + 1);
  const errorState = (
    <ErrorState title={fm(ilm.failed)} retryLabel={fm(ilm.retry)} onRetry={retry} />
  );

  let body;
  if (tab === "credit_notes") {
    body = gated ? (
      <GatedPanel decision={gated} />
    ) : status === "error" ? (
      errorState
    ) : !showing ? (
      <Skeleton className="h-48" />
    ) : (
      <CreditNoteTable rows={showing.results as CreditNoteRow[]} />
    );
    body = (
      <>
        <label className="flex max-w-80 items-center gap-2 text-sm text-fg">
          <span className="sr-only">{fm(ilm.search)}</span>
          <Input
            type="search"
            value={view.search}
            placeholder={fm(ilm.search)}
            onChange={(event) => setView({ ...view, search: event.target.value })}
          />
        </label>
        {body}
      </>
    );
  } else {
    body = (
      <DataGrid
        manual
        data={rows}
        totalCount={showing?.count}
        columns={columns}
        getRowId={(row) => row.id}
        getRowLabel={(row) => row.number_display || row.number || row.customer.name}
        labels={labels}
        status={status === "ready" && !showing ? "loading" : status}
        view={view}
        onViewChange={(next) => {
          if (next.search !== view.search || sortParam(next) !== sort) setPage(1);
          setView(next);
        }}
        isFiltered={search !== ""}
        searchPlaceholder={fm(ilm.search)}
        onRowOpen={(row) => window.location.assign(row.url)}
        toolbar={
          tab === "all" ? (
            <span className="inline-flex min-h-touch-target items-center text-sm">
              <Checkbox
                label={fm(ilm.showVoided)}
                checked={showVoided}
                onCheckedChange={(checked) => {
                  setShowVoided(checked === true);
                  setPage(1);
                }}
                data-show-voided=""
              />
            </span>
          ) : null
        }
        emptyState={<EmptyState title={fm(ilm.emptyTitle)} body={fm(ilm.emptyBody)} compact />}
        noResultsState={<EmptyState title={fm(ilm.noResults)} compact />}
        errorState={errorState}
      />
    );
  }

  return (
    <div className="flex flex-col gap-5" data-invoices-page="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold text-fg">{fm(ilm.title)}</h1>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href={orgModuleUrl(org, "sales")}
            className="inline-flex min-h-touch-target items-center px-2 text-sm font-semibold text-fg underline"
          >
            {fm(ilm.overviewLink)}
          </Link>
          {/* D-07: the reminder schedule and bulk statements */}
          <Link
            href={`/o/${org}/sales/reminders`}
            className="rounded-md px-3 py-2 text-sm text-fg-link underline"
          >
            {fm(rem.invoiceTitle)}
          </Link>
          <Link
            href={`/o/${org}/sales/statement-runs`}
            className="rounded-md px-3 py-2 text-sm text-fg-link underline"
          >
            {fm(rem.statementsLink)}
          </Link>
          <Link
            href={creditNoteUrl(org, "new")}
            className="rounded-md border border-border px-3 py-2 text-sm font-semibold text-fg"
          >
            {fm(ilm.addCreditNote)}
          </Link>
          <Link
            href={`/o/${org}/sales/invoices/new`}
            className="rounded-md border border-border px-3 py-2 text-sm font-semibold text-fg"
          >
            {fm(ilm.addInvoice)}
          </Link>
        </div>
      </div>
      <div role="tablist" aria-label={fm(ilm.tabs)} className="flex flex-wrap gap-1">
        {INVOICE_TABS.map((name) => (
          <button
            key={name}
            type="button"
            role="tab"
            id={`${ids}-tab-${name}`}
            aria-selected={tab === name}
            aria-controls={`${ids}-panel`}
            data-tab={name}
            onClick={() => chooseTab(name)}
            className={`rounded-md px-3 py-1.5 text-sm ${
              tab === name ? "bg-surface-muted font-semibold text-fg" : "text-fg-muted"
            } ${name === "overdue" && (tabs.get(name)?.count ?? 0) > 0 ? "text-fg-danger" : ""}`}
          >
            {name === "credit_notes" && creditNotesLocked
              ? fm(ilm.tabGated)
              : fm(ilm.tab, { tab: name, count: tabs.get(name)?.count ?? 0 })}
          </button>
        ))}
      </div>
      <div
        role="tabpanel"
        id={`${ids}-panel`}
        aria-labelledby={`${ids}-tab-${tab}`}
        className="flex flex-col gap-3"
      >
        {body}
        {tab !== "credit_notes" && pages > 1 ? (
          <nav
            className="flex items-center justify-end gap-2"
            aria-label={fm(ilm.pageOf, { page, pages })}
          >
            <Button size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              {fm(ilm.previous)}
            </Button>
            <span className="text-sm text-fg-muted">{fm(ilm.pageOf, { page, pages })}</span>
            <Button size="sm" disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>
              {fm(ilm.next)}
            </Button>
          </nav>
        ) : null}
      </div>
    </div>
  );
}
