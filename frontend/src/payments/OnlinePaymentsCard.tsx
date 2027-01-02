"use client";

import { Badge, Button, formatMoney, SkeletonText, type BadgeTone } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import type { AppLocale } from "@/i18n/locales";
import { defineMessages, useFormatMessage } from "@/i18n";

import { getHealth, refreshGateway, type CardState, type HealthCard } from "./api";

const m = defineMessages({
  title: {
    id: "payments.card.title",
    defaultMessage: "Online payments",
    description: "Card heading",
  },
  notConnected: {
    id: "payments.card.state.notConnected",
    defaultMessage: "Not connected",
    description: "Status chip",
  },
  onboarding: {
    id: "payments.card.state.onboarding",
    defaultMessage: "Onboarding",
    description: "Status chip",
  },
  active: {
    id: "payments.card.state.active",
    defaultMessage: "Active",
    description: "Status chip",
  },
  restricted: {
    id: "payments.card.state.restricted",
    defaultMessage: "Restricted",
    description: "Status chip",
  },
  unreachable: {
    id: "payments.card.state.unreachable",
    defaultMessage: "Unreachable",
    description: "Status chip",
  },
  invite: {
    id: "payments.card.invite",
    defaultMessage: "Get paid faster: let customers pay your invoices online.",
    description: "Not connected text",
  },
  setUp: {
    id: "payments.card.setUp",
    defaultMessage: "Set up online payments",
    description: "Link",
  },
  finishSetup: {
    id: "payments.card.finishSetup",
    defaultMessage: "Finish setup",
    description: "Link",
  },
  fixInSettings: {
    id: "payments.card.fixInSettings",
    defaultMessage: "Fix in settings",
    description: "Link",
  },
  viewSettings: {
    id: "payments.card.viewSettings",
    defaultMessage: "View settings",
    description: "Link",
  },
  volume: {
    id: "payments.card.volume",
    defaultMessage: "Volume (30 days)",
    description: "Figure label",
  },
  payments: {
    id: "payments.card.payments",
    defaultMessage: "{count, plural, one {# payment} other {# payments}}",
    description: "Number of payments in 30 days",
  },
  pending: {
    id: "payments.card.pending",
    defaultMessage: "Pending payout",
    description: "Figure label",
  },
  failed: {
    id: "payments.card.failed",
    defaultMessage: "Failed (30 days)",
    description: "Figure label",
  },
  lastWebhook: {
    id: "payments.card.lastWebhook",
    defaultMessage: "Last update from Stripe {time}",
    description: "Footer",
  },
  figuresFrom: {
    id: "payments.card.figuresFrom",
    defaultMessage: "Figures from Numo9's records ({time}).",
    description: "Unreachable note",
  },
  incident: {
    id: "payments.card.incident",
    defaultMessage: "Incident {id}",
    description: "Support reference",
  },
  retry: { id: "payments.card.retry", defaultMessage: "Retry now", description: "Button" },
  loading: {
    id: "payments.card.loading",
    defaultMessage: "Loading online payments…",
    description: "Loading state",
  },
  gated: {
    id: "payments.card.gated",
    defaultMessage: "Included in the Accounting product.",
    description: "Gate text (gap 6)",
  },
  comparePackages: {
    id: "payments.card.comparePackages",
    defaultMessage: "Compare packages",
    description: "Link",
  },
  failedToLoad: {
    id: "payments.card.failedToLoad",
    defaultMessage: "The online-payments card couldn't be loaded. Your connection may be down.",
    description: "Network error",
  },
});

const TONE: Record<CardState, BadgeTone> = {
  not_connected: "neutral",
  onboarding: "info",
  active: "success",
  restricted: "warning",
  unreachable: "danger",
};

