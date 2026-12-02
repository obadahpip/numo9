"use client";

/**
 * Expiry chip of a batch (H-06 UI notes): **red** once expired ("Expired 2026-11-30"), **amber**
 * within 30 days ("2026-12-20 · 18 days"), neutral otherwise (the date); "No expiry" without a
 * date. The state comes from the server (`expiry_state`); the days are counted from `today`.
 * The text always names the state — colour is never the only cue.
 */
import { Badge } from "@numo9/ui";

import { useFormatMessage } from "@/i18n";

import type { ExpiryState } from "./trackingApi";
import { tm } from "./trackingMessages";

/** Whole days from `today` to `date` (ISO dates). */
export function daysUntil(date: string, today: string): number {
  const ms = Date.parse(`${date}T00:00:00Z`) - Date.parse(`${today}T00:00:00Z`);
  return Math.round(ms / 86_400_000);
}

export function ExpiryChip({
  date,
  state,
  today,
}: Readonly<{ date: string | null; state: ExpiryState; today: string }>) {
  const fm = useFormatMessage();
  if (!date) return <Badge data-expiry="none">{fm(tm.chipNone)}</Badge>;
  if (state === "expired")
    return (
      <Badge tone="danger" data-expiry="expired">
        {fm(tm.chipExpired, { date })}
      </Badge>
    );
  if (state === "soon")
    return (
      <Badge tone="warning" data-expiry="soon">
        {fm(tm.chipSoon, { date, days: Math.max(0, daysUntil(date, today)) })}
      </Badge>
    );
  return <Badge data-expiry="ok">{date}</Badge>;
}

/** Today in the browser's time zone as an ISO date. */
export function todayIso(): string {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
}
