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
 * Z-03: what is owed by age stands in the page's colour band; a row opens in place into its lines,
 * totals, history and actions (`InvoiceDetails`), and the number still links to the invoice's page.
 *
 * D-09-T09: the column chooser (the grid's), saved view chips (tab, search, Show voided, columns,
 * sort, density — the person's default view opens first), row selection with the bulk bar
 * (approve, send, send statements, export, print — a background job with a result per row) and
 * list keys: J / K move, X selects, Shift+X selects a range.
 *
 * The Credit notes tab lists the credit notes from the same endpoint; a package without credit
 * notes keeps the tab and shows the locked panel inside it from the API's 402 — never hidden,
 * never a redirect (gap-14).
 */
import { Can } from "@/org/Can";
import {
  Button,
  Checkbox,
  ListPage,
  PageHeader,
  DataGrid,
  EMPTY_VIEW,
  EmptyState,
  ErrorState,
  Input,
  Skeleton,
  StatusBadge,
  TabStrip,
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
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { lm } from "@/contacts/listMessages";
import { useFormatMessage } from "@/i18n";
import { OwedByAge } from "@/overview/OwedByAge";
import { orgModuleUrl } from "@/routing/routes";

import type { CreditNoteRow } from "../credit-notes/api";
import { creditNoteUrl } from "../credit-notes/api";
import { rem } from "../reminders/messages";
import { CreditNoteTable } from "../credit-notes/CreditNoteList";
import { salesOverviewApi } from "../overview/api";
import { AGING_LABEL, som } from "../overview/messages";
import {
  INVOICE_TABS,
  invoicesApi,
  type InvoiceListPage,
  type InvoiceListRow,
  type InvoiceStatus,
  type InvoiceTab,
} from "./api";
import { BulkButtons, BulkProgress, useBulkJob } from "./BulkActions";
import { InvoiceDetails } from "./InvoiceDetails";
import { ilm } from "./listMessages";
import { statusLabels } from "./messages";
import { RevisedBadge } from "./revisions/RevisedBadge";
import { SavedViewChips } from "./SavedViewChips";
import { listViewsApi, stateOf, viewFields, type ListView } from "./savedViews";

export type { InvoiceTab } from "./api";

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
    openRow: (row) => fm(lm.openRow, { row }),
    closeRow: (row) => fm(lm.closeRow, { row }),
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
        grows: true,
        cell: (row) => (
          <span className="inline-flex items-center gap-2" data-invoice-row={row.id}>
            <Link
              href={row.url}
              className="figure text-base hover:underline"
              onClick={(event) => event.stopPropagation()}
            >
              {row.number_display || row.number || fm(ilm.draft)}
            </Link>
            {/* D-03b-T20: the number the invoice is known by, and the Revised badge */}
            <RevisedBadge revision={row.revision} />
          </span>
        ),
        width: 160,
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
        width: 116,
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
        width: 116,
      },
      {
        id: "total",
        header: fm(ilm.total),
        accessor: (row) => row.total,
        cell: (row) => formatMoney(row.total, { locale }),
        align: "end",
        sortable: true,
        width: 116,
      },
      {
        id: "amount_due",
        header: fm(ilm.due),
        accessor: (row) => row.amount_due,
        cell: (row) => <span className="figure">{formatMoney(row.amount_due, { locale })}</span>,
        align: "end",
        sortable: true,
        grows: true,
        width: 136,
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
        width: 164,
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
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [views, setViews] = useState<ListView[]>([]);
  const [activeView, setActiveView] = useState<string | null>(null);
  const reload = useCallback(() => {
    setSelected(new Set());
    setAttempt((n) => n + 1);
  }, []);
  const bulk = useBulkJob(org, reload);
  const columnIds = useMemo(() => columns.map((c) => c.id), [columns]);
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

  const applyView = useCallback(
    (saved: ListView) => {
      const state = stateOf(saved, columnIds);
      setTab(state.tab);
      setShowVoided(state.showVoided);
      setView(state.view);
      setPage(1);
      setSelected(new Set());
      setActiveView(saved.id);
    },
    [columnIds],
  );

  // The person's saved views; the default one opens first (unless a tab was asked for).
  useEffect(() => {
    let cancelled = false;
    void listViewsApi
      .list(org)
      .then((result) => {
        if (cancelled || result.status !== 200 || !Array.isArray(result.body)) return;
        setViews(result.body);
        const opening = result.body.find((v) => v.is_default);
        if (opening && initialTab === "all") applyView(opening);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per organisation
  }, [org]);

  const current = { tab, showVoided, view };
  const active = views.find((v) => v.id === activeView) ?? null;
  const modified =
    active !== null &&
    JSON.stringify(viewFields(stateOf(active, columnIds), columnIds)) !==
      JSON.stringify(viewFields(current, columnIds));

  const saveView = async (name: string): Promise<string | null> => {
    const result = await listViewsApi.create(org, { name, ...viewFields(current, columnIds) });
    if (result.status !== 201) return fm(ilm.viewNotSaved);
    setViews((all) => [...all, result.body]);
    setActiveView(result.body.id);
    return null;
  };
  const updateView = async () => {
    if (!active) return;
    const result = await listViewsApi.update(org, active.id, viewFields(current, columnIds));
    if (result.status === 200)
      setViews((all) => all.map((v) => (v.id === active.id ? result.body : v)));
  };
  const deleteView = async (saved: ListView) => {
    const result = await listViewsApi.remove(org, saved.id);
    if (result.status === 204 || result.status === 200) {
      setViews((all) => all.filter((v) => v.id !== saved.id));
      setActiveView(null);
    }
  };

  const tabs = new Map((list?.tabs ?? []).map((t) => [t.key, t]));
  const creditNotesLocked = tabs.get("credit_notes")?.gated === true;
  // rows of another tab never show here
  const showing = list && (list.tab ?? tab) === tab ? list : null;
  const rows = showing && tab !== "credit_notes" ? (showing.results as InvoiceListRow[]) : [];
  const pages = showing?.pages ?? 1;

  const chooseTab = (value: InvoiceTab) => {
    setTab(value);
    setPage(1);
    setSelected(new Set());
    setGated(null);
    const url = new URL(window.location.href);
    if (value === "all") url.searchParams.delete("tab");
    else url.searchParams.set("tab", value);
    window.history.replaceState(null, "", url.toString());
  };

  const loadAging = async () => {
    const result = await salesOverviewApi.get(org, "aging");
    if (result.status !== 200 || !Array.isArray(result.body?.aging)) return null;
    return result.body.aging.map((bucket) => ({
      key: bucket.key,
      label: AGING_LABEL[bucket.key] ? fm(AGING_LABEL[bucket.key]!) : bucket.label,
      amount: bucket.amount,
    }));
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
        renderDetails={(row) => <InvoiceDetails org={org} row={row} />}
        selectable
        letterKeys
        selectedIds={selected}
        onSelectionChange={setSelected}
        bulkActions={(chosen) => (
          <BulkButtons
            count={chosen.length}
            busy={bulk.job !== null && bulk.job.status !== "completed"}
            onRun={(action) =>
              void bulk.start(
                action,
                chosen.map((r) => r.id),
              )
            }
          />
        )}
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
    body = (
      <>
        <BulkProgress job={bulk.job} error={bulk.error} onDismiss={bulk.dismiss} />
        {body}
        <p className="text-xs text-fg-muted">{fm(ilm.keyboardHint)}</p>
      </>
    );
  }

  // Z-02-T04: the list page template — one primary action (New invoice), Credit note secondary,
  // the related pages as quiet links; the status tabs as an underlined tab row.
  return (
    <div data-invoices-page="">
      <ListPage
        header={
          <PageHeader
            title={fm(ilm.title)}
            actions={
              <>
                <nav aria-label={fm(ilm.title)} className="flex flex-wrap items-center gap-1">
                  <Link
                    href={orgModuleUrl(org, "sales")}
                    className="inline-flex min-h-touch-target items-center rounded-md px-2 text-sm font-medium text-fg-muted hover:bg-surface-muted hover:text-fg lg:pointer-fine:min-h-control-md"
                  >
                    {fm(ilm.overviewLink)}
                  </Link>
                  {/* D-07: the reminder schedule and bulk statements */}
                  <Link
                    href={`/o/${org}/sales/reminders`}
                    className="inline-flex min-h-touch-target items-center rounded-md px-2 text-sm font-medium text-fg-muted hover:bg-surface-muted hover:text-fg lg:pointer-fine:min-h-control-md"
                  >
                    {fm(rem.invoiceTitle)}
                  </Link>
                  <Link
                    href={`/o/${org}/sales/statement-runs`}
                    className="inline-flex min-h-touch-target items-center rounded-md px-2 text-sm font-medium text-fg-muted hover:bg-surface-muted hover:text-fg lg:pointer-fine:min-h-control-md"
                  >
                    {fm(rem.statementsLink)}
                  </Link>
                </nav>
                <Can org={org} permission="sales.invoices.write">
                  <Button asChild variant="secondary">
                    <Link href={creditNoteUrl(org, "new")}>{fm(ilm.addCreditNote)}</Link>
                  </Button>
                </Can>
              </>
            }
            primaryAction={
              <Can org={org} permission="sales.invoices.write">
                <Button asChild variant="primary">
                  <Link href={`/o/${org}/sales/invoices/new`}>{fm(ilm.addInvoice)}</Link>
                </Button>
              </Can>
            }
          >
            <OwedByAge
              load={loadAging}
              version={attempt}
              labels={{
                owed: fm(ilm.owed),
                overdue: fm(ilm.overdueTotal),
                chart: (total) => fm(som.agingChart, { total }),
                empty: fm(som.agingEmpty),
              }}
            />
          </PageHeader>
        }
      >
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <TabStrip
              className="max-w-full min-w-0 grow"
              label={fm(ilm.tabs)}
              idBase={ids}
              panelId={`${ids}-panel`}
              value={tab}
              onChange={chooseTab}
              items={INVOICE_TABS.map((name) => ({
                value: name,
                label:
                  name === "credit_notes" && creditNotesLocked
                    ? fm(ilm.tabGated)
                    : fm(ilm.tab, { tab: name, count: tabs.get(name)?.count ?? 0 }),
                attention: name === "overdue" && (tabs.get(name)?.count ?? 0) > 0,
              }))}
            />
            <SavedViewChips
              views={views}
              activeId={activeView}
              modified={modified}
              onApply={applyView}
              onSave={saveView}
              onUpdate={() => void updateView()}
              onDelete={(saved) => void deleteView(saved)}
            />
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
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                >
                  {fm(ilm.previous)}
                </Button>
                <span className="text-sm text-fg-muted">{fm(ilm.pageOf, { page, pages })}</span>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={page >= pages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  {fm(ilm.next)}
                </Button>
              </nav>
            ) : null}
          </div>
        </div>
      </ListPage>
    </div>
  );
}
