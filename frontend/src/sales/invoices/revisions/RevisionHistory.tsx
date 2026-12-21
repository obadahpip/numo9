"use client";

/**
 * Revision history (D-03b-T20): the **selector** (101 · 101-1 · 101-2 — a radio group: ←/→
 * switch revisions, the current one is marked) and the **history panel**, a timeline newest first
 * — who saved each revision and when, the reason, its total and tax, its journals (the reversal
 * and the posting), Current or Superseded, and the PDF as issued. Both read
 * `GET invoices/<id>/revisions`; `refresh` reloads them after a save.
 */
import { Badge, Button, Dialog, ErrorState, cn, formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import type { Invoice } from "../api";
import { revisionsApi, type RevisionList, type RevisionRow } from "./api";
import { plainAmount } from "./format";
import { rm } from "./messages";

/** The invoice's revisions (`null` while loading, `"failed"` when they can't be read). */
export function useRevisionList(
  org: string,
  id: string | null | undefined,
  refresh: number | string = 0,
): RevisionList | null | "failed" {
  const [list, setList] = useState<RevisionList | null | "failed">(null);
  useEffect(() => {
    if (!id) return setList(null);
    let live = true;
    void revisionsApi.list(org, id).then((result) => {
      if (!live) return;
      setList(result.status === 200 && result.body.revisions ? result.body : "failed");
    });
    return () => {
      live = false;
    };
  }, [org, id, refresh]);
  return list;
}

/** Oldest first: 101 · 101-1 · 101-2. */
export function chronological(list: RevisionList): RevisionRow[] {
  return [...list.revisions].sort((a, b) => a.revision - b.revision);
}

export interface RevisionSelectorProps {
  list: RevisionList;
  /** The revision shown; `null` = the current one. */
  selected: number | null;
  onSelect: (revision: number) => void;
  /** Focus the checked revision when shown (the view was switched from a selector). */
  focusOnMount?: boolean;
}

/** 101 · 101-1 · 101-2 — shown once the invoice has been revised. */
export function RevisionSelector({
  list,
  selected,
  onSelect,
  focusOnMount = false,
}: Readonly<RevisionSelectorProps>) {
  const fm = useFormatMessage();
  const ids = useId();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const rows = chronological(list);
  const shown = selected ?? list.current ?? rows.at(-1)?.revision;
  const index = Math.max(
    0,
    rows.findIndex((row) => row.revision === shown),
  );
  const many = rows.length > 1;
  useEffect(() => {
    if (focusOnMount && many) refs.current[index]?.focus();
    // Only when the selector appears: later moves focus with the arrow keys themselves.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [many]);
  if (!many) return null;

  const move = (event: KeyboardEvent) => {
    const step =
      event.key === "ArrowRight" || event.key === "ArrowDown"
        ? 1
        : event.key === "ArrowLeft" || event.key === "ArrowUp"
          ? -1
          : 0;
    if (!step && event.key !== "Home" && event.key !== "End") return;
    event.preventDefault();
    const next =
      event.key === "Home"
        ? 0
        : event.key === "End"
          ? rows.length - 1
          : (index + step + rows.length) % rows.length;
    onSelect(rows[next]!.revision);
    refs.current[next]?.focus();
  };

  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <span id={`${ids}-label`} className="font-medium text-fg">
        {fm(rm.selector)}
      </span>
      <div
        role="radiogroup"
        aria-labelledby={`${ids}-label`}
        aria-describedby={`${ids}-hint`}
        className="inline-flex flex-wrap rounded-md border border-border"
        onKeyDown={move}
        data-revision-selector={rows.map((r) => r.number_display).join(" · ")}
      >
        {rows.map((row, position) => {
          const checked = position === index;
          return (
            <button
              key={row.id}
              ref={(node) => {
                refs.current[position] = node;
              }}
              type="button"
              role="radio"
              aria-checked={checked}
              aria-label={
                row.current ? fm(rm.currentMark, { number: row.number_display }) : undefined
              }
              tabIndex={checked ? 0 : -1}
              onClick={() => onSelect(row.revision)}
              className={cn(
                "min-h-touch-target px-3 font-medium tabular-nums first:rounded-s-md last:rounded-e-md",
                checked ? "bg-surface-inverse text-fg-inverse" : "bg-surface text-fg",
              )}
            >
              {row.number_display}
            </button>
          );
        })}
      </div>
      <span id={`${ids}-hint`} className="sr-only">
        {fm(rm.selectorHint)}
      </span>
    </div>
  );
}

export interface RevisionHistoryProps {
  list: RevisionList | null | "failed";
  /** The PDF of a revision (`revisionsApi.pdfUrl`). */
  pdf: (revision: number) => string;
  onRetry?: () => void;
  /** The diff of a revision against the one before (D-03b-T21): "Compare" opens it. */
  diff?: (revision: number, against: number) => ReactNode;
}

/** The history panel: a timeline of the revisions, newest first. */
export function RevisionHistory({ list, pdf, onRetry, diff }: Readonly<RevisionHistoryProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [comparing, setComparing] = useState<{ row: RevisionRow; previous: RevisionRow } | null>(
    null,
  );
  if (list === null) return null;
  if (list === "failed") {
    return (
      <ErrorState
        title={fm(rm.loadFailed)}
        retryLabel={fm(rm.retry)}
        onRetry={onRetry ?? (() => window.location.reload())}
      />
    );
  }
  if (list.revisions.length === 0) return null;
  const day = (value: string) => formatDate(value, { locale });
  const instant = (value: string) => formatDate(new Date(value), { locale });
  const before = (row: RevisionRow) => list.revisions.find((r) => r.revision === row.revision - 1);
  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-2 rounded-md border border-border p-3 text-sm"
      data-revision-history=""
    >
      <h2 id={`${ids}-title`} className="text-sm font-semibold text-fg">
        {fm(rm.history)}
      </h2>
      <ol className="flex flex-col gap-3 border-s-2 border-border ps-3">
        {list.revisions.map((row) => (
          <li key={row.id} className="flex flex-col gap-0.5" data-revision={row.revision}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-fg">
                {row.revision === 0
                  ? fm(rm.historyIssued, { number: row.number_display, date: day(row.issued_on) })
                  : fm(rm.historyRevised, {
                      number: row.number_display,
                      date: instant(row.created_at),
                    })}
              </span>
              <Badge tone={row.current ? "success" : "neutral"}>
                {row.current ? fm(rm.statusCurrent) : fm(rm.statusSuperseded)}
              </Badge>
            </div>
            {row.created_by ? (
              <span className="text-fg-muted">{fm(rm.historyBy, { name: row.created_by })}</span>
            ) : null}
            {row.reason ? <q className="text-fg">{row.reason}</q> : null}
            <span className="text-fg-muted tabular-nums">
              {fm(rm.historyTotal, {
                total: plainAmount(row.total, locale),
                tax: plainAmount(row.tax_total, locale),
              })}
            </span>
            {row.journal_post ? (
              <span className="text-fg-muted">
                {fm(rm.historyJournals, {
                  reverses: row.journal_reversal?.number ?? "none",
                  posts: row.journal_post.number,
                })}
              </span>
            ) : null}
            <a
              href={pdf(row.revision)}
              target="_blank"
              rel="noreferrer"
              className="w-fit text-fg-link underline"
            >
              {fm(rm.pdf, { number: row.number_display })}
            </a>
            {diff && before(row) ? (
              <Button
                size="sm"
                variant="ghost"
                className="w-fit"
                onClick={() => setComparing({ row, previous: before(row)! })}
              >
                {fm(rm.diffCompare, {
                  before: before(row)!.number_display,
                  after: row.number_display,
                })}
              </Button>
            ) : null}
          </li>
        ))}
      </ol>
      {diff && comparing ? (
        <Dialog
          open
          size="lg"
          onOpenChange={(open) => (open ? undefined : setComparing(null))}
          title={fm(rm.diffCompare, {
            before: comparing.previous.number_display,
            after: comparing.row.number_display,
          })}
          closeLabel={fm(rm.close)}
        >
          {diff(comparing.row.revision, comparing.previous.revision)}
        </Dialog>
      ) : null}
    </section>
  );
}

export interface RevisionViewProps {
  list: RevisionList | null | "failed";
  revision: number;
  pdf: (revision: number) => string;
  onSelect: (revision: number) => void;
  focusSelector?: boolean;
  diff?: (revision: number, against: number) => ReactNode;
  /** Below the summary: the diff against the previous revision (D-03b-T21). */
  children?: ReactNode;
}

/** A superseded revision, read-only: what was issued, and the way back to the current one. */
export function RevisionView({
  list,
  revision,
  pdf,
  onSelect,
  focusSelector = false,
  diff,
  children,
}: Readonly<RevisionViewProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  if (list === null || list === "failed") return <RevisionHistory list={list} pdf={pdf} />;
  const rows = chronological(list);
  const shown = rows.find((row) => row.revision === revision);
  const current = rows.find((row) => row.current) ?? rows.at(-1);
  if (!shown || !current) return <RevisionHistory list={list} pdf={pdf} />;
  return (
    <div className="flex min-w-0 max-w-6xl flex-col gap-5" data-revision-view={shown.revision}>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">
          {fm(rm.viewingTitle, { number: shown.number_display })}
        </h1>
        <Badge tone="neutral">{fm(rm.statusSuperseded)}</Badge>
      </div>
      <RevisionSelector
        list={list}
        selected={revision}
        onSelect={onSelect}
        focusOnMount={focusSelector}
      />
      <p className="rounded-md bg-surface-info-subtle p-3 text-sm text-fg" role="note">
        {fm(rm.viewingNotice, {
          number: shown.number_display,
          issued: formatDate(shown.issued_on, { locale }),
          date: formatDate(new Date(shown.superseded_at ?? current.created_at), { locale }),
          current: current.number_display,
        })}
      </p>
      <div className="flex flex-wrap gap-3">
        <Button variant="primary" onClick={() => onSelect(current.revision)}>
          {fm(rm.viewCurrent, { number: current.number_display })}
        </Button>
        <Button asChild>
          <a href={pdf(shown.revision)} target="_blank" rel="noreferrer">
            {fm(rm.pdf, { number: shown.number_display })}
          </a>
        </Button>
      </div>
      {children}
      {diff && shown.revision < current.revision ? diff(shown.revision + 1, shown.revision) : null}
      <RevisionHistory list={list} pdf={pdf} diff={diff} />
    </div>
  );
}

/** Whether the invoice has revisions to read (posted: revision 0 or later). */
function posted(invoice: Invoice | null): invoice is Invoice {
  return invoice !== null && invoice.revision !== null && invoice.revision !== undefined;
}

/** The selector of an open invoice (the editor's ribbon); reloads when the invoice changes. */
export function InvoiceRevisionSelector({
  org,
  invoice,
  onSelect,
  focusOnMount = false,
}: Readonly<{
  org: string;
  invoice: Invoice | null;
  onSelect: (revision: number) => void;
  focusOnMount?: boolean;
}>) {
  const list = useRevisionList(org, posted(invoice) ? invoice.id : null, invoice?.version);
  if (!list || list === "failed") return null;
  return (
    <RevisionSelector list={list} selected={null} onSelect={onSelect} focusOnMount={focusOnMount} />
  );
}

/** The history panel of an open invoice (beside the totals). */
export function InvoiceRevisionHistory({
  org,
  invoice,
  diff,
}: Readonly<{
  org: string;
  invoice: Invoice | null;
  diff?: (revision: number, against: number) => ReactNode;
}>) {
  const [retry, setRetry] = useState(0);
  const list = useRevisionList(
    org,
    posted(invoice) ? invoice.id : null,
    `${invoice?.version ?? 0}:${retry}`,
  );
  if (!posted(invoice)) return null;
  return (
    <RevisionHistory
      list={list}
      pdf={(n) => revisionsApi.pdfUrl(org, invoice.id, n)}
      onRetry={() => setRetry((n) => n + 1)}
      diff={diff}
    />
  );
}
