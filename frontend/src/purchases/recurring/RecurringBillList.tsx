"use client";

/**
 * Recurring bills list (E-03-T08), `/o/:org/purchases/recurring-bills`: the recurring invoices
 * list, supplier side — the templates with their schedule, mode, **next run**, **last run**,
 * **status** (active / paused / ended — the tabs, with the server's counts) and how many bills
 * each generated and dates it skipped; search by name, reference or supplier.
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
import { useFormatMessage } from "@/i18n";
import { readRule } from "@/journals/recurring/api";

import {
  recurringBillsApi,
  recurringBillUrl,
  type RecurringBillStatus,
  type TemplatePage,
} from "./api";
import { rbm } from "./messages";

const TABS: readonly (RecurringBillStatus | "all")[] = ["all", "active", "paused", "ended"];
export const SEARCH_DEBOUNCE_MS = 300;
/** An empty cell (no date, no invoice). */
const NONE = "—";

export function RecurringBillList({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [tab, setTab] = useState<RecurringBillStatus | "all">("all");
  const [text, setText] = useState("");
  const q = useDebounced(text.trim(), SEARCH_DEBOUNCE_MS);
  const [page, setPage] = useState<TemplatePage | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(() => {
    const query: Record<string, string> = {};
    if (tab !== "all") query.status = tab;
    if (q) query.q = q;
    setFailed(false);
    return recurringBillsApi
      .list(org, query)
      .then((r) => (r.status === 200 ? setPage(r.body) : setFailed(true)))
      .catch(() => setFailed(true));
  }, [org, tab, q]);
  useEffect(() => {
    void load();
  }, [load]);

  const day = (value: string | null) => (value ? formatDate(value, { locale }) : NONE);
  const total = (counts: Record<RecurringBillStatus, number>) =>
    counts.active + counts.paused + counts.ended;

  return (
    <div className="flex flex-col gap-5" data-recurring-bill-list="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id={`${ids}-title`} className="text-2xl font-semibold tracking-tight text-fg">
          {fm(rbm.listTitle)}
        </h1>
        <Link
          href={`${recurringBillUrl(org)}/new`}
          className="inline-flex min-h-touch-target items-center justify-center gap-2 rounded-md border px-4 text-sm font-semibold whitespace-nowrap transition-colors lg:pointer-fine:min-h-control-md border-transparent bg-surface-accent text-fg-on-accent hover:bg-surface-accent-hover"
        >
          {fm(rbm.add)}
        </Link>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label={fm(rbm.tabs)} className="flex flex-wrap gap-1">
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
              {fm(rbm.tab, {
                status: name,
                count: page ? (name === "all" ? total(page.counts) : page.counts[name]) : 0,
              })}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm text-fg">
          <span className="sr-only">{fm(rbm.search)}</span>
          <Input
            type="search"
            value={text}
            placeholder={fm(rbm.search)}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
      </div>
      {failed ? (
        <ErrorState
          title={fm(rbm.listFailed)}
          retryLabel={fm(rbm.retry)}
          onRetry={() => void load()}
        />
      ) : page === null ? (
        <Skeleton className="h-48" />
      ) : page.results.length === 0 ? (
        <EmptyState title={fm(rbm.emptyTitle)} body={fm(rbm.emptyBody)} />
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" aria-labelledby={`${ids}-title`}>
            <thead>
              <tr className="text-xs text-fg-muted">
                <th scope="col" className="py-1 text-start">
                  {fm(rbm.name)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(rbm.supplier)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(rbm.schedule)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(rbm.mode)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(rbm.nextRun)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(rbm.lastRun)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(rbm.statusColumn)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(rbm.generatedColumn)}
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
                        href={recurringBillUrl(org, item.id)}
                        className="font-medium text-fg-link underline"
                      >
                        {item.name}
                      </Link>
                    </td>
                    <td className="py-2">{item.supplier.name}</td>
                    <td className="py-2">
                      {fm(rbm.every, { frequency: rule.frequency, n: rule.every })}
                    </td>
                    <td className="py-2">{fm(rbm.modeName, { mode: item.mode })}</td>
                    <td className="py-2 tabular-nums" data-next-run="">
                      {day(item.next_run)}
                    </td>
                    <td className="py-2 tabular-nums" data-last-run="">
                      {day(item.last_run)}
                    </td>
                    <td className="py-2">
                      <Badge tone={item.status === "active" ? "success" : "neutral"}>
                        {fm(rbm.status, { status: item.status })}
                      </Badge>
                    </td>
                    <td className="py-2 text-end tabular-nums" data-generated="">
                      {fm(rbm.generatedCount, { created: item.generated, skipped: item.skipped })}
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
