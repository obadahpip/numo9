/**
 * The dashboard tile "Top 5 items by margin" (H-09-T11, K-05 widget `top_items_by_margin`,
 * wireframe H-09.3 markers 6–7): this month's five items with the most gross margin (rank,
 * movement glyph + words, item, margin $ and %), the month's margin of every ranked item and their
 * count, a link to the best-sellers screen ranked by margin, and the one-sentence 0 state with
 * $0.00 — never a blank tile.
 */
import { formatMoney, formatNumber, type AppLocale } from "@numo9/ui";
import Link from "next/link";

import type { useFormatMessage } from "@/i18n";

import { Movement } from "./BestSellers";
import { awm } from "./widgetMessages";

type Fm = ReturnType<typeof useFormatMessage>;

export interface TopItemsData {
  items?: {
    rank: number;
    movement: number | null;
    item: { code: string; name: string };
    margin: string | null;
    margin_pct: string | null;
  }[];
  count?: number;
  total_margin?: string;
  href?: string;
}

export function TopItemsByMarginBody({
  data,
  locale,
  fm,
}: Readonly<{ data: TopItemsData; locale: AppLocale; fm: Fm }>) {
  const items = data.items ?? [];
  const money = (value: string | null | undefined) => formatMoney(value ?? "0.00", { locale });
  if (items.length === 0) {
    return (
      <p className="text-sm text-fg-muted" data-widget-empty="">
        {fm(awm.widgetEmpty, { amount: money("0.00") })}
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-3 text-sm">
      <ol aria-label={fm(awm.widgetList)} className="flex flex-col gap-1">
        {items.map((row) => (
          <li key={row.rank} className="flex items-baseline justify-between gap-3">
            <span className="flex items-baseline gap-2">
              <span>
                {fm(awm.widgetRow, { rank: row.rank, code: row.item.code, name: row.item.name })}
              </span>
              <Movement movement={row.movement} fm={fm} />
            </span>
            <span className="tabular-nums font-semibold">
              {fm(awm.widgetMargin, {
                margin: money(row.margin),
                pct: row.margin_pct
                  ? fm(awm.widgetPercent, { value: formatNumber(row.margin_pct, { locale }) })
                  : "",
              })}
            </span>
          </li>
        ))}
      </ol>
      <p className="text-fg-muted" data-testid="top-items-total">
        {fm(awm.widgetTotal, { amount: money(data.total_margin), count: data.count ?? 0 })}
      </p>
      {data.href ? (
        <Link href={data.href} className="text-fg-accent underline">
          {fm(awm.widgetOpen)}
        </Link>
      ) : null}
    </div>
  );
}
