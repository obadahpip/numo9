"use client";

/**
 * The subscription & package panel (O-05-T09, wireframe o05-642; gap 41 — the package is
 * visible): package name with the founding badge, the state in words (trial days left, active,
 * payment failed, read-only), renewal or end date and price, a scheduled change, every product
 * with Included / Not included / Read-only — the packages that include it — and its features
 * (expandable), the Numo9 invoices with their PDF, "Compare packages". The figures are the U-03
 * resolution and the U-04 billing overview (`GET o/<org>/portal/account`).
 */
import {
  Badge,
  ErrorState,
  ExplainPanel,
  formatDate,
  formatMoney,
  formatFoundingNumber,
  FoundingBadge,
  Skeleton,
  type AppLocale,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage, type FormatMessage } from "@/i18n";

import { portalApi, type MatrixProduct, type PortalAccount } from "../api";
import { usePortal } from "../PortalShell";
import { pa } from "./messages";

function stateText(data: PortalAccount, fm: FormatMessage, locale: AppLocale): string {
  const e = data.entitlements;
  if (e.mode === "read_only") return fm(pa.stateReadOnly);
  if (e.reason === "trialing" && e.trial_days_left !== null) {
    return fm(pa.stateTrial, { days: e.trial_days_left });
  }
  if (e.reason === "past_due" && e.grace_until) {
    return fm(pa.statePastDue, { date: formatDate(new Date(e.grace_until), { locale }) });
  }
  if (e.reason === "demo") return fm(pa.stateDemo);
  return fm(pa.stateActive);
}

function Product({ product }: { product: MatrixProduct }) {
  const fm = useFormatMessage();
  const status = product.included
    ? product.kind === "free_set"
      ? fm(pa.freeSet)
      : fm(pa.included)
    : product.read_only
      ? fm(pa.readOnlyProduct)
      : fm(pa.notIncluded);
  return (
    <li
      className="flex flex-col gap-1 border-t border-border py-3"
      data-product={product.code}
      data-included={product.included ? "true" : "false"}
    >
      <p className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-semibold">{product.name}</span>
        <Badge tone={product.included ? "success" : product.read_only ? "warning" : "neutral"}>
          {status}
        </Badge>
      </p>
      {!product.included && product.packages.length ? (
        <p className="text-sm text-fg-muted">
          {fm(pa.inPackages, { packages: product.packages.map((p) => p.name).join(", ") })}
        </p>
      ) : null}
      {product.features.length ? (
        <details>
          <summary className="min-h-touch-target cursor-pointer py-2 text-sm underline">
            {fm(pa.featuresOf, { product: product.name })}
          </summary>
          <ul className="flex flex-col gap-1 pl-4 text-sm">
            {product.features.map((feature) => (
              <li
                key={feature.key}
                data-feature={feature.key}
                className={feature.included ? "" : "text-fg-muted"}
              >
                {fm(feature.included ? pa.featureYes : pa.featureNo, {
                  feature: feature.description,
                })}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </li>
  );
}

export function PortalPackage() {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { org } = usePortal();
  const [data, setData] = useState<PortalAccount | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "forbidden" | "failed">("loading");

  const load = useCallback(() => {
    setState("loading");
    void portalApi.account(org).then((answer) => {
      if (answer.status === 403) return setState("forbidden");
      if (answer.status !== 200) return setState("failed");
      setData(answer.body);
      setState("ready");
    });
  }, [org]);
  useEffect(load, [load]);

  if (state === "forbidden") {
    return (
      <ExplainPanel kind="permission" title={fm(pa.forbiddenTitle)} body={fm(pa.forbiddenBody)} />
    );
  }
  if (state === "failed") {
    return <ErrorState title={fm(pa.loadFailed)} retryLabel={fm(pa.retry)} onRetry={load} />;
  }
  if (data === null) {
    return (
      <div aria-busy="true">
        <p role="status" className="sr-only">
          {fm(pa.loading)}
        </p>
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }
  const sub = data.subscription;
  const date = (iso: string) => formatDate(new Date(iso), { locale });
  const price =
    sub?.amount_cents != null
      ? fm(sub.interval === "year" ? pa.priceYear : pa.priceMonth, {
          amount: formatMoney((sub.amount_cents / 100).toFixed(2), { locale }),
        })
      : null;
  const end = sub?.current_period_end ? date(sub.current_period_end) : "";
  const when =
    data.entitlements.reason === "trialing"
      ? fm(pa.trialEnds, { date: end })
      : sub?.cancel_at_period_end
        ? fm(pa.ends, { date: end })
        : fm(pa.renews, { date: end });
  return (
    <div className="flex flex-col gap-6" data-portal-package={data.entitlements.package ?? ""}>
      <section
        aria-labelledby="package-title"
        className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-4"
      >
        <h2 id="package-title" className="text-sm font-medium text-fg-muted">
          {fm(pa.packageTitle)}
        </h2>
        <p className="flex flex-wrap items-center gap-2 text-xl font-bold">
          {data.entitlements.package_name ?? fm(pa.noPackage)}
          {data.founding ? (
            <FoundingBadge
              slot={data.founding.slot}
              label={fm(pa.founding, { number: formatFoundingNumber(data.founding.slot) })}
              description={fm(pa.foundingHelp)}
            />
          ) : null}
        </p>
        <p data-package-state="">{stateText(data, fm, locale)}</p>
        {sub?.current_period_end ? (
          <p className="text-sm">{price ? fm(pa.whenPrice, { when, price }) : when}</p>
        ) : null}
        {data.pending_change ? (
          <p className="text-sm">
            {fm(pa.nextChange, {
              package: data.pending_change.package.name,
              date: date(data.pending_change.effective_at),
            })}
          </p>
        ) : null}
        <p className="flex flex-wrap gap-4 text-sm">
          <a href={data.compare_href} className="font-medium underline">
            {fm(pa.compare)}
          </a>
          <Link href={`/o/${org}/settings/subscription`} className="underline">
            {fm(pa.manage)}
          </Link>
        </p>
      </section>
      <section aria-labelledby="package-products">
        <h2 id="package-products" className="text-lg font-semibold">
          {fm(pa.productsTitle)}
        </h2>
        <ul>
          {data.matrix.map((product) => (
            <Product key={product.code} product={product} />
          ))}
        </ul>
      </section>
      <section aria-labelledby="package-invoices" className="flex flex-col gap-2">
        <h2 id="package-invoices" className="text-lg font-semibold">
          {fm(pa.invoicesTitle)}
        </h2>
        {data.invoices.length ? (
          <ul className="flex flex-col gap-2">
            {data.invoices.map((invoice) => (
              <li key={invoice.id} className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  {fm(pa.invoiceRow, {
                    number: invoice.number,
                    date: invoice.issued_at ? date(invoice.issued_at) : "",
                    amount: formatMoney((invoice.total_cents / 100).toFixed(2), {
                      locale,
                      currency: invoice.currency,
                    }),
                  })}
                </span>
                {invoice.pdf_url ? (
                  <a href={invoice.pdf_url} className="text-sm underline">
                    {fm(pa.invoicePdf, { number: invoice.number })}
                  </a>
                ) : null}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-fg-muted">{fm(pa.noInvoices)}</p>
        )}
      </section>
    </div>
  );
}
