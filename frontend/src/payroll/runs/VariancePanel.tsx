"use client";

/**
 * Variance panel of the review step (N-02-T17, wireframe n02-442 marker 1): this run against the
 * last approved run of the schedule — the run totals, then each employee whose net pay moved more
 * than ±15 %, who is new, or who is leaving (final pay), and the employees of the last run who
 * aren't on this one (terminated, or simply not on the run). Flags are badges with words (never
 * colour alone); the figures come from `GET …/lines?review=1`.
 */
import { Badge } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useId } from "react";

import { useFormatMessage } from "@/i18n";

import { xm } from "./explainMessages";
import { formatDay, formatMoney } from "./format";
import { vm } from "./reviewMessages";
import type { GridLine, RunGrid, RunReview } from "./runApi";

/** "21.4" → "+21.4" (en-CA) / "+21,4" (fr-CA). */
export function formatChange(locale: string, change: string): string {
  return new Intl.NumberFormat(locale, {
    signDisplay: "exceptZero",
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(Number(change));
}

export function VariancePanel({
  review,
  lines,
  totals,
}: Readonly<{ review: RunReview; lines: GridLine[]; totals: RunGrid["totals"] }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const money = (value: string) => formatMoney(locale, value);
  const dash = fm(xm.none);
  const previous = review.previous;
  const flagged = lines.filter((line) => (review.lines[line.id]?.flags.length ?? 0) > 0);
  const count = flagged.length + review.departed.length;

  const total = (label: string, from: string, to: string, change: string | null) =>
    change === null
      ? fm(vm.totalChangeNoPercent, { label, from: money(from), to: money(to) })
      : fm(vm.totalChange, {
          label,
          from: money(from),
          to: money(to),
          change: formatChange(locale, change),
        });

  return (
    <section
      aria-labelledby={`${id}-title`}
      data-variance-panel=""
      className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4"
    >
      <h2 id={`${id}-title`} className="text-lg font-semibold text-fg">
        {previous ? fm(vm.varianceTitle, { number: previous.number }) : fm(vm.varianceTitleFirst)}
      </h2>
      <p className="text-sm text-fg-muted">
        {fm(vm.varianceRule, { threshold: review.threshold })}
      </p>
      {previous ? (
        <ul className="flex flex-col gap-1 text-sm text-fg" data-variance-totals="">
          <li>
            {total(fm(vm.colGross), previous.totals.gross, totals.gross, previous.gross_change)}
          </li>
          <li>{total(fm(vm.colNet), previous.totals.net, totals.net, previous.net_change)}</li>
        </ul>
      ) : (
        <p className="text-sm text-fg">{fm(vm.noPrevious)}</p>
      )}
      {count === 0 ? (
        previous ? (
          <p className="text-sm text-fg" data-variance-none="">
            {fm(vm.noneFlagged, { threshold: review.threshold, number: previous.number })}
          </p>
        ) : null
      ) : (
        <ul
          aria-label={fm(vm.flaggedList, { count })}
          className="flex flex-col divide-y divide-border"
        >
          {flagged.map((line) => {
            const row = review.lines[line.id]!;
            return (
              <li
                key={line.id}
                data-variance-line={line.id}
                className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm"
              >
                <span className="font-medium text-fg">{line.worker.name}</span>
                {row.flags.map((flag) =>
                  flag === "new" ? (
                    <Badge key={flag} tone="info">
                      {fm(vm.flagNew)}
                    </Badge>
                  ) : flag === "leaving" ? (
                    <Badge key={flag} tone="warning">
                      {fm(vm.flagLeaving)}
                    </Badge>
                  ) : (
                    <Badge key={flag} tone="warning">
                      {row.net_change === null
                        ? dash
                        : fm(vm.flagChange, { change: formatChange(locale, row.net_change) })}
                    </Badge>
                  ),
                )}
                <span className="ms-auto tabular-nums text-fg">
                  {fm(vm.netChange, {
                    from: row.previous ? money(row.previous.net) : dash,
                    to: money(line.net),
                  })}
                </span>
              </li>
            );
          })}
          {review.departed.map((row) => (
            <li
              key={row.worker.id}
              data-variance-departed={row.worker.id}
              className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm"
            >
              <span className="font-medium text-fg">{row.worker.name}</span>
              <Badge tone="neutral">
                {row.terminated
                  ? fm(vm.flagTerminated, { date: formatDay(locale, row.terminated) })
                  : fm(vm.flagNotOnRun)}
              </Badge>
              <span className="ms-auto tabular-nums text-fg">
                {fm(vm.netChange, { from: money(row.previous_net), to: dash })}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
