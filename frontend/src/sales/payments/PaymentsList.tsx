"use client";

/** Payments received (D-05-T09), `/o/:org/sales/payments`: each payment with its customer, date,
 * reference, bank account, amount, what it kept as a credit and its status; links to Receive
 * payment and to the customer credits. */
import {
  Badge,
  EmptyState,
  ErrorState,
  Skeleton,
  formatDate,
  formatMoney,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  customerCreditsUrl,
  paymentsApi,
  paymentsUrl,
  receivePaymentUrl,
  type PaymentList,
} from "./api";
import { pm } from "./messages";

const linkButton = "rounded-md border border-border px-3 py-2 text-sm font-semibold text-fg";

export function PaymentsList({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [page, setPage] = useState<PaymentList | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(() => {
    setFailed(false);
    return paymentsApi
      .list(org)
      .then((r) => (r.status === 200 ? setPage(r.body) : setFailed(true)))
      .catch(() => setFailed(true));
  }, [org]);
  useEffect(() => {
    void load();
  }, [load]);
  return (
    <div className="flex flex-col gap-5" data-payments-list="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id={`${ids}-title`} className="text-2xl font-semibold tracking-tight text-fg">
          {fm(pm.listTitle)}
        </h1>
        <div className="flex gap-2">
          <Link href={customerCreditsUrl(org)} className={linkButton}>
            {fm(pm.creditsLink)}
          </Link>
          <Link href={receivePaymentUrl(org)} className={linkButton}>
            {fm(pm.receive)}
          </Link>
        </div>
      </div>
      {failed ? (
        <ErrorState
          title={fm(pm.listFailed)}
          retryLabel={fm(pm.retry)}
          onRetry={() => void load()}
        />
      ) : page === null ? (
        <Skeleton className="h-48" />
      ) : page.results.length === 0 ? (
        <EmptyState title={fm(pm.emptyTitle)} body={fm(pm.emptyBody)} />
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" aria-labelledby={`${ids}-title`}>
            <thead>
              <tr className="text-xs text-fg-muted">
                <th scope="col" className="py-1 text-start">
                  {fm(pm.colDate)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pm.colCustomer)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pm.colReference)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pm.colBank)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(pm.colAmount)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(pm.colCredit)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pm.colStatus)}
                </th>
              </tr>
            </thead>
            <tbody>
              {page.results.map((item) => (
                <tr key={item.id} className="border-t border-border" data-payment={item.id}>
                  <td className="py-2 tabular-nums">
                    <Link href={paymentsUrl(org, item.id)} className="text-fg-link underline">
                      {formatDate(item.date, { locale })}
                    </Link>
                  </td>
                  <td className="py-2">{item.customer.name}</td>
                  <td className="py-2">{item.reference}</td>
                  <td className="py-2">{item.bank_account.name}</td>
                  <td className="py-2 text-end tabular-nums">
                    {formatMoney(item.amount, { locale })}
                  </td>
                  <td className="py-2 text-end tabular-nums">
                    {formatMoney(item.credit, { locale })}
                  </td>
                  <td className="py-2">
                    <Badge tone={item.status === "void" ? "neutral" : "success"}>
                      {fm(pm.status, { status: item.status })}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
