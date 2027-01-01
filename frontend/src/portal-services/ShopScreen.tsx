"use client";

/**
 * The portal's services shop (P-03-T09, wireframe p03-620): per practice serving the organisation,
 * its portal-visible services on the O-01 client card (the same component the practice previews),
 * the tax note, then "Your purchases" with their status. Buy opens the service's detail (quote and
 * checkout). Gated states (P-03-T11) are explicit: see `ShopGates`.
 */
import { formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { ServiceCard, type ServiceCardData } from "@/practice-services/ServiceCard";

import {
  getPurchases,
  getShop,
  purchaseHref,
  serviceHref,
  type Purchase,
  type Shop,
  type ShopService,
} from "./api";
import { m } from "./messages";
import { BillsNoticePanel, CannotBuy, NotOnboarded, ShopRefused } from "./ShopGates";

export function cardFromShop(service: ShopService, practiceName: string): ServiceCardData {
  return {
    name: service.name,
    description: service.description,
    practiceName,
    billingType: service.billing_type,
    unitLabel: service.unit_label,
    amount: service.quote.subtotal,
    currency: service.quote.currency,
    taxed: Number(service.quote.tax_total) > 0,
    archived: false,
  };
}

export function PurchasesTable({ org, rows }: Readonly<{ org: string; rows: Purchase[] }>) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  if (!rows.length) return <p className="n9-none">{t(m.noPurchases)}</p>;
  return (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-fg-muted">
            <th scope="col">{t(m.colDate)}</th>
            <th scope="col">{t(m.colService)}</th>
            <th scope="col" className="text-right">
              {t(m.colTotal)}
            </th>
            <th scope="col">{t(m.colStatus)}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-t border-border">
              <td>{row.created_at.slice(0, 10)}</td>
              <td>
                <Link className="underline" href={purchaseHref(org, row.id)}>
                  {row.service.name}
                </Link>
              </td>
              <td className="text-right tabular-nums">
                {formatMoney(row.total, { locale, currency: row.currency })}
              </td>
              <td>
                {row.engagement
                  ? t(m.statusWithEngagement, {
                      status: row.status_label,
                      engagement: row.engagement.number,
                    })
                  : row.status_label}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ShopScreen({ org }: Readonly<{ org: string }>) {
  const t = useFormatMessage();
  const router = useRouter();
  const [shop, setShop] = useState<Shop | null>(null);
  const [status, setStatus] = useState(0);
  const [purchases, setPurchases] = useState<Purchase[]>([]);

  useEffect(() => {
    let live = true;
    void getShop(org).then((answer) => {
      if (!live) return;
      setStatus(answer.status);
      if (answer.status === 200) setShop(answer.body);
    });
    void getPurchases(org).then((answer) => {
      if (live && answer.status === 200) setPurchases(answer.body.purchases);
    });
    return () => {
      live = false;
    };
  }, [org]);

  if (status === 0) return <p role="status">{t(m.loading)}</p>;
  if (status === 403 || status === 402) return <ShopRefused status={status} />;
  if (!shop) return <p role="alert">{t(m.loadError)}</p>;
  return (
    <div className="flex flex-col gap-6" data-portal-shop="">
      <h1 className="page-title">{t(m.title)}</h1>
      {shop.practices.length === 0 ? (
        <p className="n9-none" data-size="page">
          {t(m.empty)}
        </p>
      ) : null}
      {shop.practices.map((practice) => (
        <section
          key={practice.id}
          aria-labelledby={`practice-${practice.id}`}
          className="flex flex-col gap-3"
        >
          <h2 id={`practice-${practice.id}`} className="text-lg font-bold">
            {t(m.fromPractice, { practice: practice.name })}
          </h2>
          <p className="text-sm text-fg-muted">{t(m.intro, { practice: practice.name })}</p>
          {practice.onboarded ? null : <NotOnboarded practice={practice.name} />}
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {practice.services.map((service) => (
              <li key={service.id}>
                <ServiceCard
                  data={cardFromShop(service, practice.name)}
                  onBuy={
                    practice.onboarded && shop.can_buy
                      ? () => router.push(serviceHref(org, service.id))
                      : undefined
                  }
                  blocked={practice.onboarded ? undefined : "contact"}
                />
              </li>
            ))}
          </ul>
        </section>
      ))}
      {shop.practices.length ? (
        <>
          <p className="rounded-md border border-border bg-surface-muted p-3 text-sm">
            {t(m.taxNote)}
          </p>
          {shop.can_buy ? null : <CannotBuy />}
          <BillsNoticePanel org={org} notice={shop.bills} />
        </>
      ) : null}
      <section aria-labelledby="your-purchases" className="flex flex-col gap-2">
        <h2 id="your-purchases" className="text-lg font-bold">
          {t(m.purchases)}
        </h2>
        <PurchasesTable org={org} rows={purchases} />
      </section>
    </div>
  );
}
