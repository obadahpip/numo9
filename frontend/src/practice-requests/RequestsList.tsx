"use client";

import { ErrorState } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { requestPages, requestsApi, type DocRequest, type ListFilters } from "./api";
import { requestStatusText } from "./Checklist";
import { m } from "./messages";

export type ListView = "all" | "outstanding" | "draft" | "sent" | "completed" | "cancelled";

/** The list's filters for a view (`outstanding` = sent, not complete — the dashboard tile). */
export function filtersFor(view: ListView, mine: boolean): ListFilters {
  const filters: ListFilters = {};
  if (view === "outstanding") filters.outstanding = "yes";
  else if (view !== "all") filters.status = [view];
  if (mine) filters.scope = "mine";
  return filters;
}

/**
 * The practice's document requests (O-03-T10; the V-04 tile's drill-down, O-03-T13): number,
 * request, client, status, completion and due date, filtered by status — "Outstanding" lists
 * exactly what the dashboard tile counts — and "My clients only"; New request opens the builder.
 * The starting filters come from the URL (`?outstanding=yes&scope=mine`).
 */
export function RequestsList({
  practice,
  initialView = "all",
  initialMine = false,
}: {
  practice: string;
  initialView?: ListView;
  initialMine?: boolean;
}) {
  const t = useFormatMessage();
  const id = useId();
  const [view, setView] = useState<ListView>(initialView);
  const [mine, setMine] = useState(initialMine);
  const [rows, setRows] = useState<DocRequest[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setRows(null);
    void requestsApi.list(practice, filtersFor(view, mine)).then((result) => {
      if (cancelled) return;
      if (result.status === 200) {
        setRows(result.body.requests);
        setFailed(false);
      } else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [practice, view, mine, attempt]);

  const options: { value: ListView; label: string }[] = [
    { value: "all", label: t(m.filterAll) },
    { value: "outstanding", label: t(m.filterOutstanding) },
    ...(["draft", "sent", "completed", "cancelled"] as const).map((status) => ({
      value: status,
      label: requestStatusText(t, status),
    })),
  ];
  return (
    <div className="flex flex-col gap-5" data-requests-list={view}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex max-w-3xl flex-col gap-1">
          <h1 className="page-title">{t(m.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{t(m.intro)}</p>
        </div>
        <Link
          href={requestPages.create(practice)}
          className="n9-press inline-flex min-h-touch-target items-center rounded-[0.8125rem] bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
        >
          {t(m.newRequest)}
        </Link>
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-status`} className="text-sm font-semibold text-fg">
            {t(m.filterStatus)}
          </label>
          <select
            id={`${id}-status`}
            className="min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg"
            value={view}
            onChange={(event) => setView(event.target.value as ListView)}
          >
            {options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
        <label className="flex min-h-touch-target items-center gap-2 text-sm text-fg">
          <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />
          {t(m.filterMine)}
        </label>
      </div>
      {failed ? (
        <ErrorState
          title={t(m.loadFailed)}
          retryLabel={t(m.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
          headingLevel={2}
        />
      ) : rows === null ? (
        <p className="text-sm text-fg-muted">{t(m.loading)}</p>
      ) : (
        <>
          {/* One empty state: the count line is for a list that has rows. */}
          {rows.length > 0 ? (
            <p className="text-sm text-fg-muted" data-count={rows.length}>
              {t(m.listCount, { count: rows.length })}
            </p>
          ) : null}
          {rows.length === 0 ? (
            <p className="n9-none" data-size="page">
              {t(m.empty)}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-fg-muted">
                    {[
                      m.colNumber,
                      m.colTitle,
                      m.colClient,
                      m.colStatus,
                      m.colProgress,
                      m.colDue,
                    ].map((column) => (
                      <th key={column.id} scope="col" className="p-2 text-start font-semibold">
                        {t(column)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.id} className="border-b border-border" data-request={row.id}>
                      <td className="p-2 tabular-nums">{row.number}</td>
                      <td className="p-2">
                        <Link
                          className="font-semibold text-fg-link underline"
                          href={requestPages.detail(practice, row.id)}
                        >
                          {row.title}
                        </Link>
                      </td>
                      <td className="p-2">{row.organisation.name}</td>
                      <td className="p-2">{requestStatusText(t, row.status)}</td>
                      <td className="p-2 tabular-nums">
                        {t(m.percent, { percent: row.progress.percent })}
                      </td>
                      <td className="p-2 tabular-nums">{row.due_date ?? ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
