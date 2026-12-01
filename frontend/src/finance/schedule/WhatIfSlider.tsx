"use client";

/**
 * "What if I pay extra $X with every payment?" (FN-02-T18, wireframe FN-02.5, EXTRA X7). The
 * server sends the schedule's state at the next unposted payment once (`what-if?extra=0`); every
 * slider move is then projected **in the browser** by the TypeScript engine (`engine.whatIf`,
 * parity-tested against Python): interest saved, new payoff date, payments saved and the new
 * payment — well under 100 ms. Nothing is saved; "Make it a plan" opens the extra-payment dialog
 * pre-filled, where the server confirms the numbers.
 *
 * Keyboard: arrow keys ±$10, Page Up / Page Down ±$100; the slider stops at the balance owing.
 */
import { Button, formatDate, formatMoney } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useMemo, useState, type KeyboardEvent } from "react";

import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import { scheduleApi } from "./api";
import { whatIf, type Continuation } from "./engine";
import type { ExtraPlan } from "./ScheduleActions";
import { wm } from "./whatIfMessages";

export interface WhatIfSliderProps {
  org: string;
  id: string;
  currency: string;
  /** Called with the tried extra when "Make it a plan" is chosen (null: hidden). */
  onPlan?: ((plan: ExtraPlan) => void) | null;
}

const SMALL_STEP = 10;
const BIG_STEP = 100;

export function WhatIfSlider({ org, id, currency, onPlan }: WhatIfSliderProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [start, setStart] = useState<Continuation | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const [extra, setExtra] = useState(0);

  useEffect(() => {
    let live = true;
    void scheduleApi.whatIf(org, id, "0").then((result) => {
      if (!live) return;
      if (result.status === 200) setStart(result.body.start);
      else setUnavailable(true);
    });
    return () => {
      live = false;
    };
  }, [org, id]);

  const max = start ? Math.ceil(Number(start.balance)) : 0;
  const result = useMemo(() => (start ? whatIf(start, extra.toFixed(2)) : null), [start, extra]);
  if (unavailable) return null;
  if (!start || !result)
    return (
      <p role="status" className="text-sm text-fg-muted">
        {fm(wm.loading)}
      </p>
    );

  const money = (value: string | number) =>
    formatMoney(typeof value === "number" ? value.toFixed(2) : value, { locale, currency });
  const set = (value: number) =>
    setExtra(Math.min(max, Math.max(0, Math.round(value * 100) / 100)));
  const onKey = (event: KeyboardEvent<HTMLInputElement>) => {
    const step: Record<string, number> = {
      ArrowRight: SMALL_STEP,
      ArrowUp: SMALL_STEP,
      ArrowLeft: -SMALL_STEP,
      ArrowDown: -SMALL_STEP,
      PageUp: BIG_STEP,
      PageDown: -BIG_STEP,
    };
    if (event.key in step) {
      event.preventDefault();
      set(extra + step[event.key]!);
    }
  };
  const regular = Number(start.regular);
  const paysOff = extra > 0 && result.lines.length === 1;

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="rounded-md border border-border p-4"
      data-testid="what-if"
    >
      <h3 id={`${ids}-title`} className="text-base font-semibold">
        {fm(wm.title)}
      </h3>
      <p className="text-sm text-fg-muted">{fm(wm.intro)}</p>
      <div className="mt-3 grid gap-3 sm:grid-cols-[1fr_10rem]">
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-range`} className="text-sm font-medium">
            {fm(wm.slider)}
          </label>
          <input
            id={`${ids}-range`}
            type="range"
            min={0}
            max={max}
            step={SMALL_STEP}
            value={extra}
            onChange={(e) => set(Number(e.target.value))}
            onKeyDown={onKey}
            aria-valuetext={money(extra)}
            aria-describedby={`${ids}-keys`}
            className="w-full"
          />
          <p id={`${ids}-keys`} className="text-xs text-fg-muted">
            {fm(wm.keys)}
          </p>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-amount`} className="text-sm font-medium">
            {fm(wm.amount)}
          </label>
          <input
            id={`${ids}-amount`}
            inputMode="decimal"
            value={extra ? String(extra) : ""}
            onChange={(e) => {
              const value = Number(e.target.value.replace(/[\s,$]/g, ""));
              if (Number.isFinite(value)) set(value);
            }}
            className="min-h-touch-target rounded-md border border-border-strong px-3 text-end text-sm tabular-nums"
          />
        </div>
      </div>
      <dl
        className="mt-3 grid gap-3 sm:grid-cols-3"
        aria-live="polite"
        data-testid="what-if-results"
      >
        <div>
          <dt className="text-sm text-fg-muted">{fm(wm.saved)}</dt>
          <dd className="text-xl font-semibold tabular-nums" data-testid="what-if-saved">
            {money(result.interestSaved)}
          </dd>
        </div>
        <div>
          <dt className="text-sm text-fg-muted">{fm(wm.payoff)}</dt>
          <dd className="text-xl font-semibold" data-testid="what-if-payoff">
            {result.payoffDate ? formatDate(result.payoffDate, { locale }) : null}
          </dd>
          <dd className="text-xs text-fg-muted">
            {fm(wm.payoffDetail, {
              count: result.paymentsSaved,
              before: result.payoffDateBefore
                ? formatDate(result.payoffDateBefore, { locale })
                : "",
            })}
          </dd>
        </div>
        <div>
          <dt className="text-sm text-fg-muted">{fm(wm.outflow)}</dt>
          <dd className="text-xl font-semibold tabular-nums" data-testid="what-if-outflow">
            {money(regular + extra)}
          </dd>
        </div>
      </dl>
      {paysOff ? <p className="mt-2 text-sm">{fm(wm.paysOff)}</p> : null}
      {start.n > 1 ? (
        <p className="mt-2 text-xs text-fg-muted">{fm(wm.startsAt, { n: start.n })}</p>
      ) : null}
      {!start.exact ? <p className="mt-1 text-xs text-fg-muted">{fm(wm.approximate)}</p> : null}
      <div className="mt-3 flex gap-2">
        <Button variant="secondary" size="sm" onClick={() => setExtra(0)} disabled={extra === 0}>
          {fm(wm.reset)}
        </Button>
        {onPlan ? (
          <Button
            size="sm"
            disabled={extra === 0}
            onClick={() => onPlan({ amount: extra.toFixed(2), recurring: true })}
          >
            {fm(wm.plan)}
          </Button>
        ) : null}
      </div>
    </section>
  );
}
