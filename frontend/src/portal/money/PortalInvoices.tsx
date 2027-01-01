"use client";

/**
 * The portal's invoices (O-05-T06, wireframe o05-642): every issued invoice at its **current
 * revision** — the number it is known by now with the D-03b `RevisedBadge` and "Revised → 101-1"
 * — the earlier versions as links (read-only views with the watermark), customer, due date,
 * total, what is still owed, status, and "Copy pay link" where the person may share one (P-02: a
 * new link is created — its URL is answered once — and copied). Cards on phones, a table from md.
 */
import {
  BUTTON_BASE,
  EmptyState,
  ErrorState,
  formatDate,
  formatMoney,
  Skeleton,
  type AppLocale,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { RevisedBadge } from "@/sales/invoices/revisions/RevisedBadge";

import { failureText, isGate, portalApi, type GateBody, type PortalInvoiceRow } from "../api";
import { portalHref } from "../nav";
import { PortalGate } from "../PortalGate";
import { usePortal } from "../PortalShell";
import { pm } from "./messages";

async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

function InvoiceNumber({ org, row }: { org: string; row: PortalInvoiceRow }) {
  const fm = useFormatMessage();
  const base = portalHref(org, `money/invoices/${row.id}`);
  return (
    <div className="flex flex-col gap-1">
      <span className="flex flex-wrap items-center gap-2">
        <Link
          href={base}
          className="font-semibold underline"
          aria-label={fm(pm.open, { number: row.number })}
        >
          {row.number}
        </Link>
        <RevisedBadge revision={row.revision} />
      </span>
      {row.revised ? (
        <span className="text-sm text-fg-muted">
          {row.superseded.map((old) => (
            <Link
              key={old.revision}
              href={`${base}?revision=${old.revision}`}
              className="mr-2 underline"
            >
              {fm(pm.earlier, { number: old.number })}
            </Link>
          ))}
          <span data-revised-to="">{fm(pm.revisedTo, { number: row.number })}</span>
        </span>
      ) : null}
    </div>
  );
}

export function PortalInvoices() {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { org } = usePortal();
  const [rows, setRows] = useState<PortalInvoiceRow[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState("");
  const [gate, setGate] = useState<GateBody | null>(null);

  const load = useCallback(() => {
    setFailed(false);
    void portalApi.invoices(org).then((answer) => {
      if (isGate(answer.status, answer.body)) return setGate(answer.body);
      if (answer.status !== 200) return setFailed(true);
      setRows(answer.body.invoices);
    });
  }, [org]);
  useEffect(load, [load]);

  async function share(row: PortalInvoiceRow) {
    setBusy(row.id);
    const answer = await portalApi.payLink(org, row.id);
    setBusy("");
    const url = answer.status === 201 ? answer.body.url : undefined;
    if (!url) {
      setStatus(failureText(answer.body) ?? fm(pm.copyFailed));
      return;
    }
    setStatus(
      (await copy(url))
        ? fm(pm.copied, { number: row.number })
        : fm(pm.copyShown, { number: row.number, url }),
    );
  }

  const money = (value: string | null, currency: string) =>
    value === null ? "" : formatMoney(value, { locale, currency });
  const date = (value: string | null) => (value ? formatDate(value, { locale }) : "");

  if (gate) return <PortalGate gate={gate} />;
  if (failed) {
    return <ErrorState title={fm(pm.loadFailed)} retryLabel={fm(pm.retry)} onRetry={load} />;
  }
  if (rows === null) {
    return (
      <div aria-busy="true">
        <p role="status" className="sr-only">
          {fm(pm.loading)}
        </p>
        <Skeleton className="h-24 w-full" />
      </div>
    );
  }
  return (
    <section className="flex flex-col gap-3" aria-labelledby="portal-invoices">
      <h2 id="portal-invoices" className="text-lg font-semibold">
        {fm(pm.tabInvoices)}
      </h2>
      <p className="text-sm text-fg-muted">{fm(pm.invoicesIntro)}</p>
      <p role="status" className="text-sm" data-pay-link-status="">
        {status}
      </p>
      {rows.length === 0 ? (
        <EmptyState
          title={fm(pm.noInvoices)}
          body={fm(pm.noInvoicesBody)}
          illustration="documents"
          headingLevel={3}
        />
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm">
            <thead className="sr-only md:not-sr-only">
              <tr className="text-left text-fg-muted">
                <th scope="col" className="py-2">
                  {fm(pm.colNumber)}
                </th>
                <th scope="col">{fm(pm.colCustomer)}</th>
                <th scope="col">{fm(pm.colDue)}</th>
                <th scope="col" className="text-right">
                  {fm(pm.colTotal)}
                </th>
                <th scope="col" className="text-right">
                  {fm(pm.colOwing)}
                </th>
                <th scope="col" className="md:ps-8">
                  {fm(pm.colStatus)}
                </th>
                <td />
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr
                  key={row.id}
                  data-invoice={row.id}
                  className="flex flex-col gap-1 border-t border-border py-3 md:table-row"
                >
                  <td className="md:py-3">
                    <InvoiceNumber org={org} row={row} />
                  </td>
                  <td>{row.customer}</td>
                  <td>{date(row.due_date)}</td>
                  <td className="tabular-nums md:text-right">{money(row.total, row.currency)}</td>
                  <td className="tabular-nums md:text-right">
                    {money(row.amount_due, row.currency)}
                  </td>
                  <td className="md:ps-8">{row.status_label}</td>
                  <td className="md:text-right">
                    {row.can_share_link ? (
                      <button
                        type="button"
                        disabled={busy === row.id}
                        onClick={() => void share(row)}
                        className={`${BUTTON_BASE} min-h-touch-target border border-border-strong px-3 text-sm`}
                      >
                        {fm(pm.copyLink)}
                      </button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
