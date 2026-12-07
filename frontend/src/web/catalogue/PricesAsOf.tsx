import { defineMessages, type FormatMessage } from "@/i18n";

const messages = defineMessages({
  title: {
    id: "web.catalogue.pricesAsOf",
    defaultMessage: "Prices as of {date}",
    description:
      "Note shown when the live price list is unreachable; {date} is the snapshot's date",
  },
  body: {
    id: "web.catalogue.pricesAsOfBody",
    defaultMessage:
      "We couldn't reach the live price list just now, so these prices are from our last update and may have changed. The price shown when you subscribe is the one that applies.",
    description: "Explanation under 'Prices as of …' when the static price snapshot is shown",
  },
});

/** "2026-12-06" → "December 6, 2026" / "6 décembre 2026" (long form, page locale). */
export function longDate(isoDay: string, locale: string): string {
  const [year, month, day] = isoDay.split("-").map(Number);
  const date = new Date(Date.UTC(year ?? 1970, (month ?? 1) - 1, day ?? 1));
  return new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" }).format(date);
}

/**
 * Q-01-T07: the amber note above prices when the page shows the build-time snapshot instead of
 * the live catalogue. Renders nothing for live data.
 */
export function PricesAsOf({
  source,
  asOf,
  locale,
  fm,
}: {
  source: "live" | "snapshot";
  asOf: string;
  locale: string;
  fm: FormatMessage;
}) {
  if (source === "live") return null;
  return (
    <div
      role="status"
      data-testid="prices-as-of"
      className="rounded-web-card border border-border-strong bg-surface-warning-subtle px-4 py-3 text-sm text-fg"
    >
      <p className="font-semibold">{fm(messages.title, { date: longDate(asOf, locale) })}</p>
      <p className="mt-1 text-fg-muted">{fm(messages.body)}</p>
    </div>
  );
}
