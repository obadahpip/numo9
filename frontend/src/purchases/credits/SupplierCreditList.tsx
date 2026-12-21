"use client";

/** Supplier credits list (E-03-T09), `/o/:org/purchases/supplier-credits`: each credit with its
 * supplier, date, total, what is left and its status; a link to a new one. */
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

import { supplierCreditsApi, supplierCreditUrl, type CreditList } from "./api";
import { scm } from "./messages";

export function SupplierCreditList({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [page, setPage] = useState<CreditList | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(() => {
    setFailed(false);
    return supplierCreditsApi
      .list(org)
      .then((r) => (r.status === 200 ? setPage(r.body) : setFailed(true)))
      .catch(() => setFailed(true));
  }, [org]);
  useEffect(() => {
    void load();
  }, [load]);
  return (
    <div className="flex flex-col gap-5" data-supplier-credit-list="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id={`${ids}-title`} className="text-2xl font-semibold tracking-tight text-fg">
          {fm(scm.listTitle)}
        </h1>
        <Link
          href={`${supplierCreditUrl(org)}/new`}
          className="inline-flex min-h-touch-target items-center justify-center gap-2 rounded-md border px-4 text-sm font-semibold whitespace-nowrap transition-colors lg:pointer-fine:min-h-control-md border-transparent bg-surface-accent text-fg-on-accent hover:bg-surface-accent-hover"
        >
          {fm(scm.add)}
        </Link>
      </div>
      {failed ? (
        <ErrorState
          title={fm(scm.listFailed)}
          retryLabel={fm(scm.retry)}
          onRetry={() => void load()}
        />
      ) : page === null ? (
        <Skeleton className="h-48" />
      ) : page.results.length === 0 ? (
        <EmptyState title={fm(scm.emptyTitle)} body={fm(scm.emptyBody)} />
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" aria-labelledby={`${ids}-title`}>
            <thead>
              <tr className="text-xs text-fg-muted">
                <th scope="col" className="py-1 text-start">
                  {fm(scm.supplierReference)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(scm.supplier)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(scm.date)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(scm.total)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(scm.left)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(scm.statusColumn)}
                </th>
              </tr>
            </thead>
            <tbody>
              {page.results.map((item) => (
                <tr key={item.id} className="border-t border-border" data-credit={item.id}>
                  <td className="py-2">
                    <Link
                      href={supplierCreditUrl(org, item.id)}
                      className="font-medium text-fg-link underline"
                    >
                      {item.supplier_reference || fm(scm.untitled)}
                    </Link>
                  </td>
                  <td className="py-2">{item.supplier.name}</td>
                  <td className="py-2 tabular-nums">{formatDate(item.date, { locale })}</td>
                  <td className="py-2 text-end tabular-nums">
                    {formatMoney(item.total, { locale })}
                  </td>
                  <td className="py-2 text-end tabular-nums">
                    {formatMoney(item.remaining, { locale })}
                  </td>
                  <td className="py-2">
                    <Badge tone={item.status === "draft" ? "neutral" : "success"}>
                      {fm(scm.status, { status: item.status })}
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
