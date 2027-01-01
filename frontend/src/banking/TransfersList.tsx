"use client";

/**
 * The transfers in and out of a bank account (F-06-T08), on its page: one transfer shows on
 * **both** accounts' pages (`GET bank-transfers?bank_account=` matches either side) — here as
 * money in ("From TD Chequing") or out ("To Petty Cash"), with its date, reference, journal and
 * a Voided badge.
 */
import { Badge, formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { transfersApi, type BankTransfer } from "./api";
import { tm } from "./transferMessages";

const TIME_ZONE = "America/Toronto";

export interface TransfersListProps {
  org: string;
  /** The bank account whose page this is. */
  account: string;
  /** Increment to read the list again (after a transfer is saved). */
  refreshKey?: number;
}

export function TransfersList({ org, account, refreshKey = 0 }: Readonly<TransfersListProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const headingId = useId();
  const [rows, setRows] = useState<BankTransfer[] | null>(null);

  useEffect(() => {
    let cancelled = false;
    void transfersApi
      .list(org, { bank_account: account })
      .then((result) => {
        if (cancelled) return;
        const found = result.status === 200 ? result.body.results : [];
        // only well-formed rows (a transfer has an amount and two sides)
        setRows(Array.isArray(found) ? found.filter((t) => typeof t?.amount === "string") : []);
      })
      .catch(() => {
        if (!cancelled) setRows([]);
      });
    return () => {
      cancelled = true;
    };
  }, [org, account, refreshKey]);

  const money = (transfer: BankTransfer) =>
    formatMoney(transfer.amount, { locale, currency: transfer.currency });

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2" data-transfers="">
      <h2 id={headingId} className="text-lg font-semibold text-fg">
        {fm(tm.listTitle)}
      </h2>
      {rows === null ? null : rows.length === 0 ? (
        <p className="n9-none" data-size="page">
          {fm(tm.listEmpty)}
        </p>
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" aria-labelledby={headingId}>
            <thead>
              <tr className="border-b border-border text-start text-xs text-fg-muted">
                <th scope="col" className="py-1.5 text-start font-medium">
                  {fm(tm.colDate)}
                </th>
                <th scope="col" className="py-1.5 text-start font-medium">
                  {fm(tm.colDirection)}
                </th>
                <th scope="col" className="py-1.5 text-start font-medium">
                  {fm(tm.colReference)}
                </th>
                <th scope="col" className="py-1.5 text-end font-medium">
                  {fm(tm.colIn)}
                </th>
                <th scope="col" className="py-1.5 text-end font-medium">
                  {fm(tm.colOut)}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((transfer) => {
                const incoming = transfer.to_account?.id === account;
                const other = incoming ? transfer.from_account : transfer.to_account;
                const voided = transfer.status === "voided";
                return (
                  <tr
                    key={transfer.id}
                    className="border-b border-border"
                    data-transfer={transfer.id}
                    data-direction={incoming ? "in" : "out"}
                  >
                    <td className="py-1.5">
                      {formatDate(transfer.date, { locale, timeZone: TIME_ZONE })}
                    </td>
                    <td className="py-1.5">
                      {other ? (
                        <Link href={`/o/${org}/banking/${other.id}`} className="underline">
                          {fm(incoming ? tm.fromAccount : tm.toAccount, { name: other.name })}
                        </Link>
                      ) : null}
                      {voided ? (
                        <Badge tone="warning" className="ms-2">
                          {fm(tm.voided)}
                        </Badge>
                      ) : null}
                    </td>
                    <td className="py-1.5">
                      {transfer.journal ? (
                        <Link
                          href={`/o/${org}/accounting/journals/${transfer.journal.id}`}
                          className="underline"
                        >
                          {transfer.reference || transfer.journal.number}
                        </Link>
                      ) : (
                        transfer.reference
                      )}
                    </td>
                    <td className="py-1.5 text-end tabular-nums">
                      {incoming ? money(transfer) : ""}
                    </td>
                    <td className="py-1.5 text-end tabular-nums">
                      {incoming ? "" : money(transfer)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
