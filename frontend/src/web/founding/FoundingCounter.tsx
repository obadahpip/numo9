"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import type { Founding } from "../catalogue/types";
import { foundingMessages as fm_ } from "./messages";

/** U-08's public counter, read again in the browser (same origin; the API caches it 30 s). */
export const FOUNDING_URL = "/api/v1/public/founding";
export const FOUNDING_REFRESH_MS = 60_000;
const STAR = "★";

export interface CounterValue {
  total: number;
  remaining: number;
  complete: boolean;
}

/** A counter answer from the API, or null when it isn't one (then the shown value stays). */
export function counterFrom(body: unknown): CounterValue | null {
  if (typeof body !== "object" || body === null) return null;
  const { total, remaining, complete } = body as Record<string, unknown>;
  if (typeof total !== "number" || typeof remaining !== "number") return null;
  if (remaining < 0 || total < 0 || remaining > total) return null;
  return { total, remaining, complete: complete === true || remaining === 0 };
}

/**
 * Founding offer counter (Q-01-T12): "412 of 1,000 founding places left" (fr-CA, X-03-T08: "Il reste
 * 734 places sur 1 000", ICU plural — "Il reste 1 place sur 1 000") with a bar of the places
 * taken, rendered on the server from the public catalogue (U-08 value) and refreshed in the
 * browser every minute from `GET /api/v1/public/founding` — a failed refresh keeps the shown
 * value. At 0 it switches to the closed state "Founding offer complete" and the strategy hook (a
 * link to the current packages; the client's later marketing plan replaces it, U-08 hooks).
 * Changes are announced politely (aria-live).
 */
export function FoundingCounter({
  initial,
  locale,
  variant = "band",
  pricingHref,
  refresh = true,
}: {
  initial: Founding;
  locale: string;
  variant?: "band" | "pill";
  pricingHref: string;
  refresh?: boolean;
}) {
  const fm = useFormatMessage();
  const [value, setValue] = useState<CounterValue>({
    total: initial.total,
    remaining: initial.remaining,
    complete: initial.complete || initial.remaining === 0,
  });

  useEffect(() => {
    if (!refresh) return;
    let stopped = false;
    const load = async () => {
      try {
        const response = await fetch(FOUNDING_URL, {
          headers: { Accept: "application/json" },
          credentials: "omit",
        });
        if (!response.ok) return;
        const next = counterFrom(await response.json());
        if (next && !stopped) setValue(next);
      } catch {
        // keep the value shown: the server-rendered one is at most a minute old
      }
    };
    void load();
    const timer = window.setInterval(load, FOUNDING_REFRESH_MS);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [refresh]);

  const number = (n: number) => new Intl.NumberFormat(locale).format(n);
  const total = number(value.total);
  const taken =
    value.total > 0 ? Math.round(((value.total - value.remaining) / value.total) * 100) : 100;
  const headline = value.complete
    ? fm(fm_.complete)
    : fm(fm_.remaining, { remaining: value.remaining, total }); // # formats it (X-03-T08)

  if (variant === "pill") {
    return (
      <p
        data-testid="founding-counter"
        data-remaining={value.remaining}
        aria-live="polite"
        className="inline-flex min-h-11 flex-wrap items-center gap-x-2 rounded-full bg-web-ink px-5 py-2 text-sm font-bold text-web-accent-on-ink"
      >
        <span aria-hidden="true">{STAR}</span>
        <span>{headline}</span>
        {value.complete ? (
          <Link href={pricingHref} className="font-semibold text-web-text-on-ink underline">
            {fm(fm_.closedHook)}
          </Link>
        ) : (
          <span className="font-normal text-web-text-on-ink-muted">
            {fm(fm_.pillBody, { total })}
          </span>
        )}
      </p>
    );
  }

  return (
    <div
      data-testid="founding-counter"
      data-remaining={value.remaining}
      className="grid gap-6 md:grid-cols-[1fr_auto] md:items-end"
    >
      <div>
        <p className="text-web-eyebrow font-bold tracking-[0.08em] text-web-accent-on-ink uppercase">
          {fm(fm_.eyebrow)}
        </p>
        <h2
          id="founding-title"
          aria-live="polite"
          className="mt-3 text-web-display-sm font-extrabold md:text-web-display-md"
        >
          {headline}
        </h2>
        <p className="mt-3 text-lg text-web-text-on-ink-muted">
          {value.complete ? fm(fm_.completeBody, { total }) : fm(fm_.body, { total })}
        </p>
        {value.complete ? (
          <Link
            href={pricingHref}
            className="mt-4 inline-flex min-h-11 items-center font-semibold text-web-accent-on-ink underline"
          >
            {fm(fm_.closedHook)}
          </Link>
        ) : null}
      </div>
      {value.complete ? null : (
        <div className="w-full md:w-[26rem]">
          <div
            role="meter"
            aria-label={fm(fm_.meterLabel)}
            aria-valuemin={0}
            aria-valuemax={value.total}
            aria-valuenow={value.total - value.remaining}
            aria-valuetext={fm(fm_.meterText, { taken: value.total - value.remaining, total })}
            className="h-3.5 overflow-hidden rounded-full bg-neutral-800"
          >
            <div className="h-full rounded-full bg-web-sun" style={{ width: `${taken}%` }} />
          </div>
          <p className="mt-2 text-end text-sm text-web-text-on-ink-muted">
            {fm(fm_.meterText, { taken: value.total - value.remaining, total })}
          </p>
        </div>
      )}
    </div>
  );
}
