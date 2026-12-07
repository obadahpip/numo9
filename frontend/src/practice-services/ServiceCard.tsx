"use client";

import { Button, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";

import { useFormatMessage, type FormatMessage } from "@/i18n";

import type { BillingType, Service, TaxCodes } from "./api";
import { m } from "./messages";

/** What a client card shows — built from a saved service (portal) or the editor's values. */
export interface ServiceCardData {
  name: string;
  description: string;
  practiceName?: string;
  billingType: BillingType;
  unitLabel: string;
  /** Decimal string or null (no price yet). */
  amount: string | null;
  currency: string;
  /** Whether GST/HST is added at checkout (the tax code charges tax). */
  taxed: boolean;
  archived: boolean;
}

const UNTAXED = ["out_of_scope", "exempt", "zero_rated"];

/** A code key charges tax unless it is out of scope, exempt or zero-rated. */
export function chargesTax(code: string): boolean {
  return Boolean(code) && !UNTAXED.some((suffix) => code.endsWith(suffix));
}

export function cardFromService(service: Service, practiceName?: string): ServiceCardData {
  return {
    name: service.name,
    description: service.description,
    practiceName,
    billingType: service.billing_type,
    unitLabel: service.unit_label,
    amount: service.price_today?.amount ?? null,
    currency: service.price_today?.currency ?? "CAD",
    taxed: chargesTax(service.default_tax_code),
    archived: service.archived,
  };
}

/** The card of what the editor holds right now: the live preview (O-01-T12). */
export function cardFromValues(
  values: {
    name: string;
    description: string;
    billing_type: BillingType;
    unit_label: string;
    default_tax_code: string;
    price: string | null;
  },
  taxCodes: TaxCodes | null,
  service: Service | null,
): ServiceCardData {
  const chosen = taxCodes?.codes.find((code) => code.code === values.default_tax_code);
  return {
    name: values.name.trim(),
    description: values.description.trim(),
    billingType: values.billing_type,
    unitLabel: values.billing_type === "per_unit" ? values.unit_label.trim() : "",
    amount: service ? (service.price_today?.amount ?? null) : values.price,
    currency: service?.price_today?.currency ?? "CAD",
    taxed: chosen ? chosen.type === "taxable" : chargesTax(values.default_tax_code),
    archived: service?.archived ?? false,
  };
}

function suffix(t: FormatMessage, data: ServiceCardData): string {
  switch (data.billingType) {
    case "monthly":
      return t(m.cardPerMonth);
    case "quarterly":
      return t(m.cardPerQuarter);
    case "annual":
      return t(m.cardPerYear);
    case "per_unit":
      return data.unitLabel ? t(m.cardPerUnit, { unit: data.unitLabel }) : "";
    default:
      return "";
  }
}

export interface ServiceCardProps {
  data: ServiceCardData;
  /** Buy action (portal shop, P-03); the editor's preview passes none: the button is inert. */
  onBuy?: () => void;
  /** P-03-T11: the practice can't take payments yet — "Contact your accountant to buy" replaces
   * Buy (an explicit state, never a silent disabled button). */
  blocked?: "contact";
  headingLevel?: 2 | 3 | 4;
}

/**
 * The client card of a service (O-01-T12, wireframes o01-601 / o01-602) — one component for the
 * portal shop (P-03) and the editor's "Client sees" preview, so what the practice previews is
 * what its clients get: name, practice, description, price with its billing period ("/ month",
 * "/ employee") and "+ tax" when the tax code charges GST/HST, then Buy — or "Archived — can't
 * be bought".
 */
export function ServiceCard({ data, onBuy, blocked, headingLevel = 3 }: ServiceCardProps) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const Heading = `h${headingLevel}` as const;
  const per = suffix(t, data);
  return (
    <article
      className="flex flex-col gap-3 overflow-hidden rounded-lg border border-border bg-surface shadow-elevation-1"
      data-service-card=""
    >
      <div className="h-1.5 bg-brand-yellow" aria-hidden="true" />
      <div className="flex flex-col gap-3 px-4 pb-4">
        <div>
          <Heading className="text-base font-bold text-fg">
            {data.name || t(m.cardUntitled)}
          </Heading>
          {data.practiceName ? <p className="text-xs text-fg-muted">{data.practiceName}</p> : null}
        </div>
        {data.description ? <p className="text-sm text-fg">{data.description}</p> : null}
        <p className="flex flex-wrap items-baseline gap-1">
          {data.amount !== null ? (
            <>
              <span className="text-xl font-extrabold tabular-nums text-fg">
                {formatMoney(data.amount, { locale, currency: data.currency })}
              </span>
              {per ? <span className="text-sm text-fg-muted">{per}</span> : null}
              {data.taxed ? (
                <span className="text-sm text-fg-muted">{t(m.cardPlusTax)}</span>
              ) : null}
            </>
          ) : (
            <span className="text-sm text-fg-muted">{t(m.cardNoPrice)}</span>
          )}
        </p>
        {data.archived ? (
          <p className="rounded-md border border-border bg-surface-muted px-3 py-2 text-center text-sm font-semibold text-fg-muted">
            {t(m.cardArchived)}
          </p>
        ) : blocked === "contact" ? (
          <p
            className="rounded-md border border-border bg-surface-muted px-3 py-2 text-center text-sm font-semibold"
            data-buy-blocked=""
          >
            {t(m.cardContact)}
          </p>
        ) : (
          <Button
            variant="primary"
            onClick={onBuy}
            aria-disabled={onBuy ? undefined : true}
            tabIndex={onBuy ? undefined : -1}
          >
            {t(m.cardBuy)}
          </Button>
        )}
      </div>
    </article>
  );
}
