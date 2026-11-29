"use client";

/**
 * Invoices list (D-06-T10), `/o/:org/sales/invoices`: tabs by status — All, Draft, Awaiting
 * approval, Awaiting payment (approved, sent, partially paid), Paid, Void — with the server's
 * counts, and a **Credit notes** tab whose count is the credit notes list's own `count` (the tab
 * and its rows come from the same request, so they always agree). Search covers number,
 * reference, customer and amount on every tab. `?tab=credit_notes` opens on the credit notes.
 *
 * A package without credit notes keeps the tab and shows the locked panel inside it from the
 * API's 402 — never hidden, never a redirect (gap-14).
 */
import {
  Badge,
  EmptyState,
  ErrorState,
  Input,
  Skeleton,
  formatDate,
  formatMoney,
  type AppLocale,
  type FeatureDecision,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { useDebounced } from "@/directory/useDebounced";
import { useFormatMessage } from "@/i18n";

import { creditNotesApi, creditNoteUrl, type CreditNoteList } from "../credit-notes/api";
import { rem } from "../reminders/messages";
import { CreditNoteTable } from "../credit-notes/CreditNoteList";
import { invoicesApi, type InvoiceList as InvoicePage, type InvoiceStatus } from "./api";
import { ilm } from "./listMessages";
import { RevisedBadge } from "./revisions/RevisedBadge";
import { statusLabels } from "./messages";

export type InvoiceTab =
  "all" | "draft" | "awaiting_approval" | "awaiting_payment" | "paid" | "void" | "credit_notes";

const TABS: readonly InvoiceTab[] = [
  "all",
  "draft",
  "awaiting_approval",
  "awaiting_payment",
  "paid",
  "void",
  "credit_notes",
];

/** The invoice statuses each tab lists (empty: every status). */
const STATUSES: Record<Exclude<InvoiceTab, "credit_notes">, InvoiceStatus[]> = {
  all: [],
  draft: ["draft"],
  awaiting_approval: ["awaiting_approval"],
  awaiting_payment: ["approved", "sent", "partially_paid"],
  paid: ["paid"],
  void: ["void"],
};

export const SEARCH_DEBOUNCE_MS = 300;

export function isInvoiceTab(value: unknown): value is InvoiceTab {
  return typeof value === "string" && (TABS as readonly string[]).includes(value);
}

export function InvoiceList({
  org,
  initialTab = "all",
}: Readonly<{ org: string; initialTab?: InvoiceTab }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [tab, setTab] = useState<InvoiceTab>(initialTab);
  const [text, setText] = useState("");
  const q = useDebounced(text.trim(), SEARCH_DEBOUNCE_MS);
  const [invoices, setInvoices] = useState<InvoicePage | null>(null);
  const [notes, setNotes] = useState<CreditNoteList | null>(null);
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [failed, setFailed] = useState(false);

  const loadInvoices = useCallback(() => {
    if (tab === "credit_notes") return Promise.resolve();
    const query: Record<string, string> = {};
    const statuses = STATUSES[tab];
    if (statuses.length) query.status = statuses.join(",");
    if (q) query.q = q;
    setFailed(false);
    return invoicesApi
      .list(org, query)
      .then((r) => (r.status === 200 ? setInvoices(r.body) : setFailed(true)))
      .catch(() => setFailed(true));
  }, [org, tab, q]);

  // The credit notes load on every tab: their tab shows their count.
  const loadNotes = useCallback(() => {
    const query: Record<string, string> = q ? { q } : {};
    return creditNotesApi
      .list(org, query)
      .then((r) => {
        const decision = r.status === 402 ? decisionFromError(r.body) : null;
        if (decision) return setGated(decision);
        if (r.status === 200) return setNotes(r.body);
        if (tab === "credit_notes") setFailed(true);
      })
      .catch(() => tab === "credit_notes" && setFailed(true));
  }, [org, q, tab]);

  useEffect(() => {
    void loadInvoices();
  }, [loadInvoices]);
  useEffect(() => {
    void loadNotes();
  }, [loadNotes]);

  const count = (name: InvoiceTab): number => {
    if (name === "credit_notes") return notes?.count ?? 0;
    if (!invoices) return 0;
    const counts = invoices.counts;
    const statuses = STATUSES[name];
    const keys = statuses.length ? statuses : (Object.keys(counts) as InvoiceStatus[]);
    return keys.reduce((sum, key) => sum + (counts[key] ?? 0), 0);
  };

  const day = (value: string | null) => (value ? formatDate(value, { locale }) : "");
  const retry = () => void (tab === "credit_notes" ? loadNotes() : loadInvoices());

  let body;
  if (failed) {
    body = <ErrorState title={fm(ilm.failed)} retryLabel={fm(ilm.retry)} onRetry={retry} />;
  } else if (tab === "credit_notes") {
    body = gated ? (
      <GatedPanel decision={gated} />
    ) : notes === null ? (
      <Skeleton className="h-48" />
    ) : (
      <CreditNoteTable rows={notes.results} />
    );
  } else if (invoices === null) {
    body = <Skeleton className="h-48" />;
  } else if (invoices.results.length === 0) {
    body = <EmptyState title={fm(ilm.emptyTitle)} body={fm(ilm.emptyBody)} />;
  } else {
    body = (
      <table className="w-full text-sm" aria-labelledby={`${ids}-caption`} data-invoice-list="">
        <caption id={`${ids}-caption`} className="sr-only">
          {fm(ilm.caption)}
        </caption>
        <thead>
          <tr className="text-xs text-fg-muted">
            <th scope="col" className="py-1 text-start">
              {fm(ilm.number)}
            </th>
            <th scope="col" className="py-1 text-start">
              {fm(ilm.customer)}
            </th>
            <th scope="col" className="py-1 text-start">
              {fm(ilm.date)}
            </th>
            <th scope="col" className="py-1 text-start">
              {fm(ilm.dueDate)}
            </th>
            <th scope="col" className="py-1 text-end">
              {fm(ilm.total)}
            </th>
            <th scope="col" className="py-1 text-end">
              {fm(ilm.due)}
            </th>
            <th scope="col" className="py-1 text-start">
              {fm(ilm.status)}
            </th>
          </tr>
        </thead>
        <tbody>
          {invoices.results.map((row) => (
            <tr key={row.id} className="border-t border-border" data-invoice-row={row.id}>
              <td className="py-2">
                <span className="inline-flex flex-wrap items-center gap-2">
                  <Link href={row.url} className="text-fg-link underline">
                    {row.number_display || row.number || fm(ilm.draft)}
                  </Link>
                  {/* D-03b-T20: the number the invoice is known by, and the Revised badge */}
                  <RevisedBadge revision={row.revision} />
                </span>
              </td>
              <td className="py-2">{row.customer.name}</td>
              <td className="py-2 tabular-nums">{day(row.date)}</td>
              <td className="py-2 tabular-nums">{day(row.due_date)}</td>
              <td className="py-2 text-end tabular-nums">{formatMoney(row.total, { locale })}</td>
              <td className="py-2 text-end tabular-nums">
                {formatMoney(row.amount_due, { locale })}
              </td>
              <td className="py-2">
                <Badge tone="neutral">{fm(statusLabels[row.status])}</Badge>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    );
  }

  return (
    <div className="flex flex-col gap-5" data-invoices-page="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold text-fg">{fm(ilm.title)}</h1>
        <div className="flex flex-wrap gap-2">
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
      <div className="flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label={fm(ilm.tabs)} className="flex flex-wrap gap-1">
          {TABS.map((name) => (
            <button
              key={name}
              type="button"
              role="tab"
              id={`${ids}-tab-${name}`}
              aria-selected={tab === name}
              aria-controls={`${ids}-panel`}
              data-tab={name}
              onClick={() => {
                setFailed(false);
                setTab(name);
              }}
              className={`rounded-md px-3 py-1.5 text-sm ${
                tab === name ? "bg-surface-muted font-semibold text-fg" : "text-fg-muted"
              }`}
            >
              {name === "credit_notes" && gated
                ? fm(ilm.tabGated)
                : fm(ilm.tab, { tab: name, count: count(name) })}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm text-fg">
          <span className="sr-only">{fm(ilm.search)}</span>
          <Input
            type="search"
            value={text}
            placeholder={fm(ilm.search)}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
      </div>
      <div role="tabpanel" id={`${ids}-panel`} aria-labelledby={`${ids}-tab-${tab}`}>
        {body}
      </div>
    </div>
  );
}
