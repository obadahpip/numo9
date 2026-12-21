"use client";

/**
 * Recurring invoices list (D-04-T10), `/o/:org/sales/recurring-invoices`: the templates with
 * their schedule, mode, **next run**, **last run**, **status** (active / paused / ended — the tabs,
 * with the server's counts) and how many invoices each generated and dates it skipped; search by
 * name, reference or customer.
 */
import {
  Badge,
  EmptyState,
  ErrorState,
  Input,
  Skeleton,
  formatDate,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";

import { useDebounced } from "@/directory/useDebounced";
import { RunHistory } from "@/documents/recurring/RunHistory";
import { useFormatMessage } from "@/i18n";
import { readRule } from "@/journals/recurring/api";

import {
  recurringInvoicesApi,
  recurringUrl,
  type Page,
  type RecurringRow,
  type RecurringRun,
  type RecurringStatus,
} from "./api";
import { rim } from "./messages";

const TABS: readonly (RecurringStatus | "all")[] = ["all", "active", "paused", "ended"];
export const SEARCH_DEBOUNCE_MS = 300;
/** An empty cell (no date, no invoice). */
const NONE = "—";

export function RecurringInvoiceList({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [tab, setTab] = useState<RecurringStatus | "all">("all");
  const [text, setText] = useState("");
  const q = useDebounced(text.trim(), SEARCH_DEBOUNCE_MS);
  const [page, setPage] = useState<Page<RecurringRow, RecurringStatus> | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(() => {
    const query: Record<string, string> = {};
    if (tab !== "all") query.status = tab;
    if (q) query.q = q;
    setFailed(false);
    return recurringInvoicesApi
      .list(org, query)
      .then((r) => (r.status === 200 ? setPage(r.body) : setFailed(true)))
      .catch(() => setFailed(true));
  }, [org, tab, q]);
  useEffect(() => {
    void load();
  }, [load]);

  const day = (value: string | null) => (value ? formatDate(value, { locale }) : NONE);
  const total = (counts: Record<RecurringStatus, number>) =>
    counts.active + counts.paused + counts.ended;

  return (
    <div className="flex flex-col gap-5" data-recurring-invoice-list="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id={`${ids}-title`} className="text-2xl font-semibold tracking-tight text-fg">
          {fm(rim.listTitle)}
        </h1>
        <Link
          href={`${recurringUrl(org)}/new`}
          className="inline-flex min-h-touch-target items-center justify-center gap-2 rounded-md border px-4 text-sm font-semibold whitespace-nowrap transition-colors lg:pointer-fine:min-h-control-md border-transparent bg-surface-accent text-fg-on-accent hover:bg-surface-accent-hover"
        >
          {fm(rim.add)}
        </Link>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label={fm(rim.tabs)} className="flex flex-wrap gap-1">
          {TABS.map((name) => (
            <button
              key={name}
              type="button"
              role="tab"
              aria-selected={tab === name}
              onClick={() => setTab(name)}
              className={`rounded-md px-3 py-1.5 text-sm ${
                tab === name ? "bg-surface-muted font-semibold text-fg" : "text-fg-muted"
              }`}
            >
              {fm(rim.tab, {
                status: name,
                count: page ? (name === "all" ? total(page.counts) : page.counts[name]) : 0,
              })}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm text-fg">
          <span className="sr-only">{fm(rim.search)}</span>
          <Input
            type="search"
            value={text}
            placeholder={fm(rim.search)}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
      </div>
      {failed ? (
        <ErrorState
          title={fm(rim.listFailed)}
          retryLabel={fm(rim.retry)}
          onRetry={() => void load()}
        />
      ) : page === null ? (
        <Skeleton className="h-48" />
      ) : page.results.length === 0 ? (
        <EmptyState title={fm(rim.emptyTitle)} body={fm(rim.emptyBody)} />
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" aria-labelledby={`${ids}-title`}>
            <thead>
              <tr className="text-xs text-fg-muted">
                <th scope="col" className="py-1 text-start">
                  {fm(rim.name)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(rim.customer)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(rim.schedule)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(rim.mode)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(rim.nextRun)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(rim.lastRun)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(rim.statusColumn)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(rim.generatedColumn)}
                </th>
              </tr>
            </thead>
            <tbody>
              {page.results.map((item) => {
                const rule = readRule(item.rrule);
                return (
                  <tr key={item.id} className="border-t border-border" data-template={item.id}>
                    <td className="py-2">
                      <Link
                        href={recurringUrl(org, item.id)}
                        className="font-medium text-fg-link underline"
                      >
                        {item.name}
                      </Link>
                    </td>
                    <td className="py-2">{item.customer.name}</td>
                    <td className="py-2">
                      {fm(rim.every, { frequency: rule.frequency, n: rule.every })}
                    </td>
                    <td className="py-2">{fm(rim.modeName, { mode: item.mode })}</td>
                    <td className="py-2 tabular-nums" data-next-run="">
                      {day(item.next_run)}
                    </td>
                    <td className="py-2 tabular-nums" data-last-run="">
                      {day(item.last_run)}
                    </td>
                    <td className="py-2">
                      <Badge tone={item.status === "active" ? "success" : "neutral"}>
                        {fm(rim.status, { status: item.status })}
                      </Badge>
                    </td>
                    <td className="py-2 text-end tabular-nums" data-generated="">
                      {fm(rim.generatedCount, { created: item.generated, skipped: item.skipped })}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/** The generated history tab (D-04-T10): every run, newest first — the invoice it created
 * (number, status, total) or the reason the date was skipped (the shared `RunHistory`). */
export function RecurringHistory({ org, id }: Readonly<{ org: string; id: string }>) {
  const fm = useFormatMessage();
  const load = useCallback(
    (page: number) => recurringInvoicesApi.history(org, id, page),
    [org, id],
  );
  return (
    <RunHistory<RecurringRun>
      load={load}
      documentOf={(run) => run.invoice}
      labels={{
        title: fm(rim.historyTitle),
        failed: fm(rim.historyFailed),
        retry: fm(rim.retry),
        empty: fm(rim.historyEmpty),
        counts: (created, skipped) => fm(rim.generatedCount, { created, skipped }),
        date: fm(rim.historyDate),
        outcome: fm(rim.historyOutcome),
        document: fm(rim.historyInvoice),
        total: fm(rim.previewTotal),
        draft: fm(rim.historyDraft),
        runStatus: (status) => fm(rim.runStatus, { status }),
        previous: fm(rim.previous),
        next: fm(rim.next),
      }}
    />
  );
}
