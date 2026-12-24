"use client";

/**
 * Console → Practices (U-06-T03): every accounting practice with its staff and client counts,
 * newest first, 50 a page (`GET /api/v1/platform/practices`).
 */
import { Button, EmptyState, ErrorState, Input, formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { apiRequest } from "@/auth/client";
import { defineMessages, useFormatMessage } from "@/i18n";

export const pm = defineMessages({
  crumb: {
    id: "console.practices.crumb",
    defaultMessage: "Platform console · Practices",
    description: "Breadcrumb of the console's practices page",
  },
  title: { id: "console.practices.title", defaultMessage: "Practices", description: "Heading" },
  search: { id: "console.practices.search", defaultMessage: "Name", description: "Filter label" },
  summary: {
    id: "console.practices.summary",
    defaultMessage: "{count, plural, one {# practice} other {# practices}}",
    description: "Result count",
  },
  name: { id: "console.practices.name", defaultMessage: "Practice", description: "Column" },
  staff: { id: "console.practices.staff", defaultMessage: "Staff", description: "Column" },
  clients: {
    id: "console.practices.clients",
    defaultMessage: "Client organisations",
    description: "Column: organisations the practice actively serves",
  },
  created: { id: "console.practices.created", defaultMessage: "Created", description: "Column" },
  empty: {
    id: "console.practices.empty",
    defaultMessage: "No practice matches",
    description: "Empty state",
  },
  loadFailed: {
    id: "console.practices.loadFailed",
    defaultMessage: "The practices couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "console.practices.retry", defaultMessage: "Try again", description: "Retry" },
  previous: { id: "console.practices.previous", defaultMessage: "Previous", description: "Pager" },
  next: { id: "console.practices.next", defaultMessage: "Next", description: "Pager" },
  pageOf: {
    id: "console.practices.pageOf",
    defaultMessage: "Page {page, number} of {pages, number}",
    description: "Pager",
  },
});

export interface PlatformPracticeRow {
  id: string;
  name: string;
  staff_count: number;
  client_count: number;
  created_at: string;
}

export interface PlatformPracticePage {
  count: number;
  page: number;
  page_size: number;
  pages: number;
  results: PlatformPracticeRow[];
}

export function practicesUrl(q: string, page: number): string {
  const query = new URLSearchParams();
  if (q.trim()) query.set("q", q.trim());
  if (page > 1) query.set("page", String(page));
  const text = query.toString();
  return `/api/v1/platform/practices${text ? `?${text}` : ""}`;
}

export function PracticesScreen() {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const searchId = useId();
  const [q, setQ] = useState("");
  const [pageNo, setPageNo] = useState(1);
  const [page, setPage] = useState<PlatformPracticePage | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    void apiRequest<PlatformPracticePage>(practicesUrl(q, pageNo)).then((result) => {
      if (cancelled) return;
      if (result.status === 200 && Array.isArray(result.body?.results)) {
        setPage(result.body);
        setFailed(false);
      } else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [q, pageNo, attempt]);

  return (
    <div className="flex flex-col gap-4" data-console-practices="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(pm.title)}</h1>
      <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => event.preventDefault()}>
        <div className="grid gap-1">
          <label htmlFor={searchId} className="text-xs font-semibold text-fg-muted">
            {fm(pm.search)}
          </label>
          <Input
            id={searchId}
            value={q}
            onChange={(event) => {
              setQ(event.target.value);
              setPageNo(1);
            }}
          />
        </div>
      </form>
      {failed ? (
        <ErrorState
          title={fm(pm.loadFailed)}
          retryLabel={fm(pm.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
          headingLevel={2}
        />
      ) : null}
      {page && !failed ? (
        page.results.length === 0 ? (
          <EmptyState title={fm(pm.empty)} headingLevel={2} />
        ) : (
          <>
            <p className="text-sm text-fg-muted" role="status">
              {fm(pm.summary, { count: page.count })}
            </p>
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm" aria-label={fm(pm.title)}>
                <thead>
                  <tr className="border-b border-border text-xs text-fg-muted">
                    <th className="py-2 pe-4 text-start">{fm(pm.name)}</th>
                    <th className="py-2 pe-4 text-end">{fm(pm.staff)}</th>
                    <th className="py-2 pe-4 text-end">{fm(pm.clients)}</th>
                    <th className="py-2 text-start">{fm(pm.created)}</th>
                  </tr>
                </thead>
                <tbody>
                  {page.results.map((row) => (
                    <tr key={row.id} className="border-b border-border" data-practice={row.id}>
                      <td className="py-2 pe-4 font-semibold text-fg">{row.name}</td>
                      <td className="py-2 pe-4 text-end tabular-nums">{row.staff_count}</td>
                      <td className="py-2 pe-4 text-end tabular-nums">{row.client_count}</td>
                      <td className="py-2">
                        {formatDate(new Date(row.created_at), {
                          locale,
                          timeZone: "America/Toronto",
                        })}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-center gap-2">
              <Button size="sm" disabled={page.page <= 1} onClick={() => setPageNo((n) => n - 1)}>
                {fm(pm.previous)}
              </Button>
              <span className="text-sm">
                {fm(pm.pageOf, { page: page.page, pages: page.pages })}
              </span>
              <Button
                size="sm"
                disabled={page.page >= page.pages}
                onClick={() => setPageNo((n) => n + 1)}
              >
                {fm(pm.next)}
              </Button>
            </div>
          </>
        )
      ) : null}
    </div>
  );
}
