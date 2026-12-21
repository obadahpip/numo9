"use client";

/**
 * One invoice version as issued (O-05-T06, wireframe o05-642): the current one, or a superseded
 * one — **read-only**, a "Superseded" watermark across it, a notice naming the version that
 * replaced it and a link to the current one. The version list marks the current version.
 */
import { ErrorState, formatDate, formatMoney, Skeleton, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { RevisedBadge } from "@/sales/invoices/revisions/RevisedBadge";

import { isGate, portalApi, type GateBody, type PortalInvoiceVersion } from "../api";
import { PortalGate } from "../PortalGate";
import { portalHref } from "../nav";
import { usePortal } from "../PortalShell";
import { pm } from "./messages";

export function InvoiceVersion({ id, revision }: { id: string; revision?: number }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { org } = usePortal();
  const [data, setData] = useState<PortalInvoiceVersion | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "missing" | "failed">("loading");
  const [gate, setGate] = useState<GateBody | null>(null);

  const load = useCallback(() => {
    setState("loading");
    void portalApi.invoice(org, id, revision).then((answer) => {
      if (isGate(answer.status, answer.body)) return setGate(answer.body);
      if (answer.status === 404) return setState("missing");
      if (answer.status !== 200) return setState("failed");
      setData(answer.body);
      setState("ready");
    });
  }, [org, id, revision]);
  useEffect(load, [load]);

  const base = portalHref(org, `money/invoices/${id}`);
  const back = (
    <Link href={portalHref(org, "money")} className="text-sm underline">
      {fm(pm.back)}
    </Link>
  );
  if (gate) return <PortalGate gate={gate} />;
  if (state === "missing") {
    return (
      <div className="flex flex-col gap-3">
        {back}
        <p role="alert">{fm(pm.notFound)}</p>
      </div>
    );
  }
  if (state === "failed") {
    return <ErrorState title={fm(pm.loadFailed)} retryLabel={fm(pm.retry)} onRetry={load} />;
  }
  if (data === null) {
    return (
      <div aria-busy="true">
        <p role="status" className="sr-only">
          {fm(pm.loading)}
        </p>
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }
  const money = (value: string | null) =>
    value === null ? "" : formatMoney(value, { locale, currency: data.currency });
  return (
    <div className="flex flex-col gap-4" data-invoice-version={data.revision}>
      {back}
      <header className="flex flex-col gap-1">
        <h2 className="flex flex-wrap items-center gap-2 text-xl font-bold">
          {data.number}
          {data.current ? <RevisedBadge revision={data.revision} /> : null}
        </h2>
        <p className="text-sm text-fg-muted">
          {data.issued_on
            ? fm(pm.issued, {
                date: formatDate(data.issued_on, { locale }),
                customer: data.customer,
              })
            : fm(pm.issuedNoDate, { customer: data.customer })}
        </p>
        {data.reason && data.revision > 0 ? (
          <p className="text-sm">{fm(pm.reason, { reason: data.reason })}</p>
        ) : null}
      </header>
      {data.superseded ? (
        <div
          role="note"
          className="flex flex-col gap-1 rounded-md border border-border-strong bg-surface-warning-subtle p-3 text-sm"
          data-superseded-notice=""
        >
          <p>{fm(pm.supersededNotice, { number: data.replaced_by ?? data.current_number })}</p>
          <Link href={base} className="font-medium underline">
            {fm(pm.openCurrent, { number: data.current_number })}
          </Link>
        </div>
      ) : null}
      <article
        className="relative overflow-hidden rounded-lg border border-border bg-surface p-4"
        data-readonly={data.superseded ? "" : undefined}
      >
        {data.superseded ? (
          <span
            aria-hidden="true"
            data-watermark=""
            className="pointer-events-none absolute inset-0 flex -rotate-12 select-none items-center justify-center text-5xl font-extrabold uppercase tracking-widest text-fg-muted opacity-20 md:text-7xl"
          >
            {fm(pm.watermark)}
          </span>
        ) : null}
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-fg-muted">
                <th scope="col" className="py-1">
                  {fm(pm.lineDescription)}
                </th>
                <th scope="col" className="text-right">
                  {fm(pm.lineQuantity)}
                </th>
                <th scope="col" className="text-right">
                  {fm(pm.lineAmount)}
                </th>
              </tr>
            </thead>
            <tbody>
              {data.lines.map((line, index) => (
                <tr key={index} className="border-t border-border">
                  <td className="py-1">{line.description}</td>
                  <td className="text-right tabular-nums">{line.quantity}</td>
                  <td className="text-right tabular-nums">{money(line.amount)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              {data.subtotal !== null ? (
                <tr className="border-t border-border">
                  <th scope="row" colSpan={2} className="py-1 text-right font-normal">
                    {fm(pm.subtotal)}
                  </th>
                  <td className="text-right tabular-nums">{money(data.subtotal)}</td>
                </tr>
              ) : null}
              {data.taxes.map((tax) => (
                <tr key={tax.name}>
                  <th scope="row" colSpan={2} className="py-1 text-right font-normal">
                    {tax.name}
                  </th>
                  <td className="text-right tabular-nums">{money(tax.amount)}</td>
                </tr>
              ))}
              <tr className="border-t border-border-strong font-semibold">
                <th scope="row" colSpan={2} className="py-1 text-right">
                  {fm(pm.total)}
                </th>
                <td className="text-right tabular-nums">{money(data.total)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </article>
      {data.revisions.length > 1 ? (
        <section aria-labelledby="invoice-versions" className="flex flex-col gap-2">
          <h3 id="invoice-versions" className="font-semibold">
            {fm(pm.versions)}
          </h3>
          <ul className="flex flex-col gap-1">
            {data.revisions.map((item) => (
              <li key={item.revision}>
                <Link
                  href={item.current ? base : `${base}?revision=${item.revision}`}
                  aria-current={item.revision === data.revision ? "page" : undefined}
                  className="underline"
                >
                  {item.current ? fm(pm.versionCurrent, { number: item.number }) : item.number}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
