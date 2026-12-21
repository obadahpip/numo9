"use client";

/**
 * The portal's home (O-05-T05, wireframes o05-640 / o05-641): "Hello, Ana — n things need you",
 * the KPI tiles (cash, owed to you, to pay, next deadline; 2 × 2 on phones), large action cards in
 * the feed's priority order with one primary button each — straight to the action — or the
 * positive empty state "You're all caught up", and the O-04 mini-calendar (`MiniCalendar`).
 * Data: `GET o/<org>/portal/home` (O-05-T04); the approvals count feeds the navigation badge.
 */
import {
  Badge,
  BUTTON_BASE,
  cn,
  EmptyState,
  ErrorState,
  formatDate,
  formatMoney,
  Skeleton,
  type AppLocale,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { MiniCalendar } from "@/deadlines/MiniCalendar";
import { useFormatMessage, type FormatMessage, type MessageDescriptor } from "@/i18n";

import { portalApi, type FeedItem, type Kpi, type PortalHome as HomeData } from "../api";
import { pq } from "../gateMessages";
import { COMPARE_HREF } from "../PortalGate";
import { usePortal } from "../PortalShell";
import { ph } from "./messages";

const KIND: Record<string, MessageDescriptor> = {
  signature: ph.kindSignature,
  approval: ph.kindApproval,
  document_request: ph.kindDocuments,
  invoices: ph.kindInvoices,
  subscription: ph.kindSubscription,
};

const ACTION: Record<string, MessageDescriptor> = {
  sign: ph.actionSign,
  approve: ph.actionApprove,
  upload: ph.actionUpload,
  pay: ph.actionPay,
  fix: ph.actionFix,
  choose: ph.actionChoose,
};

const BLOCKED: Record<string, MessageDescriptor> = {
  owner_only: ph.blockedOwner,
  limit: ph.blockedLimit,
  no_limit: ph.blockedNoLimit,
};

const TILE_LABEL: Record<Kpi["key"], MessageDescriptor> = {
  cash: ph.kpiCash,
  owed_to_you: ph.kpiOwed,
  to_pay: ph.kpiToPay,
  next_deadline: ph.kpiNext,
};

function money(amount: string, locale: AppLocale) {
  return formatMoney(amount, { locale });
}

function meta(item: FeedItem, fm: FormatMessage, locale: AppLocale): string | null {
  const amount = item.amount ? money(item.amount, locale) : null;
  const date = item.due_date ? formatDate(item.due_date, { locale }) : null;
  if (amount && date) return fm(ph.amountDue, { amount, date });
  if (amount) return fm(ph.amountOnly, { amount });
  if (date) return fm(ph.dueOnly, { date });
  return null;
}

export function ActionCard({ item, first }: { item: FeedItem; first: boolean }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const line = meta(item, fm, locale);
  const titleId = `feed-${item.source}-${item.id}`;
  return (
    <li>
      <article
        aria-labelledby={titleId}
        data-feed-item={item.source}
        className={cn(
          "flex flex-col gap-3 rounded-lg border bg-surface p-4 md:flex-row md:items-center",
          first ? "border-border-strong" : "border-border",
        )}
      >
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <p className="flex flex-wrap items-center gap-2">
            <Badge tone="neutral">{fm(KIND[item.kind] ?? ph.kindOther)}</Badge>
            {item.overdue ? <Badge tone="danger">{fm(ph.overdue)}</Badge> : null}
          </p>
          <h3 id={titleId} className="text-base font-semibold">
            {item.title}
          </h3>
          {item.subtitle ? <p className="text-sm text-fg-muted">{item.subtitle}</p> : null}
          {line ? <p className="text-sm">{line}</p> : null}
          {!item.can_act ? (
            <p className="text-sm text-fg-muted" data-feed-blocked={item.blocked ?? ""}>
              {fm(BLOCKED[item.blocked ?? ""] ?? ph.blockedOther)}
            </p>
          ) : null}
        </div>
        {item.can_act ? (
          <Link
            href={item.href}
            className={cn(
              BUTTON_BASE,
              "min-h-touch-target w-full px-4 text-sm md:w-auto",
              first
                ? "bg-surface-inverse text-fg-inverse hover:bg-surface-inverse-hover"
                : "border border-border-strong",
            )}
          >
            {fm(ACTION[item.action] ?? ph.actionOpen)}
          </Link>
        ) : null}
      </article>
    </li>
  );
}

function Tile({ tile }: { tile: Kpi }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  let body: ReactNode;
  if (tile.state === "gated") {
    const packages = (tile.packages ?? []).map((p) => p.name).join(", ");
    body = (
      <>
        <p className="text-sm text-fg-muted">
          {fm(ph.kpiGated, { product: tile.product_name ?? tile.product ?? "" })}
        </p>
        {packages ? (
          <p className="text-xs text-fg-muted">{fm(pq.tileGated, { packages })}</p>
        ) : null}
        <a href={COMPARE_HREF} className="text-sm underline">
          {fm(pq.compare)}
        </a>
      </>
    );
  } else if (tile.state === "forbidden") {
    body = <p className="text-sm text-fg-muted">{fm(ph.kpiForbidden)}</p>;
  } else if (tile.key === "next_deadline") {
    body = tile.deadline ? (
      <p className="text-base font-semibold">
        {fm(ph.kpiDeadline, {
          label: tile.deadline.label,
          date: formatDate(tile.deadline.due_date, { locale }),
        })}
      </p>
    ) : (
      <p className="text-sm text-fg-muted">{fm(ph.kpiNoDeadline)}</p>
    );
  } else {
    body = (
      <>
        <p className="text-xl font-bold tabular-nums">{money(tile.amount ?? "0", locale)}</p>
        {tile.overdue && Number(tile.overdue) > 0 ? (
          <p className="text-sm text-fg-danger">
            {fm(ph.kpiOverdue, { amount: money(tile.overdue, locale) })}
          </p>
        ) : null}
      </>
    );
  }
  return (
    <li
      className="flex min-h-24 flex-col gap-1 rounded-lg border border-border bg-surface p-3"
      data-kpi={tile.key}
      data-kpi-state={tile.state}
    >
      <h3 className="text-sm font-medium text-fg-muted">{fm(TILE_LABEL[tile.key])}</h3>
      {body}
    </li>
  );
}

export function PortalHome() {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { org, session, setCounts } = usePortal();
  const [data, setData] = useState<HomeData | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(() => {
    setFailed(false);
    void portalApi.home(org).then((answer) => {
      if (answer.status !== 200) return setFailed(true);
      setData(answer.body);
      setCounts({ approvals: answer.body.counts.approvals });
    });
  }, [org, setCounts]);
  useEffect(load, [load]);

  const first = session.person.name.split(" ")[0] || session.person.name;
  return (
    <div className="flex flex-col gap-6" data-portal-home="">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">
          {fm(ph.title, { name: first })}
        </h1>
        {data ? <p className="text-fg-muted">{fm(ph.needs, { count: data.feed.count })}</p> : null}
      </header>
      {failed ? (
        <ErrorState title={fm(ph.loadFailed)} retryLabel={fm(ph.retry)} onRetry={load} />
      ) : data === null ? (
        <div aria-busy="true">
          <p role="status" className="sr-only">
            {fm(ph.loading)}
          </p>
          <Skeleton className="h-24 w-full" />
        </div>
      ) : (
        <>
          <section aria-labelledby="portal-kpis">
            <h2 id="portal-kpis" className="sr-only">
              {fm(ph.kpiTitle)}
            </h2>
            <ul className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {data.kpis.map((tile) => (
                <Tile key={tile.key} tile={tile} />
              ))}
            </ul>
          </section>
          <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <section aria-labelledby="portal-feed" className="flex flex-col gap-3">
              <h2 id="portal-feed" className="text-lg font-semibold">
                {fm(ph.feedTitle)}
              </h2>
              {data.feed.items.length ? (
                <ul className="flex flex-col gap-3">
                  {data.feed.items.map((item, index) => (
                    <ActionCard key={`${item.source}:${item.id}`} item={item} first={index === 0} />
                  ))}
                </ul>
              ) : (
                <EmptyState
                  title={fm(ph.caughtUpTitle)}
                  body={fm(ph.caughtUpBody)}
                  illustration="inbox"
                  headingLevel={3}
                />
              )}
            </section>
            {data.calendar ? (
              <section
                aria-labelledby="deadlines-title"
                id="deadlines"
                className="flex flex-col gap-3"
              >
                <h2 id="deadlines-title" className="text-lg font-semibold">
                  {fm(ph.calendarTitle)}
                </h2>
                <MiniCalendar
                  org={org}
                  data={data.calendar}
                  locale={locale}
                  t={fm}
                  today={data.as_of}
                />
              </section>
            ) : null}
          </div>
        </>
      )}
    </div>
  );
}
