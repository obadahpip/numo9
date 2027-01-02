"use client";

/**
 * The practice's service sales (P-03-T10, wireframe p03-623): one row per purchase the records
 * hold — date, client, service, total, status — with links to the practice's invoice (when the
 * person may open the billing organisation), the engagement and the client's bill (only for people
 * who may open that client). A status filter; the list reads Numo9 only, never Stripe.
 */
import { formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";
import type { PurchaseStatus } from "@/portal-services/api";

import { getSales, type Sale, type Sales } from "./api";
import { m } from "./messages";

const STATUSES: { value: PurchaseStatus; label: (typeof m)[keyof typeof m] }[] = [
  { value: "fulfilled", label: m.statusFulfilled },
  { value: "processing", label: m.statusProcessing },
  { value: "open", label: m.statusOpen },
  { value: "failed", label: m.statusFailed },
  { value: "expired", label: m.statusExpired },
];

function Linked({ text, href }: Readonly<{ text: string; href: string | null }>) {
  return href ? (
    <Link className="underline" href={href}>
      {text}
    </Link>
  ) : (
    <>{text}</>
  );
}

export function SalesScreen({ practice }: Readonly<{ practice: string }>) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [status, setStatus] = useState("");
  const [data, setData] = useState<Sales | null>(null);
  const [code, setCode] = useState(0);

  useEffect(() => {
    let live = true;
    void getSales(practice, status).then((answer) => {
      if (!live) return;
      setCode(answer.status);
      setData(answer.status === 200 ? answer.body : null);
    });
    return () => {
      live = false;
    };
  }, [practice, status]);

  const bill = (sale: Sale) => {
    if (sale.bill.outcome === "disabled") return t(m.billDisabled);
    if (sale.bill.outcome === "no_accounting") return t(m.billNoAccounting);
    if (sale.bill.outcome === "recorded")
      return <Linked text={sale.bill.number || t(m.billRecorded)} href={sale.bill.href} />;
    return t(m.none);
  };

  return (
    <div className="flex flex-col gap-4" data-service-sales="">
      <h1 className="page-title">{t(m.title)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{t(m.intro)}</p>
      <label className="flex max-w-xs flex-col gap-1 text-sm">
        {t(m.statusFilter)}
        <select
          className="rounded-md border border-border px-2 py-1"
          value={status}
          onChange={(event) => setStatus(event.target.value)}
        >
          <option value="">{t(m.allStatuses)}</option>
          {STATUSES.map((option) => (
            <option key={option.value} value={option.value}>
              {t(option.label)}
            </option>
          ))}
        </select>
      </label>
      {code === 0 ? <p role="status">{t(m.loading)}</p> : null}
      {code !== 0 && !data ? <p role="alert">{t(m.loadError)}</p> : null}
      {data && data.count === 0 ? (
        <p className="n9-none" data-size="page">
          {t(m.empty)}
        </p>
      ) : null}
      {data && data.count > 0 ? (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-fg-muted">
                <th scope="col">{t(m.colDate)}</th>
                <th scope="col">{t(m.colClient)}</th>
                <th scope="col">{t(m.colService)}</th>
                <th scope="col" className="text-right">
                  {t(m.colTotal)}
                </th>
                <th scope="col">{t(m.colStatus)}</th>
                <th scope="col">{t(m.colInvoice)}</th>
                <th scope="col">{t(m.colEngagement)}</th>
                <th scope="col">{t(m.colBill)}</th>
              </tr>
            </thead>
            <tbody>
              {data.sales.map((sale) => (
                <tr key={sale.id} className="border-t border-border" data-sale={sale.id}>
                  <td>{sale.created_at.slice(0, 10)}</td>
                  <td>{sale.organisation.name}</td>
                  <td>{sale.service.name}</td>
                  <td className="text-right tabular-nums">
                    {formatMoney(sale.total, { locale, currency: sale.currency })}
                  </td>
                  <td>{sale.status_label}</td>
                  <td>
                    {sale.invoice ? (
                      <Linked text={sale.invoice.number} href={sale.invoice.href} />
                    ) : (
                      t(m.none)
                    )}
                  </td>
                  <td>
                    {sale.engagement ? (
                      <Linked text={sale.engagement.number} href={sale.engagement.href} />
                    ) : (
                      t(m.none)
                    )}
                  </td>
                  <td>{bill(sale)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
