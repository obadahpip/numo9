"use client";

/** Payment batches list (E-06-T12), `/o/:org/purchases/payment-batches`: each batch with its
 * method, payment date, bank account, total and status; links to the batch builder and the
 * cheque register. */
import {
  Badge,
  EmptyState,
  ErrorState,
  Skeleton,
  formatDate,
  formatMoney,
  type AppLocale,
  type BadgeTone,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  batchUrl,
  chequesUrl,
  paymentsApi,
  type BatchRow,
  type BatchStatus,
  type Page,
} from "./api";
import { pbm } from "./messages";

export const BATCH_TONES: Record<BatchStatus, BadgeTone> = {
  draft: "neutral",
  generated: "info",
  sent: "warning",
  confirmed: "success",
  cancelled: "danger",
};

export function BatchList({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [page, setPage] = useState<Page<BatchRow, BatchStatus> | null>(null);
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
    <div className="flex flex-col gap-5" data-batch-list="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id={`${ids}-title`} className="text-2xl font-semibold tracking-tight text-fg">
          {fm(pbm.listTitle)}
        </h1>
        <div className="flex gap-2">
          <Link
            href={chequesUrl(org)}
            className="inline-flex min-h-touch-target items-center justify-center gap-2 rounded-md border px-4 text-sm font-semibold whitespace-nowrap transition-colors lg:pointer-fine:min-h-control-md border-border-strong bg-surface text-fg hover:bg-surface-muted"
          >
            {fm(pbm.registerLink)}
          </Link>
          <Link
            href={`${batchUrl(org)}/new`}
            className="inline-flex min-h-touch-target items-center justify-center gap-2 rounded-md border px-4 text-sm font-semibold whitespace-nowrap transition-colors lg:pointer-fine:min-h-control-md border-transparent bg-surface-accent text-fg-on-accent hover:bg-surface-accent-hover"
          >
            {fm(pbm.add)}
          </Link>
        </div>
      </div>
      {failed ? (
        <ErrorState
          title={fm(pbm.listFailed)}
          retryLabel={fm(pbm.retry)}
          onRetry={() => void load()}
        />
      ) : page === null ? (
        <Skeleton className="h-48" />
      ) : page.results.length === 0 ? (
        <EmptyState title={fm(pbm.emptyTitle)} body={fm(pbm.emptyBody)} />
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" aria-labelledby={`${ids}-title`}>
            <thead>
              <tr className="text-xs text-fg-muted">
                <th scope="col" className="py-1 text-start">
                  {fm(pbm.paymentDate)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pbm.methodLabel)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pbm.bankAccount)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pbm.reference)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(pbm.total)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pbm.statusColumn)}
                </th>
              </tr>
            </thead>
            <tbody>
              {page.results.map((item) => (
                <tr key={item.id} className="border-t border-border" data-batch={item.id}>
                  <td className="py-2">
                    <Link
                      href={batchUrl(org, item.id)}
                      className="font-medium text-fg-link underline"
                    >
                      {formatDate(item.payment_date, { locale })}
                    </Link>
                  </td>
                  <td className="py-2">{fm(pbm.method, { method: item.method })}</td>
                  <td className="py-2">{item.bank_account.name}</td>
                  <td className="py-2">{item.reference}</td>
                  <td className="py-2 text-end tabular-nums">
                    {formatMoney(item.total, { locale })}
                  </td>
                  <td className="py-2">
                    <Badge tone={BATCH_TONES[item.status]}>
                      {fm(pbm.status, { status: item.status })}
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
