"use client";

/**
 * Sales overview (D-09-T07), `/o/:org/sales`: the shared `OverviewPage` (D-09-T06) — the same
 * component as the purchases overview (gap-22) — with the status tiles Draft / Awaiting approval /
 * Awaiting payment / Overdue (count and amount; each opens the invoices list on the tab of the same
 * key, whose count it equals: one query source on the server, gap-06), "Money coming in" by age
 * (the K-03 aging engine), the customers owing the most and the quotes by status. Each region
 * loads on its own and fails on its own with Try again and a reference (D-09-T10). An organisation
 * with no invoice gets an instructive empty state.
 */
import { Can } from "@/org/Can";
import {
  AgingBar,
  EmptyState,
  formatDate,
  formatMoney,
  OverviewCard,
  OverviewPage,
  OverviewTiles,
  type AppLocale,
  type ShellLinkComponent,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";

import { useFormatMessage } from "@/i18n";
import { OnlinePaymentsCard } from "@/payments/OnlinePaymentsCard";
import { cardState, useCardData } from "@/overview/useCardData";
import { orgModuleUrl } from "@/routing/routes";

import type { InvoiceTab } from "../invoices/api";
import { quoteStatusLabels } from "../quotes/messages";
import { salesOverviewApi, type SalesOverview } from "./api";
import { AGING_LABEL, som, TILE_LABEL } from "./messages";

const NextLink: ShellLinkComponent = ({ href, ...props }) => <Link href={href} {...props} />;

export function invoicesListUrl(org: string, tab: InvoiceTab = "all"): string {
  const list = orgModuleUrl(org, "sales/invoices");
  return tab === "all" ? list : `${list}?tab=${tab}`;
}

export function SalesOverviewScreen({ org }: { org: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const tiles = useCardData<SalesOverview>(
    (headers) => salesOverviewApi.get(org, "tiles", headers),
    org,
    (r) => r.status === 200 && Array.isArray(r.body?.tiles),
  );
  const aging = useCardData<SalesOverview>(
    (headers) => salesOverviewApi.get(org, "aging", headers),
    org,
    (r) => r.status === 200 && Array.isArray(r.body?.aging),
  );
  const customers = useCardData<SalesOverview>(
    (headers) => salesOverviewApi.get(org, "customers", headers),
    org,
    (r) => r.status === 200 && Array.isArray(r.body?.top_customers),
  );
  const quotes = useCardData<SalesOverview>(
    (headers) => salesOverviewApi.get(org, "quotes", headers),
    org,
    (r) => r.status === 200 && Array.isArray(r.body?.quotes),
  );

  const tileRows = (tiles.data?.tiles ?? []).map((tile) => ({
    key: tile.key,
    label: TILE_LABEL[tile.key] ? fm(TILE_LABEL[tile.key]!) : tile.label,
    count: tile.count,
    amount: tile.amount,
    href: invoicesListUrl(org, tile.key),
    tone: tile.key === "overdue" ? ("attention" as const) : ("default" as const),
  }));
  const empty = tiles.status === "ready" && tileRows.every((t) => t.count === 0);
  const newInvoice = `${orgModuleUrl(org, "sales/invoices")}/new`;
  // A package or role without quotes: the card isn't shown (402/403 on its own section).
  const quotesHidden =
    quotes.status === "error" && [402, 403].includes(quotes.failure?.status ?? 0);

  const tilesRegion =
    tiles.status === "error" ? (
      <OverviewCard cardKey="tiles" {...cardState(fm, fm(som.tilesCard), tiles)} />
    ) : (
      <OverviewTiles
        tiles={tileRows}
        loading={tiles.status === "loading"}
        locale={locale}
        linkComponent={NextLink}
        tileLabel={(tile, _count, amount) =>
          fm(som.tile, { label: tile.label, count: tile.count, amount })
        }
      />
    );

  return (
    <OverviewPage
      kind="sales"
      title={fm(som.title)}
      intro={fm(som.intro)}
      actions={
        <>
          <Link
            href={invoicesListUrl(org)}
            className="inline-flex min-h-touch-target items-center px-2 text-sm font-semibold text-fg underline"
          >
            {fm(som.allInvoices)}
          </Link>
          <Can org={org} permission="sales.invoices.write">
            <Link
              href={newInvoice}
              className="inline-flex min-h-touch-target items-center rounded-md bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
            >
              {fm(som.newInvoice)}
            </Link>
          </Can>
        </>
      }
      tiles={
        <div className="flex flex-col gap-2">
          {tilesRegion}
          {tiles.data?.as_of ? (
            <p className="text-xs text-fg-muted">
              {fm(som.asOf, { date: formatDate(tiles.data.as_of, { locale }) })}
            </p>
          ) : null}
          {empty ? (
            <EmptyState
              compact
              title={fm(som.emptyTitle)}
              body={fm(som.emptyBody)}
              actions={[
                <Can key="new" org={org} permission="sales.invoices.write">
                  <Link href={newInvoice} className="font-semibold underline">
                    {fm(som.newInvoice)}
                  </Link>
                </Can>,
              ]}
            />
          ) : null}
        </div>
      }
    >
      <OverviewCard cardKey="aging" wide {...cardState(fm, fm(som.agingCard), aging)}>
        <AgingBar
          locale={locale}
          linkComponent={NextLink}
          labels={{
            chart: (total) => fm(som.agingChart, { total }),
            empty: fm(som.agingEmpty),
          }}
          buckets={(aging.data?.aging ?? []).map((bucket) => ({
            key: bucket.key,
            label: AGING_LABEL[bucket.key] ? fm(AGING_LABEL[bucket.key]!) : bucket.label,
            amount: bucket.amount,
            href:
              bucket.count > 0
                ? invoicesListUrl(org, bucket.key === "current" ? "awaiting_payment" : "overdue")
                : undefined,
          }))}
        />
      </OverviewCard>
      <OverviewCard
        cardKey="customers"
        {...cardState(fm, fm(som.customersCard), customers)}
        action={
          <Link href={invoicesListUrl(org, "awaiting_payment")} className="text-sm underline">
            {fm(som.allInvoices)}
          </Link>
        }
      >
        {(customers.data?.top_customers ?? []).length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(som.customersEmpty)}</p>
        ) : (
          <ul className="flex flex-col divide-y divide-border text-sm">
            {(customers.data?.top_customers ?? []).map((customer) => (
              <li key={customer.id} className="flex items-start justify-between gap-3 py-2">
                <span className="flex flex-col">
                  <Link
                    href={`${orgModuleUrl(org, "contacts")}/${customer.id}`}
                    className="font-semibold text-fg underline"
                  >
                    {customer.name}
                  </Link>
                  <span className="text-fg-muted">
                    {fm(som.customerInvoices, { count: customer.invoices })}
                  </span>
                </span>
                <span className="flex flex-col items-end tabular-nums">
                  <span className="text-fg">{formatMoney(customer.owed, { locale })}</span>
                  {Number(customer.overdue) > 0 ? (
                    <span className="text-fg-danger">
                      {fm(som.customerOverdue, {
                        amount: formatMoney(customer.overdue, { locale }),
                      })}
                    </span>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        )}
      </OverviewCard>
      {quotesHidden ? null : (
        <OverviewCard
          cardKey="quotes"
          {...cardState(fm, fm(som.quotesCard), quotes)}
          action={
            <Link href={orgModuleUrl(org, "sales/quotes")} className="text-sm underline">
              {fm(som.quotesAll)}
            </Link>
          }
        >
          {(quotes.data?.quotes ?? []).every((row) => row.count === 0) ? (
            <p className="text-sm text-fg-muted">{fm(som.quotesEmpty)}</p>
          ) : (
            <ul className="flex flex-col divide-y divide-border text-sm" data-quotes-by-status="">
              {(quotes.data?.quotes ?? [])
                .filter((row) => row.count > 0)
                .map((row) => (
                  <li key={row.key} className="flex items-center justify-between gap-3 py-2">
                    <span className="flex flex-col">
                      <span className="font-semibold text-fg">
                        {quoteStatusLabels[row.key] ? fm(quoteStatusLabels[row.key]) : row.label}
                      </span>
                      <span className="text-fg-muted">
                        {fm(som.quoteRow, { count: row.count })}
                      </span>
                    </span>
                    <span className="tabular-nums text-fg">
                      {formatMoney(row.amount, { locale })}
                    </span>
                  </li>
                ))}
            </ul>
          )}
        </OverviewCard>
      )}
      <OnlinePaymentsCard org={org} />
    </OverviewPage>
  );
}