function time(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

/** The card itself, from the data (P-01-T15, wireframe 603) — every state is a pure render. */
export function OnlinePaymentsCardView({
  org,
  card,
  onRetry,
  retrying = false,
}: Readonly<{ org: string; card: HealthCard; onRetry?: () => void; retrying?: boolean }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const settings = `/o/${org}/settings/payments`;
  const chip: Record<CardState, string> = {
    not_connected: fm(m.notConnected),
    onboarding: fm(m.onboarding),
    active: fm(m.active),
    restricted: fm(m.restricted),
    unreachable: fm(m.unreachable),
  };
  const link = (label: string) => (
    <Link
      href={settings}
      className="n9-press inline-flex min-h-touch-target items-center rounded-[0.8125rem] bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
    >
      {label}
    </Link>
  );
  const figures = card.figures;
  const money = (value: string) => formatMoney(value, { locale });
  return (
    <section
      aria-labelledby="online-payments-card"
      data-card="online-payments"
      data-card-state={card.state}
      className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4"
    >
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="online-payments-card" className="text-base font-semibold text-fg">
          {fm(m.title)}
        </h2>
        <span aria-live="polite">
          <Badge tone={TONE[card.state]} dot>
            {chip[card.state]}
          </Badge>
        </span>
      </div>
      {card.state === "not_connected" && <p className="text-sm">{fm(m.invite)}</p>}
      {card.banner && card.state !== "active" && (
        <div className="text-sm">
          <p>{card.banner.title}</p>
          {card.banner.items.length > 0 && (
            <ul className="mt-1 list-disc pl-5 text-fg-muted">
              {card.banner.items.slice(0, 2).map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {card.unreachable && (
        <div className="text-sm" role="status">
          <p className="font-semibold text-fg-danger">{card.unreachable.message}</p>
          <p className="text-fg-muted">{fm(m.figuresFrom, { time: time(figures?.as_of) })}</p>
        </div>
      )}
      {figures &&
        (card.state === "active" ||
          card.state === "unreachable" ||
          card.state === "restricted") && (
          <dl className="grid grid-cols-3 gap-3 rounded-md bg-surface-muted p-3 text-sm">
            <div>
              <dt className="text-fg-muted">{fm(m.volume)}</dt>
              <dd className="font-semibold">{money(figures.volume_30_days.amount)}</dd>
              <dd className="text-xs text-fg-muted">
                {fm(m.payments, { count: figures.volume_30_days.count })}
              </dd>
            </div>
            <div>
              <dt className="text-fg-muted">{fm(m.pending)}</dt>
              <dd className="font-semibold">{money(figures.pending_payout)}</dd>
            </div>
            <div>
              <dt className="text-fg-muted">{fm(m.failed)}</dt>
              <dd className="font-semibold">{figures.failed_30_days}</dd>
            </div>
          </dl>
        )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        {card.state === "not_connected" && link(fm(m.setUp))}
        {card.state === "onboarding" && link(fm(m.finishSetup))}
        {card.state === "restricted" && link(fm(m.fixInSettings))}
        {card.state === "active" && (
          <Link href={settings} className="text-sm font-semibold underline">
            {fm(m.viewSettings)}
          </Link>
        )}
        {card.state === "unreachable" && (
          <Button loading={retrying} onClick={onRetry}>
            {fm(m.retry)}
          </Button>
        )}
        {card.state === "active" && figures?.last_webhook_at && (
          <span className="text-xs text-fg-muted">
            {fm(m.lastWebhook, { time: time(figures.last_webhook_at) })}
          </span>
        )}
        {card.unreachable?.incident_id && (
          <span className="text-xs text-fg-muted">
            {fm(m.incident, { id: card.unreachable.incident_id })}
          </span>
        )}
      </div>
    </section>
  );
}

/**
 * Online-payments status card (P-01-T15) for the Sales overview / dashboard: reads
 * `/payments/health` — Numo9's own records, never a live Stripe call — so it renders even when
 * Stripe is down (gap 5). Hidden for people without access (403); an organisation without the
 * Accounting product sees an explicit gate (gap 6).
 */
export function OnlinePaymentsCard({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const [card, setCard] = useState<HealthCard | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "gated" | "hidden" | "error">("loading");
  const [retrying, setRetrying] = useState(false);

  const load = useCallback(async () => {
    const result = await getHealth(org);
    if (result.status === 200 && result.body && typeof result.body.state === "string") {
      setCard(result.body);
      setState("ready");
    } else if (result.status === 402) setState("gated");
    else if (result.status === 403) setState("hidden");
    else setState("error");
  }, [org]);

  useEffect(() => {
    void load();
  }, [load]);

  const retry = async () => {
    setRetrying(true);
    await refreshGateway(org);
    await load();
    setRetrying(false);
  };

  if (state === "hidden") return null;
  if (state === "loading")
    return (
      <section
        data-card="online-payments"
        data-card-state="loading"
        aria-busy
        className="rounded-lg border border-border p-4"
      >
        <p className="sr-only">{fm(m.loading)}</p>
        <SkeletonText lines={3} />
      </section>
    );
  if (state === "gated")
    return (
      <section
        data-card="online-payments"
        data-card-state="gated"
        className="rounded-lg border border-border p-4"
      >
        <h2 className="text-base font-semibold">{fm(m.title)}</h2>
        <p className="mt-2 text-sm">{fm(m.gated)}</p>
        <Link
          href={`/o/${org}/settings/package-features`}
          className="text-sm font-semibold underline"
        >
          {fm(m.comparePackages)}
        </Link>
      </section>
    );
  if (state === "error" || !card)
    return (
      <section
        data-card="online-payments"
        data-card-state="error"
        className="rounded-lg border border-border p-4"
      >
        <h2 className="text-base font-semibold">{fm(m.title)}</h2>
        <p className="mt-2 text-sm">{fm(m.failedToLoad)}</p>
        <Button className="mt-2" variant="secondary" onClick={() => void load()}>
          {fm(m.retry)}
        </Button>
      </section>
    );
  return (
    <OnlinePaymentsCardView
      org={org}
      card={card}
      onRetry={() => void retry()}
      retrying={retrying}
    />
  );
}
