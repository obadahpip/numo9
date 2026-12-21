"use client";

/**
 * The history tab of a recurring template (D-04-T10, E-03-T08), shared by recurring invoices and
 * recurring bills: every run, newest first — the document it created (number, total, link) or the
 * reason the date was skipped — with the counts and paging. Each side passes its loader, the
 * document of a run and its labels.
 */
import {
  Badge,
  Button,
  ErrorState,
  Skeleton,
  formatDate,
  formatMoney,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useId, useState } from "react";

import type { ApiResult } from "@/auth/client";

const NONE = "—";

export interface HistoryRun {
  date: string;
  status: "created" | "skipped";
  code: string;
  message: string;
  version: number;
}

export interface HistoryPage<R extends HistoryRun> {
  count: number;
  page: number;
  pages: number;
  counts: Record<"created" | "skipped", number>;
  results: R[];
}

export interface HistoryLabels {
  title: string;
  failed: string;
  retry: string;
  empty: string;
  counts: (created: number, skipped: number) => string;
  date: string;
  outcome: string;
  document: string;
  total: string;
  draft: string;
  runStatus: (status: "created" | "skipped") => string;
  previous: string;
  next: string;
}

export function RunHistory<R extends HistoryRun>({
  load,
  documentOf,
  labels,
}: Readonly<{
  load: (page: number) => Promise<ApiResult<HistoryPage<R>>>;
  documentOf: (run: R) => { number: string; total: string; url: string } | null;
  labels: HistoryLabels;
}>) {
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [number, setNumber] = useState(1);
  const [page, setPage] = useState<HistoryPage<R> | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let current = true;
    void load(number)
      .then((r) => current && (r.status === 200 ? setPage(r.body) : setFailed(true)))
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
  }, [load, number]);

  if (failed)
    return (
      <ErrorState
        title={labels.failed}
        retryLabel={labels.retry}
        onRetry={() => window.location.reload()}
      />
    );
  if (page === null) return <Skeleton className="h-48" />;
  return (
    <section aria-labelledby={`${ids}-title`} className="flex flex-col gap-3" data-history="">
      <h2 id={`${ids}-title`} className="text-lg font-semibold text-fg">
        {labels.title}
      </h2>
      <p className="text-sm text-fg-muted" data-history-counts="">
        {labels.counts(page.counts.created, page.counts.skipped)}
      </p>
      {page.results.length === 0 ? (
        <p className="text-sm text-fg-muted">{labels.empty}</p>
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" aria-labelledby={`${ids}-title`}>
            <thead>
              <tr className="text-xs text-fg-muted">
                <th scope="col" className="py-1 text-start">
                  {labels.date}
                </th>
                <th scope="col" className="py-1 text-start">
                  {labels.outcome}
                </th>
                <th scope="col" className="py-1 text-start">
                  {labels.document}
                </th>
                <th scope="col" className="py-1 text-end">
                  {labels.total}
                </th>
              </tr>
            </thead>
            <tbody>
              {page.results.map((run) => {
                const made = documentOf(run);
                return (
                  <tr
                    key={run.date}
                    className="border-t border-border align-top"
                    data-run={run.status}
                  >
                    <td className="py-2 tabular-nums">{formatDate(run.date, { locale })}</td>
                    <td className="py-2">
                      <Badge tone={run.status === "created" ? "success" : "warning"}>
                        {labels.runStatus(run.status)}
                      </Badge>
                      {run.message ? (
                        <p className="mt-1 text-xs text-fg-muted" data-run-reason="">
                          {run.message}
                        </p>
                      ) : null}
                    </td>
                    <td className="py-2">
                      {made ? (
                        <Link href={made.url} className="text-fg-link underline">
                          {made.number || labels.draft}
                        </Link>
                      ) : (
                        NONE
                      )}
                    </td>
                    <td className="py-2 text-end tabular-nums">
                      {made ? formatMoney(made.total, { locale }) : ""}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {page.pages > 1 ? (
        <div className="flex gap-2">
          <Button
            variant="secondary"
            disabled={number <= 1}
            onClick={() => setNumber((n) => n - 1)}
          >
            {labels.previous}
          </Button>
          <Button
            variant="secondary"
            disabled={number >= page.pages}
            onClick={() => setNumber((n) => n + 1)}
          >
            {labels.next}
          </Button>
        </div>
      ) : null}
    </section>
  );
}
