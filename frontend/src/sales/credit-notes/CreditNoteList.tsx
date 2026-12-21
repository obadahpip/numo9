"use client";

/**
 * The credit notes of the invoices list's **Credit notes** tab (D-06-T10): number, customer, date,
 * the invoice it credits, total, what is left, status — newest first, searched with the list's
 * search. The tab's count is the `count` of this same request, so the tab and the rows agree.
 */
import { Badge, EmptyState, formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useId } from "react";

import { useFormatMessage } from "@/i18n";

import type { CreditNoteRow } from "./api";
import { cnm } from "./messages";

export function CreditNoteTable({ rows }: Readonly<{ rows: readonly CreditNoteRow[] }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  if (!rows.length) return <EmptyState title={fm(cnm.emptyTitle)} body={fm(cnm.emptyBody)} />;
  return (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table className="w-full text-sm" aria-labelledby={`${ids}-caption`} data-credit-note-list="">
        <caption id={`${ids}-caption`} className="sr-only">
          {fm(cnm.listCaption)}
        </caption>
        <thead>
          <tr className="text-xs text-fg-muted">
            <th scope="col" className="py-1 text-start">
              {fm(cnm.number)}
            </th>
            <th scope="col" className="py-1 text-start">
              {fm(cnm.customer)}
            </th>
            <th scope="col" className="py-1 text-start">
              {fm(cnm.date)}
            </th>
            <th scope="col" className="py-1 text-start">
              {fm(cnm.invoiceColumn)}
            </th>
            <th scope="col" className="py-1 text-end">
              {fm(cnm.total)}
            </th>
            <th scope="col" className="py-1 text-end">
              {fm(cnm.left)}
            </th>
            <th scope="col" className="py-1 text-start">
              {fm(cnm.statusColumn)}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-t border-border" data-credit-note-row={row.id}>
              <td className="py-2">
                <Link href={row.url} className="text-fg-link underline">
                  {row.number || fm(cnm.draftTitle)}
                </Link>
              </td>
              <td className="py-2">{row.customer.name}</td>
              <td className="py-2 tabular-nums">{formatDate(row.date, { locale })}</td>
              <td className="py-2">
                {row.invoice ? (
                  <Link href={row.invoice.url} className="text-fg-link underline">
                    {row.invoice.number}
                  </Link>
                ) : null}
              </td>
              <td className="py-2 text-end tabular-nums">{formatMoney(row.total, { locale })}</td>
              <td className="py-2 text-end tabular-nums">
                {formatMoney(row.remaining, { locale })}
              </td>
              <td className="py-2">
                <Badge tone={row.status === "draft" ? "neutral" : "danger"}>
                  {fm(cnm.status, { status: row.status })}
                </Badge>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
